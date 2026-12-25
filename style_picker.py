from collections.abc import Callable
import hashlib
import threading

import gi

gi.require_version("Adw", "1")
gi.require_version("Gdk", "4.0")
gi.require_version("GLib", "2.0")
gi.require_version("Gtk", "4.0")
from gi.repository import Adw, Gdk, GLib, Gtk

from generator import LABELED_FRAMES, PREVIEW_URL, QrStyle, render_qr_png

_TEXTURE_CACHE: dict[tuple, Gdk.Texture] = {}


def _style_cache_key(style: QrStyle, size: int) -> tuple:
    frame_text = (
        (style.frame_text or "SCAN ME").strip()[:28]
        if style.frame_style in LABELED_FRAMES
        else ""
    )
    logo_digest = (
        hashlib.blake2b(style.logo_png, digest_size=16).digest()
        if style.logo_png
        else b""
    )
    return (
        size,
        style.module_style,
        style.eye_style,
        style.frame_style,
        frame_text,
        style.fg_color,
        style.fg_color2,
        style.eye_color,
        style.bg_color,
        style.logo_shape,
        style.logo_wifi,
        logo_digest,
    )


def render_preview_texture_async(
    style: QrStyle,
    size: int,
    on_ready: Callable[[Gdk.Texture], None],
) -> None:
    key = _style_cache_key(style, size)
    cached = _TEXTURE_CACHE.get(key)
    if cached is not None:
        on_ready(cached)
        return

    def worker() -> None:
        try:
            png = render_qr_png(PREVIEW_URL, ec_level="M", size=size, style=style)
        except Exception:
            return

        def finish() -> bool:
            try:
                tex = Gdk.Texture.new_from_bytes(GLib.Bytes.new(png))
            except GLib.Error:
                return False
            if len(_TEXTURE_CACHE) > 96:
                _TEXTURE_CACHE.clear()
            _TEXTURE_CACHE[key] = tex
            on_ready(tex)
            return False

        GLib.idle_add(finish)

    threading.Thread(target=worker, daemon=True).start()


class StylePickerDialog(Adw.Dialog):
    """Visual GNOME card gallery showing live QR previews pointing to https://github.com/FPP-Labs."""

    def __init__(
        self,
        title: str,
        options: list[tuple[str, str, QrStyle]],
        selected_id: str,
        on_selected: Callable[[str], None],
        tall_previews: bool = False,
    ) -> None:
        super().__init__(title=title)
        self.set_content_width(640)
        self.set_content_height(560)

        self._on_selected = on_selected
        self._closed = False
        self.connect("closed", self._on_closed)

        toolbar_view = Adw.ToolbarView()
        header = Adw.HeaderBar()
        header.set_title_widget(
            Adw.WindowTitle(title=title, subtitle="Examples link to github.com/FPP-Labs")
        )
        toolbar_view.add_top_bar(header)

        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        flow = Gtk.FlowBox()
        flow.set_homogeneous(True)
        flow.set_column_spacing(12)
        flow.set_row_spacing(12)
        flow.set_min_children_per_line(2)
        flow.set_max_children_per_line(3)
        flow.set_selection_mode(Gtk.SelectionMode.NONE)
        flow.set_valign(Gtk.Align.START)
        flow.set_margin_top(14)
        flow.set_margin_bottom(18)
        flow.set_margin_start(16)
        flow.set_margin_end(16)

        preview_w = 136
        render_jobs: list[tuple[Gtk.Picture, QrStyle]] = []

        for opt_id, label, preview_style in options:
            is_selected = opt_id == selected_id
            btn = Gtk.Button()
            btn.add_css_class("style-card")
            if is_selected:
                btn.add_css_class("style-card-selected")
            btn.set_tooltip_text(f"{label} — {PREVIEW_URL}")
            btn.connect("clicked", self._make_click_handler(opt_id))

            card_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            card_box.set_halign(Gtk.Align.CENTER)
            card_box.set_valign(Gtk.Align.CENTER)

            is_tall = preview_style.frame_style in LABELED_FRAMES
            img_w = preview_w
            img_h = int(round(preview_w * 1.19)) if is_tall else preview_w

            # Outer holder keeps square and labeled-frame cards vertically aligned in the same grid.
            slot = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            slot.set_size_request(preview_w, int(round(preview_w * 1.19)) if tall_previews else preview_w)
            slot.set_halign(Gtk.Align.CENTER)
            slot.set_valign(Gtk.Align.CENTER)

            aspect = Gtk.AspectFrame(
                xalign=0.5,
                yalign=0.5,
                ratio=img_w / img_h,
                obey_child=False,
            )
            aspect.set_size_request(img_w, img_h)
            aspect.set_halign(Gtk.Align.CENTER)
            aspect.set_valign(Gtk.Align.CENTER)

            img_frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            img_frame.add_css_class("style-card-preview")
            img_frame.set_overflow(Gtk.Overflow.HIDDEN)

            pic = Gtk.Picture()
            pic.set_can_shrink(True)
            pic.set_content_fit(Gtk.ContentFit.CONTAIN)
            img_frame.append(pic)
            aspect.set_child(img_frame)
            slot.append(aspect)
            card_box.append(slot)

            label_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            label_row.set_halign(Gtk.Align.CENTER)

            lbl = Gtk.Label(label=label)
            lbl.add_css_class("style-card-title")
            lbl.set_ellipsize(3)  # Pango.EllipsizeMode.END
            label_row.append(lbl)

            if is_selected:
                check = Gtk.Image.new_from_icon_name("object-select-symbolic")
                check.set_pixel_size(14)
                check.add_css_class("accent")
                label_row.append(check)

            card_box.append(label_row)
            btn.set_child(card_box)
            flow.append(btn)

            key = _style_cache_key(preview_style, 280)
            cached = _TEXTURE_CACHE.get(key)
            if cached is not None:
                pic.set_paintable(cached)
            else:
                render_jobs.append((pic, preview_style))

        scroller.set_child(flow)
        toolbar_view.set_content(scroller)
        self.set_child(toolbar_view)

        if render_jobs:
            threading.Thread(
                target=self._render_all_worker, args=(render_jobs,), daemon=True
            ).start()

    def _on_closed(self, *_args) -> None:
        self._closed = True

    def _make_click_handler(self, opt_id: str) -> Callable[[Gtk.Button], None]:
        def handler(_btn: Gtk.Button) -> None:
            self._on_selected(opt_id)
            self.close()

        return handler

    def _render_all_worker(self, jobs: list[tuple[Gtk.Picture, QrStyle]]) -> None:
        for pic, st in jobs:
            if self._closed:
                return
            try:
                png = render_qr_png(PREVIEW_URL, ec_level="M", size=280, style=st)
            except Exception:
                continue
            key = _style_cache_key(st, 280)

            def apply_tex(target_pic: Gtk.Picture = pic, data: bytes = png, k: tuple = key) -> bool:
                if self._closed:
                    return False
                try:
                    tex = Gdk.Texture.new_from_bytes(GLib.Bytes.new(data))
                except GLib.Error:
                    return False
                if len(_TEXTURE_CACHE) > 96:
                    _TEXTURE_CACHE.clear()
                _TEXTURE_CACHE[k] = tex
                target_pic.set_paintable(tex)
                return False

            GLib.idle_add(apply_tex)
