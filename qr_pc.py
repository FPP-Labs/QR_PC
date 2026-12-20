#!/usr/bin/python
from pathlib import Path
import sys
import time

import gi

gi.require_version("Adw", "1")
gi.require_version("Gdk", "4.0")
gi.require_version("Gio", "2.0")
gi.require_version("GLib", "2.0")
gi.require_version("Gtk", "4.0")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk

from scan_view import ScanView
from scanner import Result, start_scan_async
from style import STYLE

APP_ID = "io.github.fpplabs.QrPc"
APP_NAME = "QR PC"
APP_VERSION = "1.0.0"
MIN_SCAN_MS = 750


def _plural_chars(count: int) -> str:
    mod10 = count % 10
    mod100 = count % 100
    if mod10 == 1 and mod100 != 11:
        word = "символ"
    elif 2 <= mod10 <= 4 and not (12 <= mod100 <= 14):
        word = "символа"
    else:
        word = "символов"
    return f"{count} {word}"


class Window(Adw.ApplicationWindow):
    def __init__(self, app: Adw.Application) -> None:
        super().__init__(application=app, title=APP_NAME)
        self.set_default_size(640, 680)
        self.set_size_request(420, 520)

        self.results: list[Result] = []
        self.busy = False
        self._scan_token = 0
        self._scan_started = 0.0
        self._pending_timer_id = 0

        self._setup_actions()
        self._build_ui()
        self._setup_drop_target()
        self._update_actions()

    def _setup_actions(self) -> None:
        specs = (
            ("open", self._on_open_action),
            ("paste", self._on_paste_action),
            ("copy", self._on_copy_action),
            ("open-url", self._on_open_url_action),
            ("clear", self._on_clear_action),
            ("shortcuts", self._on_shortcuts_action),
            ("about", self._on_about_action),
        )
        self._actions: dict[str, Gio.SimpleAction] = {}
        for name, callback in specs:
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", callback)
            self.add_action(action)
            self._actions[name] = action

    def _build_ui(self) -> None:
        toolbar_view = Adw.ToolbarView()
        toolbar_view.set_top_bar_style(Adw.ToolbarStyle.FLAT)

        header = Adw.HeaderBar()
        self.window_title = Adw.WindowTitle(title=APP_NAME, subtitle="")
        header.set_title_widget(self.window_title)

        # Left header actions (shown once an image is loaded so the empty page stays clean).
        self.header_actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self.header_actions.set_visible(False)

        open_btn = Gtk.Button(icon_name="document-open-symbolic")
        open_btn.set_tooltip_text("Выбрать файл (Ctrl+O)")
        open_btn.set_action_name("win.open")
        self.header_actions.append(open_btn)

        paste_btn = Gtk.Button(icon_name="edit-paste-symbolic")
        paste_btn.set_tooltip_text("Вставить скриншот (Ctrl+V)")
        paste_btn.set_action_name("win.paste")
        self.header_actions.append(paste_btn)
        header.pack_start(self.header_actions)

        # Primary GNOME app menu on the right.
        menu = Gio.Menu()
        file_section = Gio.Menu()
        file_section.append("Выбрать файл…", "win.open")
        file_section.append("Вставить скриншот", "win.paste")
        file_section.append("Очистить", "win.clear")
        menu.append_section(None, file_section)

        app_section = Gio.Menu()
        app_section.append("Комбинации клавиш", "win.shortcuts")
        app_section.append("О приложении QR PC", "win.about")
        menu.append_section(None, app_section)

        menu_button = Gtk.MenuButton(icon_name="open-menu-symbolic")
        menu_button.set_tooltip_text("Главное меню")
        menu_button.set_primary(True)
        menu_button.set_menu_model(menu)
        header.pack_end(menu_button)

        toolbar_view.add_top_bar(header)

        # Toast overlay wraps the entire content area.
        self.toast_overlay = Adw.ToastOverlay()
        root_overlay = Gtk.Overlay()

        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(180)
        self.stack.add_named(self._build_empty_page(), "empty")
        self.stack.add_named(self._build_scan_page(), "scan")
        self.stack.set_visible_child_name("empty")
        root_overlay.set_child(self.stack)

        # Translucent GNOME drag-and-drop overlay.
        self.drop_overlay = Adw.StatusPage(
            icon_name="insert-image-symbolic",
            title="Отпустите изображение",
            description="QR-код будет распознан локально",
        )
        self.drop_overlay.add_css_class("drop-overlay")
        self.drop_overlay.set_visible(False)
        self.drop_overlay.set_can_target(False)
        root_overlay.add_overlay(self.drop_overlay)

        self.toast_overlay.set_child(root_overlay)
        toolbar_view.set_content(self.toast_overlay)
        self.set_content(toolbar_view)

    def _build_empty_page(self) -> Gtk.Widget:
        status = Adw.StatusPage(
            icon_name="qr-pc-symbolic",
            title="QR со скриншота",
            description=(
                "Перетащите изображение с QR-кодом в окно, откройте файл "
                "или вставьте скриншот из буфера обмена. Обработка происходит офлайн."
            ),
        )

        actions_box = Adw.WrapBox(
            child_spacing=12,
            line_spacing=12,
            align=0.5,
            justify=Adw.JustifyMode.NONE,
        )
        actions_box.set_halign(Gtk.Align.CENTER)

        self.empty_open_btn = Gtk.Button(label="Выбрать файл…")
        self.empty_open_btn.add_css_class("suggested-action")
        self.empty_open_btn.add_css_class("pill")
        self.empty_open_btn.set_action_name("win.open")
        actions_box.append(self.empty_open_btn)

        self.empty_paste_btn = Gtk.Button(label="Вставить скриншот")
        self.empty_paste_btn.add_css_class("pill")
        self.empty_paste_btn.set_action_name("win.paste")
        actions_box.append(self.empty_paste_btn)

        status.set_child(actions_box)
        return status

    def _build_scan_page(self) -> Gtk.Widget:
        clamp = Adw.Clamp(maximum_size=760, tightening_threshold=540)
        clamp.set_vexpand(True)

        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        body.set_margin_top(4)
        body.set_margin_bottom(18)
        body.set_margin_start(18)
        body.set_margin_end(18)

        # Preview card.
        self.preview_frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.preview_frame.add_css_class("scan-frame")
        self.preview_frame.set_overflow(Gtk.Overflow.HIDDEN)
        self.preview_frame.set_vexpand(True)

        self.preview = ScanView()
        self.preview_frame.append(self.preview)
        body.append(self.preview_frame)

        # Native Libadwaita boxed list for scan status, multi-QR selector, and decoded content.
        self.result_group = Adw.PreferencesGroup()

        self.selector_model = Gtk.StringList()
        self.selector_row = Adw.ComboRow(title="Найденные QR-коды", model=self.selector_model)
        self.selector_row.set_visible(False)
        self.selector_row.connect("notify::selected", self._on_selector_changed)
        self.result_group.add(self.selector_row)

        self.status_row = Adw.ActionRow(title="Результат", subtitle="")
        self.status_row.set_activatable(False)

        self.status_icon_stack = Gtk.Stack()
        self.status_icon_stack.set_valign(Gtk.Align.CENTER)
        self.status_icon_stack.set_hhomogeneous(True)
        self.status_icon_stack.set_vhomogeneous(True)

        self.status_spinner = Adw.Spinner()
        self.status_spinner.set_size_request(16, 16)
        self.status_icon_stack.add_named(self.status_spinner, "spinner")

        self.status_icon = Gtk.Image.new_from_icon_name("dialog-information-symbolic")
        self.status_icon.set_pixel_size(16)
        self.status_icon_stack.add_named(self.status_icon, "icon")
        self.status_icon_stack.set_visible_child_name("icon")
        self.status_row.add_prefix(self.status_icon_stack)

        self.copy_button = Gtk.Button()
        self.copy_button.set_child(
            Adw.ButtonContent(icon_name="edit-copy-symbolic", label="Копировать")
        )
        self.copy_button.set_valign(Gtk.Align.CENTER)
        self.copy_button.set_action_name("win.copy")
        self.copy_button.set_tooltip_text("Скопировать содержимое (Ctrl+Shift+C)")
        self.status_row.add_suffix(self.copy_button)

        self.open_button = Gtk.Button()
        self.open_button.set_child(
            Adw.ButtonContent(icon_name="adw-external-link-symbolic", label="Открыть")
        )
        self.open_button.set_valign(Gtk.Align.CENTER)
        self.open_button.set_action_name("win.open-url")
        self.open_button.set_tooltip_text("Открыть ссылку в браузере (Ctrl+Enter)")
        self.status_row.add_suffix(self.open_button)

        self.result_group.add(self.status_row)

        self.content_row = Adw.PreferencesRow()
        self.content_row.set_activatable(False)
        self.content_row.set_visible(False)

        scroller = Gtk.ScrolledWindow()
        scroller.add_css_class("result-scroller")
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_min_content_height(52)
        scroller.set_max_content_height(124)
        scroller.set_propagate_natural_height(True)

        self.output = Gtk.TextView()
        self.output.set_editable(False)
        self.output.set_cursor_visible(False)
        self.output.set_wrap_mode(Gtk.WrapMode.CHAR)
        self.output.set_top_margin(8)
        self.output.set_bottom_margin(8)
        self.output.set_left_margin(8)
        self.output.set_right_margin(8)
        self.output.add_css_class("result-textview")
        self.output.add_css_class("monospace")
        scroller.set_child(self.output)
        self.content_row.set_child(scroller)
        self.result_group.add(self.content_row)

        body.append(self.result_group)
        clamp.set_child(body)
        return clamp

    def _setup_drop_target(self) -> None:
        target = Gtk.DropTarget(actions=Gdk.DragAction.COPY)
        target.set_gtypes([Gdk.FileList, Gio.File, Gdk.Texture])
        target.connect("enter", self._on_drop_enter)
        target.connect("leave", self._on_drop_leave)
        target.connect("drop", self._on_drop)
        self.add_controller(target)

    def _on_drop_enter(self, _target, _x: float, _y: float) -> Gdk.DragAction:
        if self.busy:
            return Gdk.DragAction(0)
        self.drop_overlay.set_visible(True)
        return Gdk.DragAction.COPY

    def _on_drop_leave(self, _target) -> None:
        self.drop_overlay.set_visible(False)

    def _on_drop(self, _target, value, _x: float, _y: float) -> bool:
        self.drop_overlay.set_visible(False)
        if self.busy:
            return False

        if isinstance(value, Gdk.FileList):
            for file in value.get_files():
                path = file.get_path()
                if path:
                    self.start_scan(path)
                    return True
        elif isinstance(value, Gio.File):
            path = value.get_path()
            if path:
                self.start_scan(path)
                return True
        elif isinstance(value, Gdk.Texture):
            self.start_scan(value, label="Перетащенное изображение")
            return True
        return False

    def _on_open_action(self, _action, _param) -> None:
        if self.busy:
            return
        dialog = Gtk.FileDialog(title="Выберите скриншот")

        img_filter = Gtk.FileFilter()
        img_filter.set_name("Изображения")
        for pattern in ("*.png", "*.jpg", "*.jpeg", "*.webp", "*.avif", "*.heic", "*.bmp", "*.gif", "*.tif", "*.tiff"):
            img_filter.add_pattern(pattern)
            img_filter.add_pattern(pattern.upper())

        all_filter = Gtk.FileFilter()
        all_filter.set_name("Все файлы")
        all_filter.add_pattern("*")

        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(img_filter)
        filters.append(all_filter)
        dialog.set_filters(filters)
        dialog.set_default_filter(img_filter)
        dialog.open(self, None, self._on_file_chosen)

    def _on_file_chosen(self, dialog: Gtk.FileDialog, result: Gio.AsyncResult) -> None:
        try:
            file = dialog.open_finish(result)
        except GLib.Error:
            return
        if file is not None:
            path = file.get_path()
            if path:
                self.start_scan(path)

    def _on_paste_action(self, _action, _param) -> None:
        if self.busy:
            return
        clipboard = self.get_clipboard()
        formats = clipboard.get_formats()
        if formats.contain_gtype(Gdk.Texture):
            clipboard.read_texture_async(None, self._on_clipboard_texture)
        elif formats.contain_gtype(Gdk.FileList):
            clipboard.read_value_async(Gdk.FileList, GLib.PRIORITY_DEFAULT, None, self._on_clipboard_files)
        elif formats.contain_gtype(Gio.File):
            clipboard.read_value_async(Gio.File, GLib.PRIORITY_DEFAULT, None, self._on_clipboard_file)
        else:
            self._show_toast("В буфере обмена нет изображения")

    def _on_clipboard_texture(self, clipboard: Gdk.Clipboard, result: Gio.AsyncResult) -> None:
        try:
            texture = clipboard.read_texture_finish(result)
        except GLib.Error:
            texture = None
        if texture is not None:
            self.start_scan(texture, label="Из буфера обмена")
        else:
            self._show_toast("В буфере обмена нет изображения")

    def _on_clipboard_files(self, clipboard: Gdk.Clipboard, result: Gio.AsyncResult) -> None:
        try:
            value = clipboard.read_value_finish(result)
        except GLib.Error:
            value = None
        if isinstance(value, Gdk.FileList):
            for file in value.get_files():
                path = file.get_path()
                if path:
                    self.start_scan(path)
                    return
        self._show_toast("В буфере обмена нет изображения")

    def _on_clipboard_file(self, clipboard: Gdk.Clipboard, result: Gio.AsyncResult) -> None:
        try:
            value = clipboard.read_value_finish(result)
        except GLib.Error:
            value = None
        if isinstance(value, Gio.File):
            path = value.get_path()
            if path:
                self.start_scan(path)
                return
        self._show_toast("В буфере обмена нет изображения")

    def start_scan(self, source: str | Path | Gdk.Texture, label: str | None = None) -> None:
        if self.busy:
            return

        if self._pending_timer_id:
            GLib.source_remove(self._pending_timer_id)
            self._pending_timer_id = 0

        self._scan_token += 1
        token = self._scan_token
        self.busy = True
        self.results = []
        self._scan_started = time.monotonic()

        subtitle = label if label is not None else Path(str(source)).name
        self.window_title.set_subtitle(subtitle)
        self.header_actions.set_visible(True)
        self.stack.set_visible_child_name("scan")

        self.selector_row.set_visible(False)
        self.selector_model.splice(0, self.selector_model.get_n_items(), [])
        self.content_row.set_visible(False)
        self.output.get_buffer().set_text("")

        self.preview_frame.remove_css_class("scan-error")
        self.preview.set_surface(None)
        self.preview.set_outline(())
        self.preview.set_state("scanning")

        self._set_status("Ищем QR-код…", "Обработка изображения…", "scanning")
        self._update_actions()

        start_scan_async(
            source,
            on_preview=lambda surface, t=token: self._on_preview_ready(t, surface),
            on_finished=lambda results, error, t=token: self._on_scan_finished(t, results, error),
        )

    def _on_preview_ready(self, token: int, surface) -> bool:
        if token == self._scan_token:
            self.preview.set_surface(surface)
        return False

    def _on_scan_finished(self, token: int, results: list[Result], error: str) -> bool:
        if token != self._scan_token:
            return False
        elapsed_ms = (time.monotonic() - self._scan_started) * 1000.0
        remaining_ms = max(0, int(MIN_SCAN_MS - elapsed_ms))
        if remaining_ms > 0:
            self._pending_timer_id = GLib.timeout_add(
                remaining_ms, self._finish_scan_ui, token, results, error
            )
        else:
            self._finish_scan_ui(token, results, error)
        return False

    def _finish_scan_ui(self, token: int, results: list[Result], error: str) -> bool:
        self._pending_timer_id = 0
        if token != self._scan_token:
            return False

        self.busy = False
        self.results = results

        if results:
            if len(results) > 1:
                items = [f"QR {i + 1} из {len(results)}" for i in range(len(results))]
                self.selector_model.splice(0, self.selector_model.get_n_items(), items)
                self.selector_row.set_subtitle(f"Найдено кодов: {len(results)}")
                self.selector_row.set_selected(0)
                self.selector_row.set_visible(True)
            else:
                self.selector_row.set_visible(False)
            self._select_result(0)
        else:
            self.content_row.set_visible(False)
            self.preview_frame.add_css_class("scan-error")
            self.preview.set_state("error")
            detail = error or "Попробуйте более чёткий снимок или обрежьте область с кодом."
            self._set_status("QR-код не найден", detail, "error")

        self._update_actions()
        return False

    def _on_selector_changed(self, row: Adw.ComboRow, _pspec) -> None:
        selected = row.get_selected()
        if 0 <= selected < len(self.results):
            self._select_result(selected)

    def _select_result(self, index: int) -> None:
        if not (0 <= index < len(self.results)):
            return
        result = self.results[index]
        self.output.get_buffer().set_text(result.text)
        self.content_row.set_visible(True)
        self.preview_frame.remove_css_class("scan-error")
        self.preview.set_outline(result.outline)
        self.preview.set_state("ready")

        if result.url:
            self._set_status("Ссылка найдена", result.host, "url")
        else:
            self._set_status("Текст QR-кода", _plural_chars(len(result.text)), "text")
        self._update_actions()

    def _current_result(self) -> Result | None:
        if not self.results:
            return None
        index = self.selector_row.get_selected()
        if not (0 <= index < len(self.results)):
            index = 0
        return self.results[index]

    def _set_status(self, title: str, subtitle: str, kind: str) -> None:
        self.status_row.set_title(GLib.markup_escape_text(title))
        self.status_row.set_subtitle(GLib.markup_escape_text(subtitle))

        for css in ("accent", "success", "error"):
            self.status_icon.remove_css_class(css)

        if kind == "scanning":
            self.status_icon_stack.set_visible_child_name("spinner")
        else:
            self.status_icon_stack.set_visible_child_name("icon")
            if kind == "url":
                self.status_icon.set_from_icon_name("web-browser-symbolic")
                self.status_icon.add_css_class("accent")
            elif kind == "text":
                self.status_icon.set_from_icon_name("dialog-information-symbolic")
                self.status_icon.add_css_class("success")
            elif kind == "error":
                self.status_icon.set_from_icon_name("dialog-warning-symbolic")
                self.status_icon.add_css_class("error")
            else:
                self.status_icon.set_from_icon_name("dialog-information-symbolic")

    def _update_actions(self) -> None:
        current = self._current_result()
        has_result = current is not None
        has_url = bool(current and current.url)
        on_scan_page = self.stack.get_visible_child_name() == "scan"

        self._actions["open"].set_enabled(not self.busy)
        self._actions["paste"].set_enabled(not self.busy)
        self._actions["copy"].set_enabled(has_result and not self.busy)
        self._actions["open-url"].set_enabled(has_url and not self.busy)
        self._actions["clear"].set_enabled(on_scan_page and not self.busy)

        self.copy_button.set_visible(has_result)
        self.open_button.set_visible(has_url)

        self.copy_button.remove_css_class("suggested-action")
        self.open_button.remove_css_class("suggested-action")
        if has_url:
            self.open_button.add_css_class("suggested-action")
        elif has_result:
            self.copy_button.add_css_class("suggested-action")

    def _on_copy_action(self, _action, _param) -> None:
        result = self._current_result()
        if result is None:
            return
        self.get_clipboard().set(result.text)
        self._show_toast("Скопировано в буфер обмена")

    def _on_open_url_action(self, _action, _param) -> None:
        result = self._current_result()
        if result is None or not result.url:
            return
        launcher = Gtk.UriLauncher.new(result.url)
        launcher.launch(self, None, self._on_uri_launched)

    def _on_uri_launched(self, launcher: Gtk.UriLauncher, result: Gio.AsyncResult) -> None:
        try:
            launcher.launch_finish(result)
        except GLib.Error:
            self._show_toast("Не удалось открыть браузер. Скопируйте ссылку.")

    def _on_clear_action(self, _action, _param) -> None:
        if self.busy:
            return
        self._scan_token += 1
        self.results = []
        self.preview.clear()
        self.preview_frame.remove_css_class("scan-error")
        self.selector_row.set_visible(False)
        self.content_row.set_visible(False)
        self.output.get_buffer().set_text("")
        self.window_title.set_subtitle("")
        self.header_actions.set_visible(False)
        self.stack.set_visible_child_name("empty")
        self._update_actions()

    def _on_shortcuts_action(self, _action, _param) -> None:
        dialog = Adw.ShortcutsDialog()

        image_section = Adw.ShortcutsSection(title="Изображение")
        image_section.add(Adw.ShortcutsItem.new("Выбрать файл", "<Ctrl>O"))
        image_section.add(Adw.ShortcutsItem.new("Вставить скриншот", "<Ctrl>V"))
        image_section.add(Adw.ShortcutsItem.new("Очистить", "Escape"))
        dialog.add(image_section)

        result_section = Adw.ShortcutsSection(title="Результат")
        result_section.add(Adw.ShortcutsItem.new("Копировать содержимое", "<Ctrl><Shift>C"))
        result_section.add(Adw.ShortcutsItem.new("Открыть ссылку", "<Ctrl>Return"))
        dialog.add(result_section)

        app_section = Adw.ShortcutsSection(title="Приложение")
        app_section.add(Adw.ShortcutsItem.new("Комбинации клавиш", "<Ctrl>question"))
        app_section.add(Adw.ShortcutsItem.new("Закрыть окно", "<Ctrl>W"))
        app_section.add(Adw.ShortcutsItem.new("Выход", "<Ctrl>Q"))
        dialog.add(app_section)

        dialog.present(self)

    def _on_about_action(self, _action, _param) -> None:
        about = Adw.AboutDialog(
            application_name=APP_NAME,
            application_icon="qr-pc",
            developer_name="FPP-Labs",
            version=APP_VERSION,
            website="https://github.com/FPP-Labs/QR_PC",
            issue_url="https://github.com/FPP-Labs/QR_PC/issues",
            comments=(
                "Распознаёт QR-коды на скриншотах полностью локально через ZXing."
            ),
            developers=["FPP-Labs"],
        )
        about.present(self)

    def _show_toast(self, message: str) -> None:
        toast = Adw.Toast.new(message)
        toast.set_timeout(2)
        self.toast_overlay.add_toast(toast)


