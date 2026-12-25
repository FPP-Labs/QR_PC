#!/usr/bin/python3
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

from capture import CameraScanner, capture_screen_async
from favicon import extract_domain, fetch_favicon_async, load_logo_file
from generator import (
    COLOR_THEMES,
    EC_LEVELS,
    EYE_STYLES,
    FRAME_STYLES,
    LABELED_FRAMES,
    MODULE_STYLES,
    QrStyle,
    build_wifi_payload,
    export_qr_async,
    generate_qr_async,
)
from scan_view import ScanView
from scanner import Result, start_scan_async
from style import STYLE
from style_picker import StylePickerDialog, render_preview_texture_async

APP_ID = "io.github.fpp_labs.QR_PC"
APP_NAME = "QR PC"
APP_VERSION = "1.0.3"
APP_ICON = "io.github.fpp_labs.QR_PC"
APP_SYMBOLIC_ICON = "io.github.fpp_labs.QR_PC-symbolic"
MIN_SCAN_MS = 750

WIFI_SECURITIES = ("WPA", "WEP", "nopass")


def _rgba_to_hex(rgba: Gdk.RGBA) -> str:
    r = max(0, min(255, round(rgba.red * 255)))
    g = max(0, min(255, round(rgba.green * 255)))
    b = max(0, min(255, round(rgba.blue * 255)))
    return f"#{r:02x}{g:02x}{b:02x}"


def _hex_to_rgba(color: str) -> Gdk.RGBA:
    rgba = Gdk.RGBA()
    rgba.parse(color)
    return rgba


def _plural_chars(count: int) -> str:
    return f"{count} character" if count == 1 else f"{count} characters"


