from math import cos, exp, pi, sin
import time

import cairo
import gi

gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")
from gi.repository import Adw, Gtk


def _rounded_rect(ctx: cairo.Context, x: float, y: float, w: float, h: float, r: float) -> None:
    radius = min(r, w / 2, h / 2)
    ctx.new_sub_path()
    ctx.arc(x + w - radius, y + radius, radius, -pi / 2, 0)
    ctx.arc(x + w - radius, y + h - radius, radius, 0, pi / 2)
    ctx.arc(x + radius, y + h - radius, radius, pi / 2, pi)
    ctx.arc(x + radius, y + radius, radius, pi, 3 * pi / 2)
    ctx.close_path()


class ScanView(Gtk.DrawingArea):
    def __init__(self) -> None:
        super().__init__()
        self.set_vexpand(True)
        self.set_hexpand(True)
        self.set_content_height(260)
        self.add_css_class("scan-canvas")
        self.set_accessible_role(Gtk.AccessibleRole.IMG)

        self.surface: cairo.ImageSurface | None = None
        self.outline: tuple[tuple[float, float], ...] = ()
        self.state = "idle"
        self._state_started = time.monotonic()
        self._tick_id = 0

        self._style_manager = Adw.StyleManager.get_default()
        self._style_manager.connect("notify::dark", lambda *_: self.queue_draw())
        self._style_manager.connect("notify::accent-color-rgba", lambda *_: self.queue_draw())

        self.set_draw_func(self._on_draw)

    def clear(self) -> None:
        self.surface = None
        self.outline = ()
        self.set_state("idle")

    def set_surface(self, surface: cairo.ImageSurface | None) -> None:
        self.surface = surface
        self.queue_draw()

    def set_outline(self, outline: tuple[tuple[float, float], ...]) -> None:
        self.outline = outline
        self.queue_draw()

    def set_state(self, state: str) -> None:
        self.state = state
        self._state_started = time.monotonic()

        self.remove_css_class("scan-ready")
        self.remove_css_class("scan-error")
        if state == "ready":
            self.add_css_class("scan-ready")
        elif state == "error":
            self.add_css_class("scan-error")

        if state in {"scanning", "ready"}:
            self._start_animation()
        else:
            self._stop_animation()
        self.queue_draw()

    def _start_animation(self) -> None:
        if self._tick_id == 0:
            self._tick_id = self.add_tick_callback(self._on_tick)

    def _stop_animation(self) -> None:
        if self._tick_id != 0:
            self.remove_tick_callback(self._tick_id)
            self._tick_id = 0

    def _on_tick(self, _widget: Gtk.Widget, _clock) -> bool:
        if self.state == "ready" and (time.monotonic() - self._state_started) >= 0.7:
            self._tick_id = 0
            self.queue_draw()
            return False
        if self.state not in {"scanning", "ready"}:
            self._tick_id = 0
            return False
        self.queue_draw()
        return True

    def _accent_rgb(self) -> tuple[float, float, float]:
        rgba = self._style_manager.get_accent_color_rgba()
        return (rgba.red, rgba.green, rgba.blue)

    def _success_rgb(self) -> tuple[float, float, float]:
        if self._style_manager.get_dark():
            # GNOME Palette Green 2 (#57e389)
            return (87 / 255, 227 / 255, 137 / 255)
        # GNOME Palette Green 4 (#2ec27e)
        return (46 / 255, 194 / 255, 126 / 255)

    def _on_draw(self, _area: Gtk.DrawingArea, ctx: cairo.Context, width: int, height: int) -> None:
        if width <= 2 or height <= 2:
            return

        is_dark = self._style_manager.get_dark()
        pad = 16.0
        avail_w = max(1.0, width - pad * 2)
        avail_h = max(1.0, height - pad * 2)

        if self.surface is None:
            return

        img_w = self.surface.get_width()
        img_h = self.surface.get_height()
        scale = min(avail_w / max(1, img_w), avail_h / max(1, img_h))
        draw_w = img_w * scale
        draw_h = img_h * scale
        draw_x = (width - draw_w) / 2.0
        draw_y = (height - draw_h) / 2.0

        # Draw framed preview image with gentle rounded corners.
        ctx.save()
        _rounded_rect(ctx, draw_x, draw_y, draw_w, draw_h, 8.0)
        ctx.clip()

        # Subtle neutral backing for images with transparency.
        if is_dark:
            ctx.set_source_rgba(1, 1, 1, 0.04)
        else:
            ctx.set_source_rgba(0, 0, 0, 0.03)
        ctx.rectangle(draw_x, draw_y, draw_w, draw_h)
        ctx.fill()

        ctx.save()
        ctx.translate(draw_x, draw_y)
        ctx.scale(scale, scale)
        ctx.set_source_surface(self.surface, 0, 0)
        pattern = ctx.get_source()
        pattern.set_filter(cairo.FILTER_BILINEAR)
        ctx.paint()
        ctx.restore()

        if self.state == "scanning":
            self._draw_sweep(ctx, draw_x, draw_y, draw_w, draw_h)
        elif self.state == "ready" and len(self.outline) >= 3:
            self._draw_detection(ctx, draw_x, draw_y, draw_w, draw_h)

        ctx.restore()

        # Crisp hairline outline around the image.
        ctx.save()
        _rounded_rect(ctx, draw_x + 0.5, draw_y + 0.5, max(1.0, draw_w - 1.0), max(1.0, draw_h - 1.0), 8.0)
        if is_dark:
            ctx.set_source_rgba(1, 1, 1, 0.12)
        else:
            ctx.set_source_rgba(0, 0, 0, 0.10)
        ctx.set_line_width(1.0)
        ctx.stroke()
        ctx.restore()

    def _draw_sweep(self, ctx: cairo.Context, x: float, y: float, w: float, h: float) -> None:
        elapsed = time.monotonic() - self._state_started
        progress = (1.0 - cos(elapsed * 2.0 * pi / 1.6)) / 2.0
        line_y = y + h * progress
        r, g, b = self._accent_rgb()

        grad = cairo.LinearGradient(0, line_y - 38, 0, line_y + 12)
        grad.add_color_stop_rgba(0.0, r, g, b, 0.0)
        grad.add_color_stop_rgba(0.74, r, g, b, 0.42)
        grad.add_color_stop_rgba(1.0, r, g, b, 0.0)
        ctx.set_source(grad)
        ctx.rectangle(x, line_y - 38, w, 50)
        ctx.fill()

        ctx.set_source_rgba(r, g, b, 0.95)
        ctx.set_line_width(2.2)
        ctx.move_to(x, line_y)
        ctx.line_to(x + w, line_y)
        ctx.stroke()

    def _draw_detection(self, ctx: cairo.Context, x: float, y: float, w: float, h: float) -> None:
        pts = [(x + px * w, y + py * h) for px, py in self.outline]
        seconds = min(time.monotonic() - self._state_started, 0.7)
        r, g, b = self._success_rgb()
        fill_alpha = 0.15 + 0.28 * exp(-6.0 * seconds)

        def trace_polygon() -> None:
            ctx.new_path()
            ctx.move_to(*pts[0])
            for px, py in pts[1:]:
                ctx.line_to(px, py)
            ctx.close_path()

        ctx.save()
        ctx.set_line_join(cairo.LINE_JOIN_ROUND)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)

        # Translucent fill + dark contrast halo for readability on light backgrounds.
        trace_polygon()
        ctx.set_source_rgba(r, g, b, fill_alpha)
        ctx.fill_preserve()
        ctx.set_source_rgba(0.05, 0.14, 0.10, 0.65)
        ctx.set_line_width(5.5)
        ctx.stroke()

        # Crisp semantic green outline.
        trace_polygon()
        ctx.set_source_rgba(r, g, b, 0.98)
        ctx.set_line_width(2.6)
        ctx.stroke()

        # Gentle confirmation pulse ring.
        if seconds < 0.7:
            cx = sum(px for px, _ in pts) / len(pts)
            cy = sum(py for _, py in pts) / len(pts)
            radius = 12.0 + 44.0 * sin((seconds / 0.7) * (pi / 2.0))
            alpha = 0.65 * (1.0 - seconds / 0.7)
            ctx.set_source_rgba(r, g, b, alpha)
            ctx.set_line_width(2.0)
            ctx.arc(cx, cy, radius, 0, 2.0 * pi)
            ctx.stroke()
        ctx.restore()