class Application(Adw.Application):
    def __init__(self) -> None:
        super().__init__(
            application_id=APP_ID,
            flags=Gio.ApplicationFlags.HANDLES_OPEN,
        )
        GLib.set_application_name(APP_NAME)
        GLib.set_prgname("qr-pc")

        quit_action = Gio.SimpleAction.new("quit", None)
        quit_action.connect("activate", lambda *_: self.quit())
        self.add_action(quit_action)

        self.set_accels_for_action("win.open", ["<Ctrl>o"])
        self.set_accels_for_action("win.paste", ["<Ctrl>v"])
        self.set_accels_for_action("win.copy", ["<Ctrl><Shift>c"])
        self.set_accels_for_action("win.open-url", ["<Ctrl>Return"])
        self.set_accels_for_action("win.clear", ["Escape"])
        self.set_accels_for_action("win.shortcuts", ["<Ctrl>question", "F1"])
        self.set_accels_for_action("window.close", ["<Ctrl>w"])
        self.set_accels_for_action("app.quit", ["<Ctrl>q"])

    def do_startup(self) -> None:
        Adw.Application.do_startup(self)
        display = Gdk.Display.get_default()
        if display is not None:
            icon_theme = Gtk.IconTheme.get_for_display(display)
            local_dir = str(Path(__file__).resolve().parent)
            paths = [p for p in icon_theme.get_search_path() if p != local_dir]
            icon_theme.set_search_path([local_dir, *paths])

            provider = Gtk.CssProvider()
            provider.load_from_string(STYLE)
            Gtk.StyleContext.add_provider_for_display(
                display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )
        Gtk.Window.set_default_icon_name("qr-pc")

    def _ensure_window(self) -> Window:
        window = self.get_active_window()
        if not isinstance(window, Window):
            window = Window(self)
        window.present()
        return window

    def do_activate(self) -> None:
        self._ensure_window()

    def do_open(self, files: list[Gio.File], _n_files: int, _hint: str) -> None:
        window = self._ensure_window()
        for file in files:
            path = file.get_path()
            if path:
                window.start_scan(path)
                break


def main() -> int:
    app = Application()
    return app.run(sys.argv)


if __name__ == "__main__":
    sys.exit(main())