class Window(Adw.ApplicationWindow):
    def __init__(self, app: Adw.Application) -> None:
        super().__init__(application=app, title=APP_NAME)
        self.set_default_size(680, 720)
        self.set_size_request(420, 560)

        self.results: list[Result] = []
        self.busy = False
        self._scan_token = 0
        self._scan_started = 0.0
        self._pending_timer_id = 0

        self._gen_token = 0
        self._gen_debounce_id = 0
        self._gen_png_bytes: bytes | None = None
        self._gen_payload = ""

        self._favicon_debounce_id = 0
        self._favicon_domain = ""
        self._favicon_png: bytes | None = None
        self._custom_logo_png: bytes | None = None
        self._custom_logo_name = ""

        self._module_style = "square"
        self._eye_style = "square"
        self._frame_style = "none"
        self._theme_id = "classic"

        self.camera = CameraScanner(
            on_frame=self._on_camera_frame,
            on_detected=self._on_camera_detected,
            on_error=self._on_camera_error,
        )

        self._setup_actions()
        self._build_ui()
        self._setup_drop_target()
        self._update_actions()
        self._update_gen_actions()
        self._refresh_style_thumbnails()

        self.connect("close-request", self._on_close_request)

    def _on_close_request(self, _window) -> bool:
        self.camera.stop()
        return False

    def _setup_actions(self) -> None:
        specs = (
            ("open", self._on_open_action),
            ("paste", self._on_paste_action),
            ("screenshot", self._on_screenshot_action),
            ("camera", self._on_camera_action),
            ("copy", self._on_copy_action),
            ("open-url", self._on_open_url_action),
            ("clear", self._on_clear_action),
            ("save-qr", self._on_save_qr_action),
            ("copy-qr", self._on_copy_qr_action),
            ("scan-generated", self._on_scan_generated_action),
            ("tab-scan", lambda *_: self.view_stack.set_visible_child_name("scan")),
            ("tab-create", lambda *_: self.view_stack.set_visible_child_name("create")),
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

        self.view_stack = Adw.ViewStack()
        self.view_stack.connect("notify::visible-child-name", self._on_tab_changed)

        self.header = Adw.HeaderBar()

        # Center titlebar ViewSwitcher (collapses to bottom ViewSwitcherBar on narrow widths).
        self.switcher_title = Adw.ViewSwitcher(
            stack=self.view_stack,
            policy=Adw.ViewSwitcherPolicy.WIDE,
        )
        self.compact_title = Adw.WindowTitle(title=APP_NAME, subtitle="")
        self.header.set_title_widget(self.switcher_title)

        # Left header actions (shown on scan tab once an image or camera is active).
        self.header_actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self.header_actions.set_visible(False)

        for icon, tip, action in (
            ("document-open-symbolic", "Open File (Ctrl+O)", "win.open"),
            ("video-display-symbolic", "Capture Screen (Ctrl+Shift+S)", "win.screenshot"),
            ("edit-paste-symbolic", "Paste Screenshot (Ctrl+V)", "win.paste"),
            ("camera-web-symbolic", "Scan with Camera (Ctrl+K)", "win.camera"),
        ):
            btn = Gtk.Button(icon_name=icon)
            btn.set_tooltip_text(tip)
            btn.set_action_name(action)
            self.header_actions.append(btn)
        self.header.pack_start(self.header_actions)

        # Primary GNOME app menu on the right.
        menu = Gio.Menu()
        scan_section = Gio.Menu()
        scan_section.append("Open File…", "win.open")
        scan_section.append("Capture Screen", "win.screenshot")
        scan_section.append("Paste Screenshot", "win.paste")
        scan_section.append("Scan with Camera", "win.camera")
        scan_section.append("Clear", "win.clear")
        menu.append_section(None, scan_section)

        app_section = Gio.Menu()
        app_section.append("Keyboard Shortcuts", "win.shortcuts")
        app_section.append("About QR PC", "win.about")
        menu.append_section(None, app_section)

        menu_button = Gtk.MenuButton(icon_name="open-menu-symbolic")
        menu_button.set_tooltip_text("Main Menu")
        menu_button.set_primary(True)
        menu_button.set_menu_model(menu)
        self.header.pack_end(menu_button)

        toolbar_view.add_top_bar(self.header)

        # Bottom ViewSwitcherBar revealed automatically on compact widths.
        self.switcher_bar = Adw.ViewSwitcherBar(stack=self.view_stack)
        toolbar_view.add_bottom_bar(self.switcher_bar)

        # Add Scan & Create pages to ViewStack.
        scan_page = self.view_stack.add_titled_with_icon(
            self._build_scan_tab(), "scan", "Scan", APP_SYMBOLIC_ICON
        )
        scan_page.set_name("scan")

        create_page = self.view_stack.add_titled_with_icon(
            self._build_create_tab(), "create", "Create", "document-edit-symbolic"
        )
        create_page.set_name("create")

        # Toast overlay + Drag-and-drop overlay wrap the ViewStack.
        self.toast_overlay = Adw.ToastOverlay()
        root_overlay = Gtk.Overlay()
        root_overlay.set_child(self.view_stack)

        self.drop_overlay = Adw.StatusPage(
            icon_name="insert-image-symbolic",
            title="Drop Image to Scan",
            description="QR codes are decoded completely offline",
        )
        self.drop_overlay.add_css_class("drop-overlay")
        self.drop_overlay.set_visible(False)
        self.drop_overlay.set_can_target(False)
        root_overlay.add_overlay(self.drop_overlay)

        self.toast_overlay.set_child(root_overlay)
        toolbar_view.set_content(self.toast_overlay)
        self.set_content(toolbar_view)

        # Adaptive GNOME Breakpoint for narrow windows.
        bp = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 540sp"))
        bp.add_setter(self.header, "title-widget", self.compact_title)
        bp.add_setter(self.switcher_bar, "reveal", True)
        self.add_breakpoint(bp)

    def _build_scan_tab(self) -> Gtk.Widget:
        self.scan_stack = Gtk.Stack()
        self.scan_stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.scan_stack.set_transition_duration(180)
        self.scan_stack.add_named(self._build_empty_scan_page(), "empty")
        self.scan_stack.add_named(self._build_active_scan_page(), "scan")
        self.scan_stack.set_visible_child_name("empty")
        return self.scan_stack

    def _build_empty_scan_page(self) -> Gtk.Widget:
        status = Adw.StatusPage(
            icon_name=APP_SYMBOLIC_ICON,
            title="Scan a QR Code",
            description=(
                "Drop an image here, open a file, capture a screen region, "
                "or scan with your camera. Everything runs offline."
            ),
        )

        actions_box = Adw.WrapBox(
            child_spacing=10,
            line_spacing=10,
            align=0.5,
            justify=Adw.JustifyMode.NONE,
        )
        actions_box.set_halign(Gtk.Align.CENTER)

        open_btn = Gtk.Button(label="Open File…")
        open_btn.add_css_class("suggested-action")
        open_btn.add_css_class("pill")
        open_btn.set_action_name("win.open")
        actions_box.append(open_btn)

        shot_btn = Gtk.Button()
        shot_btn.set_child(Adw.ButtonContent(icon_name="video-display-symbolic", label="Screen"))
        shot_btn.add_css_class("pill")
        shot_btn.set_action_name("win.screenshot")
        actions_box.append(shot_btn)

        paste_btn = Gtk.Button()
        paste_btn.set_child(Adw.ButtonContent(icon_name="edit-paste-symbolic", label="Paste"))
        paste_btn.add_css_class("pill")
        paste_btn.set_action_name("win.paste")
        actions_box.append(paste_btn)

        cam_btn = Gtk.Button()
        cam_btn.set_child(Adw.ButtonContent(icon_name="camera-web-symbolic", label="Camera"))
        cam_btn.add_css_class("pill")
        cam_btn.set_action_name("win.camera")
        actions_box.append(cam_btn)

        status.set_child(actions_box)
        return status

    def _build_active_scan_page(self) -> Gtk.Widget:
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
        self.selector_row = Adw.ComboRow(title="Detected QR Codes", model=self.selector_model)
        self.selector_row.set_use_markup(False)
        self.selector_row.set_visible(False)
        self.selector_row.connect("notify::selected", self._on_selector_changed)
        self.result_group.add(self.selector_row)

        self.status_row = Adw.ActionRow(title="Result", subtitle="")
        self.status_row.set_use_markup(False)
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

        self.stop_cam_button = Gtk.Button(label="Stop")
        self.stop_cam_button.add_css_class("destructive-action")
        self.stop_cam_button.set_valign(Gtk.Align.CENTER)
        self.stop_cam_button.set_visible(False)
        self.stop_cam_button.connect("clicked", lambda *_: self._stop_camera(clear_view=True))
        self.status_row.add_suffix(self.stop_cam_button)

        self.copy_button = Gtk.Button()
        self.copy_button.set_child(
            Adw.ButtonContent(icon_name="edit-copy-symbolic", label="Copy")
        )
        self.copy_button.set_valign(Gtk.Align.CENTER)
        self.copy_button.set_action_name("win.copy")
        self.copy_button.set_tooltip_text("Copy Content (Ctrl+Shift+C)")
        self.status_row.add_suffix(self.copy_button)

        self.open_button = Gtk.Button()
        self.open_button.set_child(
            Adw.ButtonContent(icon_name="adw-external-link-symbolic", label="Open")
        )
        self.open_button.set_valign(Gtk.Align.CENTER)
        self.open_button.set_action_name("win.open-url")
        self.open_button.set_tooltip_text("Open Link in Browser (Ctrl+Enter)")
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

    def _build_create_tab(self) -> Gtk.Widget:
        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        clamp = Adw.Clamp(maximum_size=680, tightening_threshold=500)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        body.set_valign(Gtk.Align.START)
        body.set_margin_top(6)
        body.set_margin_bottom(24)
        body.set_margin_start(18)
        body.set_margin_end(18)

        # Live QR preview card.
        preview_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        preview_card.add_css_class("card")
        preview_card.add_css_class("qr-preview-card")
        preview_card.set_halign(Gtk.Align.FILL)
        preview_card.set_vexpand(False)

        self.qr_preview_stack = Gtk.Stack()
        self.qr_preview_stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.qr_preview_stack.set_transition_duration(150)
        self.qr_preview_stack.set_halign(Gtk.Align.CENTER)
        self.qr_preview_stack.set_vexpand(False)

        empty_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        empty_box.add_css_class("qr-empty-box")
        empty_box.set_size_request(240, 240)
        empty_box.set_valign(Gtk.Align.CENTER)
        empty_box.set_halign(Gtk.Align.CENTER)
        empty_box.set_vexpand(False)

        empty_inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        empty_inner.set_valign(Gtk.Align.CENTER)
        empty_inner.set_halign(Gtk.Align.CENTER)
        empty_inner.set_vexpand(True)
        empty_inner.set_hexpand(True)

        empty_icon = Gtk.Image.new_from_icon_name(APP_SYMBOLIC_ICON)
        empty_icon.set_pixel_size(88)
        empty_icon.add_css_class("dim-label")
        empty_inner.append(empty_icon)

        self.qr_empty_label = Gtk.Label(label="Enter text or Wi-Fi details")
        self.qr_empty_label.add_css_class("dim-label")
        self.qr_empty_label.set_wrap(True)
        self.qr_empty_label.set_justify(Gtk.Justification.CENTER)
        empty_inner.append(self.qr_empty_label)

        empty_box.append(empty_inner)
        self.qr_preview_stack.add_named(empty_box, "empty")

        stage = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        stage.add_css_class("qr-stage")
        stage.set_overflow(Gtk.Overflow.HIDDEN)
        stage.set_halign(Gtk.Align.CENTER)
        stage.set_valign(Gtk.Align.CENTER)
        stage.set_vexpand(False)
        self.qr_picture = Gtk.Picture()
        self.qr_picture.set_size_request(240, 240)
        self.qr_picture.set_can_shrink(True)
        self.qr_picture.set_content_fit(Gtk.ContentFit.CONTAIN)
        stage.append(self.qr_picture)
        self.qr_preview_stack.add_named(stage, "ready")
        self.qr_preview_stack.set_visible_child_name("empty")

        preview_card.append(self.qr_preview_stack)

        # Action pills below the QR preview.
        gen_actions = Adw.WrapBox(
            child_spacing=10,
            line_spacing=10,
            align=0.5,
            justify=Adw.JustifyMode.NONE,
        )
        gen_actions.set_halign(Gtk.Align.CENTER)

        self.save_qr_btn = Gtk.Button()
        self.save_qr_btn.set_child(
            Adw.ButtonContent(icon_name="document-save-symbolic", label="Save…")
        )
        self.save_qr_btn.add_css_class("suggested-action")
        self.save_qr_btn.add_css_class("pill")
        self.save_qr_btn.set_action_name("win.save-qr")
        self.save_qr_btn.set_tooltip_text("Save QR Code as PNG or SVG (Ctrl+S)")
        gen_actions.append(self.save_qr_btn)

        self.copy_qr_btn = Gtk.Button()
        self.copy_qr_btn.set_child(
            Adw.ButtonContent(icon_name="edit-copy-symbolic", label="Copy")
        )
        self.copy_qr_btn.add_css_class("pill")
        self.copy_qr_btn.set_action_name("win.copy-qr")
        self.copy_qr_btn.set_tooltip_text("Copy QR Code Image to Clipboard")
        gen_actions.append(self.copy_qr_btn)

        self.verify_qr_btn = Gtk.Button()
        self.verify_qr_btn.set_child(
            Adw.ButtonContent(icon_name="scanner-symbolic", label="Test Scan")
        )
        self.verify_qr_btn.add_css_class("pill")
        self.verify_qr_btn.set_action_name("win.scan-generated")
        self.verify_qr_btn.set_tooltip_text("Verify Generated QR Code with Scanner")
        gen_actions.append(self.verify_qr_btn)

        preview_card.append(gen_actions)
        body.append(preview_card)

        # Input group.
        input_group = Adw.PreferencesGroup(title="Content")

        self.mode_row = Adw.ComboRow(
            title="QR Code Type",
            model=Gtk.StringList.new(["Text or URL", "Wi-Fi Network"]),
        )
        self.mode_row.connect("notify::selected", self._on_gen_mode_changed)
        input_group.add(self.mode_row)

        # Free-form text / URL input row.
        self.text_input_row = Adw.PreferencesRow()
        self.text_input_row.set_activatable(False)

        text_overlay = Gtk.Overlay()
        text_scroller = Gtk.ScrolledWindow()
        text_scroller.add_css_class("result-scroller")
        text_scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        text_scroller.set_min_content_height(78)
        text_scroller.set_max_content_height(150)
        text_scroller.set_propagate_natural_height(True)

        self.gen_textview = Gtk.TextView()
        self.gen_textview.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.gen_textview.set_top_margin(10)
        self.gen_textview.set_bottom_margin(10)
        self.gen_textview.set_left_margin(10)
        self.gen_textview.set_right_margin(10)
        self.gen_textview.add_css_class("gen-textview")
        self.gen_textview.get_buffer().connect("changed", self._on_gen_input_changed)
        text_scroller.set_child(self.gen_textview)
        text_overlay.set_child(text_scroller)

        self.gen_placeholder = Gtk.Label(label="https://example.com or any text…")
        self.gen_placeholder.add_css_class("gen-placeholder")
        self.gen_placeholder.set_halign(Gtk.Align.START)
        self.gen_placeholder.set_valign(Gtk.Align.START)
        self.gen_placeholder.set_margin_top(14)
        self.gen_placeholder.set_margin_start(18)
        self.gen_placeholder.set_can_target(False)
        text_overlay.add_overlay(self.gen_placeholder)

        self.text_input_row.set_child(text_overlay)
        input_group.add(self.text_input_row)

        # Wi-Fi input rows (hidden when mode == Text/URL).
        self.wifi_ssid_row = Adw.EntryRow(title="Network Name (SSID)")
        self.wifi_ssid_row.set_visible(False)
        self.wifi_ssid_row.connect("changed", self._on_gen_input_changed)
        input_group.add(self.wifi_ssid_row)

        self.wifi_pass_row = Adw.PasswordEntryRow(title="Password")
        self.wifi_pass_row.set_visible(False)
        self.wifi_pass_row.connect("changed", self._on_gen_input_changed)
        input_group.add(self.wifi_pass_row)

        self.wifi_sec_row = Adw.ComboRow(
            title="Security",
            model=Gtk.StringList.new(["WPA / WPA2", "WEP", "None"]),
        )
        self.wifi_sec_row.set_visible(False)
        self.wifi_sec_row.connect("notify::selected", self._on_wifi_security_changed)
        input_group.add(self.wifi_sec_row)

        self.wifi_hidden_row = Adw.SwitchRow(title="Hidden Network")
        self.wifi_hidden_row.set_visible(False)
        self.wifi_hidden_row.connect("notify::active", self._on_gen_input_changed)
        input_group.add(self.wifi_hidden_row)

        body.append(input_group)

        # Appearance group (visual picker rows with live QR thumbnails).
        style_group = Adw.PreferencesGroup(title="Appearance")

        self.module_row, self.module_thumb = self._make_visual_picker_row(
            "Module Style", "Classic", self._open_module_picker
        )
        style_group.add(self.module_row)

        self.eye_row, self.eye_thumb = self._make_visual_picker_row(
            "Corner Eyes", "Square", self._open_eye_picker
        )
        style_group.add(self.eye_row)

        self.frame_row, self.frame_thumb = self._make_visual_picker_row(
            "Frame", "None", self._open_frame_picker
        )
        style_group.add(self.frame_row)

        self.frame_text_row = Adw.EntryRow(title="Frame Label")
        self.frame_text_row.set_text("SCAN ME")
        self.frame_text_row.set_visible(False)
        self.frame_text_row.connect("changed", self._on_style_changed)
        style_group.add(self.frame_text_row)

        self.theme_row, self.theme_thumb = self._make_visual_picker_row(
            "Color Theme", "Classic Black", self._open_theme_picker
        )
        style_group.add(self.theme_row)

        color_dialog = Gtk.ColorDialog(with_alpha=False)

        self.fg_color_btn = Gtk.ColorDialogButton(dialog=color_dialog, rgba=_hex_to_rgba("#111111"))
        self.fg_color_btn.set_valign(Gtk.Align.CENTER)
        self.fg_color_btn.connect("notify::rgba", self._on_style_changed)
        self.fg_color_row = Adw.ActionRow(title="Foreground Color")
        self.fg_color_row.add_suffix(self.fg_color_btn)
        self.fg_color_row.set_visible(False)
        style_group.add(self.fg_color_row)

        self.eye_color_btn = Gtk.ColorDialogButton(dialog=color_dialog, rgba=_hex_to_rgba("#3584e4"))
        self.eye_color_btn.set_valign(Gtk.Align.CENTER)
        self.eye_color_btn.connect("notify::rgba", self._on_style_changed)
        self.eye_color_row = Adw.ActionRow(title="Corner Eye Color")
        self.eye_color_row.add_suffix(self.eye_color_btn)
        self.eye_color_row.set_visible(False)
        style_group.add(self.eye_color_row)

        self.bg_color_btn = Gtk.ColorDialogButton(dialog=color_dialog, rgba=_hex_to_rgba("#ffffff"))
        self.bg_color_btn.set_valign(Gtk.Align.CENTER)
        self.bg_color_btn.connect("notify::rgba", self._on_style_changed)
        self.bg_color_row = Adw.ActionRow(title="Background Color")
        self.bg_color_row.add_suffix(self.bg_color_btn)
        self.bg_color_row.set_visible(False)
        style_group.add(self.bg_color_row)

        body.append(style_group)

        # Center Icon group.
        logo_group = Adw.PreferencesGroup(title="Center Icon")

        self.logo_mode_row = Adw.ComboRow(
            title="Icon Source",
            model=Gtk.StringList.new(["None", "Website Favicon", "Custom Image", "Wi-Fi Symbol"]),
        )
        self.logo_mode_row.connect("notify::selected", self._on_logo_mode_changed)
        logo_group.add(self.logo_mode_row)

        self.favicon_row = Adw.ActionRow(
            title="Website Icon",
            subtitle="Enter a public URL to fetch its icon automatically",
        )
        self.favicon_row.set_use_markup(False)
        self.favicon_row.set_visible(False)
        self.favicon_reload_btn = Gtk.Button(icon_name="view-refresh-symbolic")
        self.favicon_reload_btn.set_valign(Gtk.Align.CENTER)
        self.favicon_reload_btn.set_tooltip_text("Refetch Website Icon")
        self.favicon_reload_btn.connect("clicked", lambda *_: self._trigger_favicon_fetch(force=True))
        self.favicon_row.add_suffix(self.favicon_reload_btn)
        logo_group.add(self.favicon_row)

        self.custom_logo_row = Adw.ActionRow(
            title="Custom Image",
            subtitle="No file selected",
        )
        self.custom_logo_row.set_use_markup(False)
        self.custom_logo_row.set_visible(False)
        choose_logo_btn = Gtk.Button()
        choose_logo_btn.set_child(Adw.ButtonContent(icon_name="document-open-symbolic", label="Choose…"))
        choose_logo_btn.set_valign(Gtk.Align.CENTER)
        choose_logo_btn.connect("clicked", self._on_choose_logo_clicked)
        self.custom_logo_row.add_suffix(choose_logo_btn)
        logo_group.add(self.custom_logo_row)

        self.logo_shape_row = Adw.ComboRow(
            title="Icon Shape",
            model=Gtk.StringList.new(["Rounded Square", "Circle"]),
        )
        self.logo_shape_row.set_visible(False)
        self.logo_shape_row.connect("notify::selected", self._on_style_changed)
        logo_group.add(self.logo_shape_row)

        body.append(logo_group)

        # Options group.
        params_group = Adw.PreferencesGroup(title="Options")
        self.ec_row = Adw.ComboRow(
            title="Error Correction",
            subtitle="Resilience against damage or glare",
            model=Gtk.StringList.new(
                ["Low (L · 7%)", "Medium (M · 15%)", "Quartile (Q · 25%)", "High (H · 30%)"]
            ),
        )
        self.ec_row.set_selected(1)
        self.ec_row.connect("notify::selected", self._on_gen_input_changed)
        params_group.add(self.ec_row)

        self.export_format_row = Adw.ComboRow(
            title="Export Format",
            subtitle="File format used when saving",
            model=Gtk.StringList.new(["PNG Image (1024 px)", "SVG Vector"]),
        )
        self.export_format_row.set_selected(0)
        params_group.add(self.export_format_row)
        body.append(params_group)

        clamp.set_child(body)
        scroller.set_child(clamp)
        return scroller

    def _on_tab_changed(self, stack: Adw.ViewStack, _pspec) -> None:
        tab = stack.get_visible_child_name()
        if tab != "scan" and self.camera.active:
            self._stop_camera(clear_view=False)
        self._update_actions()
        self._update_gen_actions()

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
            self.start_scan(value, label="Dropped Image")
            return True
        return False

    # --- Scanning actions ---

    def _on_open_action(self, _action, _param) -> None:
        if self.busy:
            return
        self._stop_camera(clear_view=False)
        dialog = Gtk.FileDialog(title="Select Image")

        img_filter = Gtk.FileFilter()
        img_filter.set_name("Images")
        for pattern in ("*.png", "*.jpg", "*.jpeg", "*.webp", "*.avif", "*.heic", "*.bmp", "*.gif", "*.tif", "*.tiff"):
            img_filter.add_pattern(pattern)
            img_filter.add_pattern(pattern.upper())

        all_filter = Gtk.FileFilter()
        all_filter.set_name("All Files")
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

    def _on_screenshot_action(self, _action, _param) -> None:
        if self.busy:
            return
        self._stop_camera(clear_view=False)
        capture_screen_async(self, self._on_screen_captured)

    def _on_screen_captured(self, source: bytes | str | None, error: str) -> None:
        if error:
            self._show_toast(error)
            return
        if source is not None:
            self.start_scan(source, label="Screen Capture")

    def _on_camera_action(self, _action, _param) -> None:
        if self.busy:
            return
        if self.camera.active:
            self._stop_camera(clear_view=True)
            return

        self.camera.start_async(self, self._on_camera_started)

    def _on_camera_started(self, ok: bool, error: str) -> None:
        if not ok:
            self._show_toast(error)
            return

        self.view_stack.set_visible_child_name("scan")
        self.scan_stack.set_visible_child_name("scan")
        self.results = []
        self.selector_row.set_visible(False)
        self.content_row.set_visible(False)
        self.output.get_buffer().set_text("")
        self.preview_frame.remove_css_class("scan-error")
        self.preview.set_surface(None)
        self.preview.set_outline(())
        self.preview.set_state("scanning")
        self.compact_title.set_subtitle("Camera")
        self._set_status("Scanning with Camera", "Point your camera at a QR code…", "scanning")
        self._update_actions()

    def _stop_camera(self, clear_view: bool) -> None:
        if not self.camera.active:
            return
        self.camera.stop()
        if clear_view:
            self._reset_scan_view()
        else:
            self._update_actions()

    def _on_camera_frame(self, surface) -> None:
        if self.camera.active:
            self.preview.set_surface(surface)

    def _on_camera_detected(self, surface, results: list[Result]) -> None:
        self.preview.set_surface(surface)
        self.busy = False
        self.results = results
        self.compact_title.set_subtitle("Camera Snapshot")
        if len(results) > 1:
            items = [f"QR {i + 1} of {len(results)}" for i in range(len(results))]
            self.selector_model.splice(0, self.selector_model.get_n_items(), items)
            self.selector_row.set_subtitle(f"{len(results)} codes found")
            self.selector_row.set_selected(0)
            self.selector_row.set_visible(True)
        else:
            self.selector_row.set_visible(False)
        self._select_result(0)
        self._update_actions()

    def _on_camera_error(self, message: str) -> None:
        self._reset_scan_view()
        self._show_toast(message)

    def _on_paste_action(self, _action, _param) -> None:
        if self.busy:
            return
        # When focus is inside an editable input on the Create tab, delegate to standard text paste.
        if self.view_stack.get_visible_child_name() == "create":
            focus = self.get_focus()
            if isinstance(focus, (Gtk.TextView, Gtk.Text, Gtk.Editable)):
                focus.activate_action("clipboard.paste", None)
                return

        self._stop_camera(clear_view=False)
        clipboard = self.get_clipboard()
        formats = clipboard.get_formats()
        if formats.contain_gtype(Gdk.Texture):
            clipboard.read_texture_async(None, self._on_clipboard_texture)
        elif formats.contain_gtype(Gdk.FileList):
            clipboard.read_value_async(Gdk.FileList, GLib.PRIORITY_DEFAULT, None, self._on_clipboard_files)
        elif formats.contain_gtype(Gio.File):
            clipboard.read_value_async(Gio.File, GLib.PRIORITY_DEFAULT, None, self._on_clipboard_file)
        else:
            self._show_toast("No image found in clipboard")

    def _on_clipboard_texture(self, clipboard: Gdk.Clipboard, result: Gio.AsyncResult) -> None:
        try:
            texture = clipboard.read_texture_finish(result)
        except GLib.Error:
            texture = None
        if texture is not None:
            self.start_scan(texture, label="From Clipboard")
        else:
            self._show_toast("No image found in clipboard")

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
        self._show_toast("No image found in clipboard")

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
        self._show_toast("No image found in clipboard")

    def start_scan(self, source: str | Path | Gdk.Texture | bytes, label: str | None = None) -> None:
        if self.busy:
            return
        self._stop_camera(clear_view=False)

        if self._pending_timer_id:
            GLib.source_remove(self._pending_timer_id)
            self._pending_timer_id = 0

        self._scan_token += 1
        token = self._scan_token
        self.busy = True
        self.results = []
        self._scan_started = time.monotonic()

        subtitle = label if label is not None else Path(str(source)).name
        self.compact_title.set_subtitle(subtitle)
        self.view_stack.set_visible_child_name("scan")
        self.scan_stack.set_visible_child_name("scan")

        self.selector_row.set_visible(False)
        self.selector_model.splice(0, self.selector_model.get_n_items(), [])
        self.content_row.set_visible(False)
        self.output.get_buffer().set_text("")

        self.preview_frame.remove_css_class("scan-error")
        self.preview.set_surface(None)
        self.preview.set_outline(())
        self.preview.set_state("scanning")

        self._set_status("Scanning for QR Code…", "Analyzing image…", "scanning")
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
                items = [f"QR {i + 1} of {len(results)}" for i in range(len(results))]
                self.selector_model.splice(0, self.selector_model.get_n_items(), items)
                self.selector_row.set_subtitle(f"{len(results)} codes found")
                self.selector_row.set_selected(0)
                self.selector_row.set_visible(True)
            else:
                self.selector_row.set_visible(False)
            self._select_result(0)
        else:
            self.content_row.set_visible(False)
            self.preview_frame.add_css_class("scan-error")
            self.preview.set_state("error")
            detail = error or "Try a sharper screenshot or crop closer to the code."
            self._set_status("No QR Code Found", detail, "error")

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
            self._set_status("Link Found", result.host, "url")
        elif result.wifi_ssid:
            self._set_status("Wi-Fi Network", result.wifi_ssid, "wifi")
        else:
            self._set_status("QR Code Text", _plural_chars(len(result.text)), "text")
        self._update_actions()

    def _current_result(self) -> Result | None:
        if not self.results:
            return None
        index = self.selector_row.get_selected()
        if not (0 <= index < len(self.results)):
            index = 0
        return self.results[index]

    def _set_status(self, title: str, subtitle: str, kind: str) -> None:
        self.status_row.set_title(title)
        self.status_row.set_subtitle(subtitle)

        for css in ("accent", "success", "error"):
            self.status_icon.remove_css_class(css)

        if kind == "scanning":
            self.status_icon_stack.set_visible_child_name("spinner")
        else:
            self.status_icon_stack.set_visible_child_name("icon")
            if kind == "url":
                self.status_icon.set_from_icon_name("web-browser-symbolic")
                self.status_icon.add_css_class("accent")
            elif kind == "wifi":
                self.status_icon.set_from_icon_name("network-wireless-symbolic")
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
        on_scan_tab = self.view_stack.get_visible_child_name() == "scan"
        on_active_scan = on_scan_tab and self.scan_stack.get_visible_child_name() == "scan"
        cam_active = self.camera.active

        self.header_actions.set_visible(on_active_scan)

        self._actions["open"].set_enabled(not self.busy)
        self._actions["screenshot"].set_enabled(not self.busy)
        self._actions["camera"].set_enabled(not self.busy)
        self._actions["paste"].set_enabled(not self.busy)
        self._actions["copy"].set_enabled(on_scan_tab and has_result and not self.busy and not cam_active)
        self._actions["open-url"].set_enabled(on_scan_tab and has_url and not self.busy and not cam_active)
        self._actions["clear"].set_enabled(on_active_scan and not self.busy)

        self.stop_cam_button.set_visible(cam_active)
        self.copy_button.set_visible(has_result and not cam_active)
        self.open_button.set_visible(has_url and not cam_active)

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
        self._show_toast("Copied to clipboard")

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
            self._show_toast("Could not open browser. Copy the link instead.")

    def _reset_scan_view(self) -> None:
        self._scan_token += 1
        self.results = []
        self.preview.clear()
        self.preview_frame.remove_css_class("scan-error")
        self.selector_row.set_visible(False)
        self.content_row.set_visible(False)
        self.output.get_buffer().set_text("")
        self.compact_title.set_subtitle("")
        self.scan_stack.set_visible_child_name("empty")
        self._update_actions()

    def _on_clear_action(self, _action, _param) -> None:
        if self.busy:
            return
        self.camera.stop()
        if self.view_stack.get_visible_child_name() == "scan":
            self._reset_scan_view()

    # --- Generator actions ---

    def _on_gen_mode_changed(self, row: Adw.ComboRow, _pspec) -> None:
        is_wifi = row.get_selected() == 1
        self.text_input_row.set_visible(not is_wifi)
        self.wifi_ssid_row.set_visible(is_wifi)
        self.wifi_sec_row.set_visible(is_wifi)
        self.wifi_hidden_row.set_visible(is_wifi)
        self._update_wifi_password_visibility()
        self._schedule_qr_generation()

    def _on_wifi_security_changed(self, _row: Adw.ComboRow, _pspec) -> None:
        self._update_wifi_password_visibility()
        self._schedule_qr_generation()

    def _update_wifi_password_visibility(self) -> None:
        is_wifi = self.mode_row.get_selected() == 1
        sec_idx = self.wifi_sec_row.get_selected()
        needs_pass = is_wifi and sec_idx != 2
        self.wifi_pass_row.set_visible(needs_pass)

    def _current_gen_payload(self) -> str:
        if self.mode_row.get_selected() == 1:
            sec_idx = self.wifi_sec_row.get_selected()
            security = WIFI_SECURITIES[sec_idx] if 0 <= sec_idx < len(WIFI_SECURITIES) else "WPA"
            return build_wifi_payload(
                ssid=self.wifi_ssid_row.get_text(),
                password=self.wifi_pass_row.get_text(),
                security=security,
                hidden=self.wifi_hidden_row.get_active(),
            )
        buf = self.gen_textview.get_buffer()
        start, end = buf.get_bounds()
        return buf.get_text(start, end, True).strip()

    def _current_ec_level(self) -> str:
        idx = self.ec_row.get_selected()
        return EC_LEVELS[idx] if 0 <= idx < len(EC_LEVELS) else "M"

    def _on_gen_input_changed(self, *_args) -> None:
        buf = self.gen_textview.get_buffer()
        self.gen_placeholder.set_visible(buf.get_char_count() == 0)
        if self.logo_mode_row.get_selected() == 1:
            self._schedule_favicon_fetch()
        self._schedule_qr_generation()

    def _make_visual_picker_row(
        self, title: str, initial_subtitle: str, on_activate
    ) -> tuple[Adw.ActionRow, Gtk.Picture]:
        row = Adw.ActionRow(title=title, subtitle=initial_subtitle)
        row.set_activatable(True)
        row.connect("activated", lambda *_: on_activate())

        thumb_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        thumb_box.add_css_class("style-thumb")
        thumb_box.set_overflow(Gtk.Overflow.HIDDEN)
        thumb_box.set_valign(Gtk.Align.CENTER)
        thumb_box.set_size_request(40, 40)

        pic = Gtk.Picture()
        pic.set_size_request(40, 40)
        pic.set_can_shrink(True)
        pic.set_content_fit(Gtk.ContentFit.CONTAIN)
        thumb_box.append(pic)
        row.add_prefix(thumb_box)

        chevron = Gtk.Image.new_from_icon_name("go-next-symbolic")
        chevron.add_css_class("dim-label")
        chevron.set_valign(Gtk.Align.CENTER)
        row.add_suffix(chevron)
        return row, pic

    def _current_colors(self) -> tuple[str, str, str, str]:
        if self._theme_id == "custom":
            fg = _rgba_to_hex(self.fg_color_btn.get_rgba())
            return (fg, fg, _rgba_to_hex(self.eye_color_btn.get_rgba()), _rgba_to_hex(self.bg_color_btn.get_rgba()))
        for item in COLOR_THEMES:
            if item[0] == self._theme_id:
                return (item[2], item[3], item[4], item[5])
        return ("#111111", "#111111", "#111111", "#ffffff")

    def _refresh_style_thumbnails(self) -> None:
        fg1, fg2, eye_col, bg_col = self._current_colors()
        base = QrStyle(
            module_style=self._module_style,
            eye_style=self._eye_style,
            frame_style="none",
            fg_color=fg1,
            fg_color2=fg2,
            eye_color=eye_col,
            bg_color=bg_col,
        )
        framed = QrStyle(
            module_style=self._module_style,
            eye_style=self._eye_style,
            frame_style=self._frame_style,
            frame_text=self.frame_text_row.get_text(),
            fg_color=fg1,
            fg_color2=fg2,
            eye_color=eye_col,
            bg_color=bg_col,
        )
        render_preview_texture_async(base, 120, self.module_thumb.set_paintable)
        render_preview_texture_async(base, 120, self.eye_thumb.set_paintable)
        render_preview_texture_async(framed, 120, self.frame_thumb.set_paintable)
        render_preview_texture_async(base, 120, self.theme_thumb.set_paintable)

    def _open_module_picker(self) -> None:
        fg1, fg2, eye_col, bg_col = self._current_colors()
        options = [
            (
                opt_id,
                label,
                QrStyle(
                    module_style=opt_id,
                    eye_style=self._eye_style,
                    frame_style="none",
                    fg_color=fg1,
                    fg_color2=fg2,
                    eye_color=eye_col,
                    bg_color=bg_col,
                ),
            )
            for opt_id, label in MODULE_STYLES
        ]
        dialog = StylePickerDialog(
            "Module Style", options, self._module_style, self.select_module_style
        )
        dialog.present(self)

    def _open_eye_picker(self) -> None:
        fg1, fg2, eye_col, bg_col = self._current_colors()
        options = [
            (
                opt_id,
                label,
                QrStyle(
                    module_style=self._module_style,
                    eye_style=opt_id,
                    frame_style="none",
                    fg_color=fg1,
                    fg_color2=fg2,
                    eye_color=eye_col,
                    bg_color=bg_col,
                ),
            )
            for opt_id, label in EYE_STYLES
        ]
        dialog = StylePickerDialog(
            "Corner Eyes", options, self._eye_style, self.select_eye_style
        )
        dialog.present(self)

    def _open_frame_picker(self) -> None:
        fg1, fg2, eye_col, bg_col = self._current_colors()
        label_text = self.frame_text_row.get_text() or "SCAN ME"
        options = [
            (
                opt_id,
                label,
                QrStyle(
                    module_style=self._module_style,
                    eye_style=self._eye_style,
                    frame_style=opt_id,
                    frame_text=label_text,
                    fg_color=fg1,
                    fg_color2=fg2,
                    eye_color=eye_col,
                    bg_color=bg_col,
                ),
            )
            for opt_id, label in FRAME_STYLES
        ]
        dialog = StylePickerDialog(
            "Frame", options, self._frame_style, self.select_frame_style, tall_previews=True
        )
        dialog.present(self)

    def _open_theme_picker(self) -> None:
        options = []
        for theme_id, label, fg1, fg2, eye_col, bg_col in COLOR_THEMES:
            if theme_id == "custom":
                fg = _rgba_to_hex(self.fg_color_btn.get_rgba())
                fg1, fg2 = fg, fg
                eye_col = _rgba_to_hex(self.eye_color_btn.get_rgba())
                bg_col = _rgba_to_hex(self.bg_color_btn.get_rgba())
            options.append(
                (
                    theme_id,
                    label,
                    QrStyle(
                        module_style=self._module_style,
                        eye_style=self._eye_style,
                        frame_style=self._frame_style,
                        frame_text=self.frame_text_row.get_text() or "SCAN ME",
                        fg_color=fg1,
                        fg_color2=fg2,
                        eye_color=eye_col,
                        bg_color=bg_col,
                    ),
                )
            )
        dialog = StylePickerDialog(
            "Color Theme",
            options,
            self._theme_id,
            self.select_theme,
            tall_previews=self._frame_style in LABELED_FRAMES,
        )
        dialog.present(self)

    def select_module_style(self, style_id: str) -> None:
        self._module_style = style_id
        label = dict(MODULE_STYLES).get(style_id, style_id)
        self.module_row.set_subtitle(label)
        self._refresh_style_thumbnails()
        self._schedule_qr_generation()

    def select_eye_style(self, style_id: str) -> None:
        self._eye_style = style_id
        label = dict(EYE_STYLES).get(style_id, style_id)
        self.eye_row.set_subtitle(label)
        self._refresh_style_thumbnails()
        self._schedule_qr_generation()

    def select_frame_style(self, frame_id: str) -> None:
        self._frame_style = frame_id
        label = dict(FRAME_STYLES).get(frame_id, frame_id)
        self.frame_row.set_subtitle(label)
        has_label = frame_id in LABELED_FRAMES
        self.frame_text_row.set_visible(has_label)
        self.qr_picture.set_size_request(240, 286 if has_label else 240)
        self._refresh_style_thumbnails()
        self._schedule_qr_generation()

    def select_theme(self, theme_id: str) -> None:
        self._theme_id = theme_id
        label = next((item[1] for item in COLOR_THEMES if item[0] == theme_id), theme_id)
        self.theme_row.set_subtitle(label)
        is_custom = theme_id == "custom"
        self.fg_color_row.set_visible(is_custom)
        self.eye_color_row.set_visible(is_custom)
        self.bg_color_row.set_visible(is_custom)
        self._refresh_style_thumbnails()
        self._schedule_qr_generation()

    def _on_style_changed(self, *_args) -> None:
        self._refresh_style_thumbnails()
        self._schedule_qr_generation()

    def _on_logo_mode_changed(self, row: Adw.ComboRow, _pspec) -> None:
        mode = row.get_selected()
        self.favicon_row.set_visible(mode == 1)
        self.custom_logo_row.set_visible(mode == 2)
        self.logo_shape_row.set_visible(mode != 0)
        if mode == 1:
            self._trigger_favicon_fetch(force=False)
        self._update_ec_subtitle()
        self._schedule_qr_generation()

    def _update_ec_subtitle(self) -> None:
        if self._current_qr_style().has_logo:
            self.ec_row.set_subtitle("Automatically using High (H · 30%) for center icon")
        else:
            self.ec_row.set_subtitle("Resilience against damage or glare")

    def _schedule_favicon_fetch(self) -> None:
        if self._favicon_debounce_id:
            GLib.source_remove(self._favicon_debounce_id)
            self._favicon_debounce_id = 0
        self._favicon_debounce_id = GLib.timeout_add(400, self._debounced_favicon_fetch)

    def _debounced_favicon_fetch(self) -> bool:
        self._favicon_debounce_id = 0
        self._trigger_favicon_fetch(force=False)
        return False

    def _trigger_favicon_fetch(self, force: bool = False) -> None:
        domain = extract_domain(self._current_gen_payload())
        if not domain:
            self._favicon_domain = ""
            self._favicon_png = None
            self.favicon_row.set_subtitle("Enter a public URL to fetch its icon automatically")
            self._update_ec_subtitle()
            self._schedule_qr_generation()
            return
        if not force and domain == self._favicon_domain and self._favicon_png is not None:
            return
        self._favicon_domain = domain
        self.favicon_row.set_subtitle(f"Fetching icon for {domain}…")
        fetch_favicon_async(domain, on_done=self._on_favicon_loaded, force=force)

    def _on_favicon_loaded(self, domain: str, png: bytes | None, error: str) -> bool:
        if domain != self._favicon_domain:
            return False
        if png is not None:
            self._favicon_png = png
            self.favicon_row.set_subtitle(f"Loaded icon for {domain}")
        else:
            self._favicon_png = None
            self.favicon_row.set_subtitle(error or f"No icon found for {domain}")
        self._update_ec_subtitle()
        self._schedule_qr_generation()
        return False

    def _on_choose_logo_clicked(self, _button: Gtk.Button) -> None:
        dialog = Gtk.FileDialog(title="Select Center Icon")
        img_filter = Gtk.FileFilter()
        img_filter.set_name("Images")
        for pattern in ("*.png", "*.svg", "*.jpg", "*.jpeg", "*.webp", "*.ico", "*.bmp", "*.gif"):
            img_filter.add_pattern(pattern)
            img_filter.add_pattern(pattern.upper())
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(img_filter)
        dialog.set_filters(filters)
        dialog.set_default_filter(img_filter)
        dialog.open(self, None, self._on_logo_file_chosen)

    def _on_logo_file_chosen(self, dialog: Gtk.FileDialog, result: Gio.AsyncResult) -> None:
        try:
            file = dialog.open_finish(result)
        except GLib.Error:
            return
        if file is None:
            return
        path = file.get_path()
        if not path:
            return
        try:
            self._custom_logo_png = load_logo_file(path)
            self._custom_logo_name = Path(path).name
            self.custom_logo_row.set_subtitle(self._custom_logo_name)
            self._update_ec_subtitle()
            self._schedule_qr_generation()
        except ValueError as error:
            self._show_toast(str(error))

    def _current_qr_style(self) -> QrStyle:
        l_mode = self.logo_mode_row.get_selected()
        s_idx = self.logo_shape_row.get_selected()
        fg1, fg2, eye_col, bg_col = self._current_colors()

        logo_png: bytes | None = None
        logo_wifi = False
        if l_mode == 1:
            logo_png = self._favicon_png
        elif l_mode == 2:
            logo_png = self._custom_logo_png
        elif l_mode == 3:
            logo_wifi = True

        return QrStyle(
            module_style=self._module_style,
            eye_style=self._eye_style,
            frame_style=self._frame_style,
            frame_text=self.frame_text_row.get_text(),
            fg_color=fg1,
            fg_color2=fg2,
            eye_color=eye_col,
            bg_color=bg_col,
            logo_png=logo_png,
            logo_shape="circle" if s_idx == 1 else "rounded",
            logo_wifi=logo_wifi,
        )

    def _schedule_qr_generation(self) -> None:
        if self._gen_debounce_id:
            GLib.source_remove(self._gen_debounce_id)
            self._gen_debounce_id = 0
        self._gen_debounce_id = GLib.timeout_add(120, self._run_qr_generation)

    def _run_qr_generation(self) -> bool:
        self._gen_debounce_id = 0
        payload = self._current_gen_payload()
        self._gen_payload = payload
        self._gen_token += 1
        token = self._gen_token

        if not payload:
            self._gen_png_bytes = None
            self.qr_picture.set_paintable(None)
            self.qr_empty_label.set_label("Enter text or Wi-Fi details")
            self.qr_preview_stack.set_visible_child_name("empty")
            self._update_gen_actions()
            return False

        style = self._current_qr_style()
        self._update_ec_subtitle()
        generate_qr_async(
            payload,
            ec_level=self._current_ec_level(),
            on_done=lambda data, err, t=token: self._on_qr_generated(t, data, err),
            size=640,
            style=style,
        )
        return False

    def _on_qr_generated(self, token: int, data: bytes | None, error: str) -> bool:
        if token != self._gen_token:
            return False

        if error or not data:
            self._gen_png_bytes = None
            self.qr_picture.set_paintable(None)
            self.qr_empty_label.set_label(error or "Could not generate QR code")
            self.qr_preview_stack.set_visible_child_name("empty")
        else:
            self._gen_png_bytes = data
            try:
                texture = Gdk.Texture.new_from_bytes(GLib.Bytes.new(data))
                self.qr_picture.set_paintable(texture)
                self.qr_preview_stack.set_visible_child_name("ready")
            except GLib.Error:
                self._gen_png_bytes = None
                self.qr_empty_label.set_label("Could not render QR code")
                self.qr_preview_stack.set_visible_child_name("empty")

        self._update_gen_actions()
        return False

    def _update_gen_actions(self) -> None:
        ready = bool(self._gen_png_bytes and self._gen_payload)
        on_create = self.view_stack.get_visible_child_name() == "create"
        self._actions["save-qr"].set_enabled(ready and on_create)
        self._actions["copy-qr"].set_enabled(ready and on_create)
        self._actions["scan-generated"].set_enabled(ready and on_create)

    def _current_export_format(self) -> str:
        return "svg" if self.export_format_row.get_selected() == 1 else "png"

    def _on_save_qr_action(self, _action, _param) -> None:
        if not self._gen_payload:
            return
        fmt = self._current_export_format()
        dialog = Gtk.FileDialog(title="Save QR Code", initial_name=f"qr-code.{fmt}")

        png_filter = Gtk.FileFilter()
        png_filter.set_name("PNG Image (*.png)")
        png_filter.add_pattern("*.png")

        svg_filter = Gtk.FileFilter()
        svg_filter.set_name("SVG Vector Image (*.svg)")
        svg_filter.add_pattern("*.svg")

        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(png_filter)
        filters.append(svg_filter)
        dialog.set_filters(filters)
        dialog.set_default_filter(svg_filter if fmt == "svg" else png_filter)
        dialog.save(self, None, self._on_save_qr_chosen)

    def _on_save_qr_chosen(self, dialog: Gtk.FileDialog, result: Gio.AsyncResult) -> None:
        try:
            file = dialog.save_finish(result)
        except GLib.Error:
            return
        if file is None:
            return
        path = file.get_path()
        if not path:
            return
        export_qr_async(
            self._gen_payload,
            path,
            ec_level=self._current_ec_level(),
            on_done=self._on_qr_exported,
            size=1024,
            style=self._current_qr_style(),
            fmt=self._current_export_format(),
        )

    def _on_qr_exported(self, saved_path: Path | None, error: str) -> bool:
        if error or saved_path is None:
            self._show_toast(error or "Could not save QR code")
        else:
            self._show_toast(f"Saved {saved_path.name}")
        return False

    def _on_copy_qr_action(self, _action, _param) -> None:
        if not self._gen_png_bytes:
            return
        try:
            texture = Gdk.Texture.new_from_bytes(GLib.Bytes.new(self._gen_png_bytes))
            self.get_clipboard().set(texture)
            self._show_toast("QR code copied to clipboard")
        except GLib.Error:
            self._show_toast("Could not copy QR code")

    def _on_scan_generated_action(self, _action, _param) -> None:
        if not self._gen_png_bytes:
            return
        self.start_scan(self._gen_png_bytes, label="Generated QR Code")

    # --- Dialogs & feedback ---

    def _on_shortcuts_action(self, _action, _param) -> None:
        dialog = Adw.ShortcutsDialog()

        scan_section = Adw.ShortcutsSection(title="Scanning")
        scan_section.add(Adw.ShortcutsItem.new("Open File", "<Ctrl>O"))
        scan_section.add(Adw.ShortcutsItem.new("Capture Screen Region", "<Ctrl><Shift>S"))
        scan_section.add(Adw.ShortcutsItem.new("Paste Screenshot", "<Ctrl>V"))
        scan_section.add(Adw.ShortcutsItem.new("Scan with Camera", "<Ctrl>K"))
        scan_section.add(Adw.ShortcutsItem.new("Clear", "Escape"))
        dialog.add(scan_section)

        result_section = Adw.ShortcutsSection(title="Results & Creation")
        result_section.add(Adw.ShortcutsItem.new("Copy Decoded Content", "<Ctrl><Shift>C"))
        result_section.add(Adw.ShortcutsItem.new("Open Link", "<Ctrl>Return"))
        result_section.add(Adw.ShortcutsItem.new("Save Generated QR Code", "<Ctrl>S"))
        dialog.add(result_section)

        app_section = Adw.ShortcutsSection(title="Application")
        app_section.add(Adw.ShortcutsItem.new("Switch to Scan", "<Alt>1"))
        app_section.add(Adw.ShortcutsItem.new("Switch to Create", "<Alt>2"))
        app_section.add(Adw.ShortcutsItem.new("Keyboard Shortcuts", "<Ctrl>question"))
        app_section.add(Adw.ShortcutsItem.new("Close Window", "<Ctrl>W"))
        app_section.add(Adw.ShortcutsItem.new("Quit", "<Ctrl>Q"))
        dialog.add(app_section)

        dialog.present(self)

    def _on_about_action(self, _action, _param) -> None:
        about = Adw.AboutDialog(
            application_name=APP_NAME,
            application_icon=APP_ICON,
            developer_name="FPP-Labs",
            version=APP_VERSION,
            license_type=Gtk.License.MIT_X11,
            website="https://github.com/FPP-Labs/QR_PC",
            issue_url="https://github.com/FPP-Labs/QR_PC/issues",
            comments=(
                "Scan and create styled QR codes completely offline using ZXing."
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
        GLib.set_prgname(APP_ID)

        quit_action = Gio.SimpleAction.new("quit", None)
        quit_action.connect("activate", lambda *_: self.quit())
        self.add_action(quit_action)

        self.set_accels_for_action("win.open", ["<Ctrl>o"])
        self.set_accels_for_action("win.screenshot", ["<Ctrl><Shift>s"])
        self.set_accels_for_action("win.camera", ["<Ctrl>k"])
        self.set_accels_for_action("win.paste", ["<Ctrl>v"])
        self.set_accels_for_action("win.copy", ["<Ctrl><Shift>c"])
        self.set_accels_for_action("win.open-url", ["<Ctrl>Return"])
        self.set_accels_for_action("win.save-qr", ["<Ctrl>s"])
        self.set_accels_for_action("win.clear", ["Escape"])
        self.set_accels_for_action("win.tab-scan", ["<Alt>1"])
        self.set_accels_for_action("win.tab-create", ["<Alt>2"])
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
        Gtk.Window.set_default_icon_name(APP_ICON)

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
