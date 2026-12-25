import base64
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from html import escape as xml_escape
import io
from math import pi
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import threading

import cairo
import gi

gi.require_version("GdkPixbuf", "2.0")
gi.require_version("GLib", "2.0")
from gi.repository import GdkPixbuf, GLib

EC_LEVELS = ("L", "M", "Q", "H")
EXPORT_FORMATS = ("png", "svg")
MAX_QR_BYTES = 2900
PREVIEW_URL = "https://github.com/FPP-Labs"

MODULE_STYLES: tuple[tuple[str, str], ...] = (
    ("square", "Classic"),
    ("rounded", "Rounded"),
    ("dots", "Dots"),
    ("fluid", "Fluid"),
    ("horizontal", "Horizontal Bars"),
    ("vertical", "Vertical Bars"),
    ("diamond", "Diamonds"),
    ("classy", "Classy Leaf"),
)

EYE_STYLES: tuple[tuple[str, str], ...] = (
    ("square", "Square"),
    ("rounded", "Rounded"),
    ("circle", "Circle"),
    ("extra_rounded", "Squircle"),
    ("leaf", "Leaf"),
    ("frame_dot", "Square + Dot"),
)

FRAME_STYLES: tuple[tuple[str, str], ...] = (
    ("none", "None"),
    ("simple", "Thin Border"),
    ("corners", "Viewfinder"),
    ("banner_bottom", "Bottom Label"),
    ("banner_top", "Top Label"),
    ("badge", "Card Badge"),
    ("polaroid", "Polaroid"),
)

LABELED_FRAMES = {"banner_bottom", "banner_top", "badge", "polaroid"}

# (id, label, fg1, fg2, eye, bg)
COLOR_THEMES: tuple[tuple[str, str, str, str, str, str], ...] = (
    ("classic", "Classic Black", "#111111", "#111111", "#111111", "#ffffff"),
    ("gnome_blue", "GNOME Blue", "#3584e4", "#1a5fb4", "#1c71d8", "#ffffff"),
    ("ocean_teal", "Ocean Teal", "#26a269", "#1c71d8", "#1a5fb4", "#ffffff"),
    ("sunset", "Sunset", "#e66100", "#c01c28", "#a51d2d", "#ffffff"),
    ("violet", "Violet", "#9141ac", "#3584e4", "#613583", "#ffffff"),
    ("slate", "Slate", "#241f31", "#5e5c64", "#241f31", "#ffffff"),
    ("inverted", "Dark Card", "#f6f5f4", "#deddda", "#62a0ea", "#1e1e1e"),
    ("custom", "Custom", "#111111", "#111111", "#3584e4", "#ffffff"),
)


@dataclass(frozen=True)
class QrStyle:
    module_style: str = "square"
    eye_style: str = "square"
    frame_style: str = "none"
    frame_text: str = "SCAN ME"
    fg_color: str = "#111111"
    fg_color2: str = "#111111"
    eye_color: str = "#111111"
    bg_color: str = "#ffffff"
    logo_png: bytes | None = None
    logo_shape: str = "rounded"  # "rounded" | "circle"
    logo_wifi: bool = False

    @property
    def has_logo(self) -> bool:
        return bool(self.logo_png) or self.logo_wifi


def _hex_to_rgb(color: str) -> tuple[float, float, float]:
    c = color.strip().lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    if len(c) != 6:
        return (0.0, 0.0, 0.0)
    return (int(c[0:2], 16) / 255.0, int(c[2:4], 16) / 255.0, int(c[4:6], 16) / 255.0)


def _contrast_text_color(bg_hex: str) -> str:
    r, g, b = _hex_to_rgb(bg_hex)
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return "#1e1e1e" if lum > 0.58 else "#ffffff"


def _escape_wifi_field(value: str) -> str:
    escaped = value
    for ch in ("\\", ";", ",", ":", '"'):
        escaped = escaped.replace(ch, f"\\{ch}")
    return escaped


def build_wifi_payload(ssid: str, password: str, security: str, hidden: bool) -> str:
    ssid_clean = ssid.strip()
    if not ssid_clean:
        return ""
    auth = security if security in {"WPA", "WEP", "nopass"} else "WPA"
    parts = [f"T:{auth}", f"S:{_escape_wifi_field(ssid_clean)}"]
    if auth != "nopass" and password:
        parts.append(f"P:{_escape_wifi_field(password)}")
    if hidden:
        parts.append("H:true")
    return "WIFI:" + ";".join(parts) + ";;"


_MATRIX_LOCK = threading.Lock()


@lru_cache(maxsize=48)
def _generate_qr_matrix_cached(text: str, level: str) -> tuple[tuple[bool, ...], ...]:
    with TemporaryDirectory(prefix="qr-pc-gen-") as directory:
        out_path = Path(directory) / "matrix.png"
        process = subprocess.run(
            ["ZXingWriter", "-options", f"ecLevel={level}", "-scale", "1", "-noqz", "QRCode", text, str(out_path)],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
        )
        if process.returncode != 0 or not out_path.exists():
            detail = process.stderr.strip()
            if "too large" in detail.lower() or "data" in detail.lower():
                raise ValueError("Too much data for the selected error correction level.")
            raise ValueError(detail or "Could not generate QR code.")

        pixbuf = GdkPixbuf.Pixbuf.new_from_file(str(out_path))
        width = pixbuf.get_width()
        height = pixbuf.get_height()
        n_channels = pixbuf.get_n_channels()
        rowstride = pixbuf.get_rowstride()
        pixels = pixbuf.get_pixels()
        return tuple(
            tuple(pixels[y * rowstride + x * n_channels] < 128 for x in range(width))
            for y in range(height)
        )


def generate_qr_matrix(text: str, ec_level: str = "M") -> tuple[tuple[bool, ...], ...]:
    if not text:
        raise ValueError("Enter text to generate a QR code.")
    if len(text.encode("utf-8")) > MAX_QR_BYTES:
        raise ValueError("Text is too long for a single QR code.")

    level = ec_level if ec_level in EC_LEVELS else "M"
    with _MATRIX_LOCK:
        return _generate_qr_matrix_cached(text, level)


def _is_finder_module(x: int, y: int, n: int) -> bool:
    return (
        (x < 7 and y < 7)
        or (x >= n - 7 and y < 7)
        or (x < 7 and y >= n - 7)
    )


def _logo_cutout_bounds(n: int, style: QrStyle) -> tuple[float, float, float] | None:
    if not style.has_logo:
        return None
    # Keep cutout strictly inside the safe center budget (~22% width, max n-16 so finders stay untouched).
    cut = min(max(5, int(n * 0.22)), max(5, n - 16))
    if cut % 2 != n % 2:
        cut += 1
    if cut > n - 14:
        cut = max(5, n - 14)
    half = cut / 2.0
    center = n / 2.0
    return (center, center, half)


def _in_logo_cutout(x: int, y: int, cutout: tuple[float, float, float] | None, shape: str) -> bool:
    if cutout is None:
        return False
    cx, cy, half = cutout
    mx = x + 0.5
    my = y + 0.5
    if shape == "circle":
        dx = mx - cx
        dy = my - cy
        return (dx * dx + dy * dy) <= (half + 0.35) ** 2
    return abs(mx - cx) < (half + 0.15) and abs(my - cy) < (half + 0.15)


# --- Cairo vector drawing helpers ---


def _cairo_var_rounded_rect(
    ctx: cairo.Context,
    x: float,
    y: float,
    w: float,
    h: float,
    rtl: float,
    rtr: float,
    rbr: float,
    rbl: float,
) -> None:
    max_r = min(w / 2.0, h / 2.0)
    rtl = min(rtl, max_r)
    rtr = min(rtr, max_r)
    rbr = min(rbr, max_r)
    rbl = min(rbl, max_r)
    ctx.new_sub_path()
    ctx.move_to(x + rtl, y)
    ctx.line_to(x + w - rtr, y)
    if rtr > 0:
        ctx.arc(x + w - rtr, y + rtr, rtr, -pi / 2, 0)
    ctx.line_to(x + w, y + h - rbr)
    if rbr > 0:
        ctx.arc(x + w - rbr, y + h - rbr, rbr, 0, pi / 2)
    ctx.line_to(x + rbl, y + h)
    if rbl > 0:
        ctx.arc(x + rbl, y + h - rbl, rbl, pi / 2, pi)
    ctx.line_to(x, y + rtl)
    if rtl > 0:
        ctx.arc(x + rtl, y + rtl, rtl, pi, 3 * pi / 2)
    ctx.close_path()


def _cairo_rounded_rect(ctx: cairo.Context, x: float, y: float, w: float, h: float, r: float) -> None:
    _cairo_var_rounded_rect(ctx, x, y, w, h, r, r, r, r)


def _compute_layout(size: int, frame_style: str) -> tuple[int, int, float, float, float]:
    """Return (canvas_w, canvas_h, qr_box_x, qr_box_y, qr_box_size)."""
    if frame_style in {"banner_bottom", "banner_top", "badge", "polaroid"}:
        canvas_w = size
        canvas_h = int(round(size * 1.19))
    else:
        canvas_w = size
        canvas_h = size

    if frame_style == "none":
        pad = size * 0.04
        return canvas_w, canvas_h, pad, pad, size - 2 * pad
    if frame_style == "simple":
        pad = size * 0.075
        return canvas_w, canvas_h, pad, pad, size - 2 * pad
    if frame_style == "corners":
        pad = size * 0.085
        return canvas_w, canvas_h, pad, pad, size - 2 * pad
    if frame_style == "banner_bottom":
        pad = size * 0.07
        return canvas_w, canvas_h, pad, pad, size - 2 * pad
    if frame_style == "banner_top":
        pad = size * 0.07
        top_band = canvas_h - size
        return canvas_w, canvas_h, pad, top_band + pad, size - 2 * pad
    if frame_style == "badge":
        pad = size * 0.085
        return canvas_w, canvas_h, pad, pad, size - 2 * pad
    if frame_style == "polaroid":
        pad = size * 0.075
        return canvas_w, canvas_h, pad, pad, size - 2 * pad
    return canvas_w, canvas_h, 0.0, 0.0, float(size)


def _set_fg_pattern(ctx: cairo.Context, style: QrStyle, x: float, y: float, span: float) -> None:
    r1, g1, b1 = _hex_to_rgb(style.fg_color)
    if style.fg_color.lower() == style.fg_color2.lower():
        ctx.set_source_rgb(r1, g1, b1)
        return
    r2, g2, b2 = _hex_to_rgb(style.fg_color2)
    grad = cairo.LinearGradient(x, y, x + span, y + span)
    grad.add_color_stop_rgb(0.0, r1, g1, b1)
    grad.add_color_stop_rgb(1.0, r2, g2, b2)
    ctx.set_source(grad)


def _draw_cairo_frame_bg(
    ctx: cairo.Context,
    w: int,
    h: int,
    qx: float,
    qy: float,
    qsize: float,
    style: QrStyle,
) -> None:
    bg_r, bg_g, bg_b = _hex_to_rgb(style.bg_color)
    fg_r, fg_g, fg_b = _hex_to_rgb(style.fg_color)
    eye_r, eye_g, eye_b = _hex_to_rgb(style.eye_color)
    frame = style.frame_style
    label = (style.frame_text or "SCAN ME").strip()[:28]

    if frame == "badge":
        # Solid accent card wrapping an inner rounded background plate for the QR code.
        _set_fg_pattern(ctx, style, 0, 0, max(w, h))
        _cairo_rounded_rect(ctx, 0, 0, w, h, w * 0.075)
        ctx.fill()

        inner_pad = w * 0.048
        plate_size = w - 2 * inner_pad
        ctx.set_source_rgb(bg_r, bg_g, bg_b)
        _cairo_rounded_rect(ctx, inner_pad, inner_pad, plate_size, plate_size, w * 0.05)
        ctx.fill()

        if label:
            tr, tg, tb = _hex_to_rgb(_contrast_text_color(style.fg_color))
            ctx.set_source_rgb(tr, tg, tb)
            _draw_centered_label(ctx, label, w / 2.0, inner_pad + plate_size + (h - inner_pad - plate_size) / 2.0, w * 0.068, w * 0.84)
        return

    # Standard background fill for all other frames.
    ctx.set_source_rgb(bg_r, bg_g, bg_b)
    ctx.rectangle(0, 0, w, h)
    ctx.fill()

    if frame == "simple":
        inset = w * 0.032
        ctx.set_source_rgb(eye_r, eye_g, eye_b)
        ctx.set_line_width(w * 0.014)
        _cairo_rounded_rect(ctx, inset, inset, w - 2 * inset, h - 2 * inset, w * 0.055)
        ctx.stroke()

    elif frame == "corners":
        inset = w * 0.038
        arm = w * 0.14
        rad = w * 0.045
        ctx.set_source_rgb(eye_r, eye_g, eye_b)
        ctx.set_line_width(w * 0.022)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.set_line_join(cairo.LINE_JOIN_ROUND)
        # Top-left
        ctx.move_to(inset, inset + arm)
        ctx.line_to(inset, inset + rad)
        ctx.arc(inset + rad, inset + rad, rad, pi, 1.5 * pi)
        ctx.line_to(inset + arm, inset)
        # Top-right
        ctx.move_to(w - inset - arm, inset)
        ctx.line_to(w - inset - rad, inset)
        ctx.arc(w - inset - rad, inset + rad, rad, -0.5 * pi, 0)
        ctx.line_to(w - inset, inset + arm)
        # Bottom-right
        ctx.move_to(w - inset, h - inset - arm)
        ctx.line_to(w - inset, h - inset - rad)
        ctx.arc(w - inset - rad, h - inset - rad, rad, 0, 0.5 * pi)
        ctx.line_to(w - inset - arm, h - inset)
        # Bottom-left
        ctx.move_to(inset + arm, h - inset)
        ctx.line_to(inset + rad, h - inset)
        ctx.arc(inset + rad, h - inset - rad, rad, 0.5 * pi, pi)
        ctx.line_to(inset, h - inset - arm)
        ctx.stroke()

    elif frame == "banner_bottom":
        inset = w * 0.034
        band_h = h - w
        ctx.set_source_rgb(eye_r, eye_g, eye_b)
        ctx.set_line_width(w * 0.014)
        _cairo_rounded_rect(ctx, inset, inset, w - 2 * inset, w - 1.5 * inset, w * 0.05)
        ctx.stroke()

        pill_x = inset
        pill_w = w - 2 * inset
        pill_y = w - inset * 0.15
        pill_h = band_h - inset * 0.85
        _set_fg_pattern(ctx, style, pill_x, pill_y, pill_w)
        _cairo_rounded_rect(ctx, pill_x, pill_y, pill_w, pill_h, pill_h * 0.48)
        ctx.fill()
        if label:
            tr, tg, tb = _hex_to_rgb(_contrast_text_color(style.fg_color))
            ctx.set_source_rgb(tr, tg, tb)
            _draw_centered_label(ctx, label, w / 2.0, pill_y + pill_h / 2.0, pill_h * 0.44, pill_w * 0.86)

    elif frame == "banner_top":
        inset = w * 0.034
        band_h = h - w
        pill_x = inset
        pill_w = w - 2 * inset
        pill_y = inset
        pill_h = band_h - inset * 0.85
        _set_fg_pattern(ctx, style, pill_x, pill_y, pill_w)
        _cairo_rounded_rect(ctx, pill_x, pill_y, pill_w, pill_h, pill_h * 0.48)
        ctx.fill()
        if label:
            tr, tg, tb = _hex_to_rgb(_contrast_text_color(style.fg_color))
            ctx.set_source_rgb(tr, tg, tb)
            _draw_centered_label(ctx, label, w / 2.0, pill_y + pill_h / 2.0, pill_h * 0.44, pill_w * 0.86)

        box_y = pill_y + pill_h + inset * 0.45
        box_h = h - box_y - inset
        ctx.set_source_rgb(eye_r, eye_g, eye_b)
        ctx.set_line_width(w * 0.014)
        _cairo_rounded_rect(ctx, inset, box_y, w - 2 * inset, box_h, w * 0.05)
        ctx.stroke()

    elif frame == "polaroid":
        inset = w * 0.025
        ctx.set_source_rgba(fg_r, fg_g, fg_b, 0.22)
        ctx.set_line_width(w * 0.008)
        _cairo_rounded_rect(ctx, inset, inset, w - 2 * inset, h - 2 * inset, w * 0.04)
        ctx.stroke()
        if label:
            ctx.set_source_rgb(fg_r, fg_g, fg_b)
            _draw_centered_label(ctx, label, w / 2.0, w + (h - w) * 0.46, w * 0.062, w * 0.84)


def _draw_centered_label(
    ctx: cairo.Context,
    text: str,
    cx: float,
    cy: float,
    font_size: float,
    max_width: float,
) -> None:
    ctx.select_font_face("Adwaita Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    size = font_size
    ctx.set_font_size(size)
    ext = ctx.text_extents(text)
    if ext.width > max_width and ext.width > 0:
        size *= max_width / ext.width
        ctx.set_font_size(size)
        ext = ctx.text_extents(text)
    tx = cx - (ext.width / 2.0 + ext.x_bearing)
    ty = cy - (ext.height / 2.0 + ext.y_bearing)
    ctx.move_to(tx, ty)
    ctx.show_text(text)


def _draw_cairo_eye(
    ctx: cairo.Context,
    ox: float,
    oy: float,
    m: float,
    eye_style: str,
    corner: str,  # "tl" | "tr" | "bl"
) -> None:
    outer_w = 7.0 * m
    inner_x = ox + 2.0 * m
    inner_y = oy + 2.0 * m
    inner_w = 3.0 * m

    ctx.save()
    ctx.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)

    if eye_style == "square":
        ctx.rectangle(ox, oy, outer_w, outer_w)
        ctx.rectangle(ox + m, oy + m, 5.0 * m, 5.0 * m)
        ctx.fill()
        ctx.rectangle(inner_x, inner_y, inner_w, inner_w)
        ctx.fill()

    elif eye_style == "rounded":
        _cairo_rounded_rect(ctx, ox, oy, outer_w, outer_w, 1.65 * m)
        _cairo_rounded_rect(ctx, ox + m, oy + m, 5.0 * m, 5.0 * m, 0.95 * m)
        ctx.fill()
        _cairo_rounded_rect(ctx, inner_x, inner_y, inner_w, inner_w, 0.78 * m)
        ctx.fill()

    elif eye_style == "circle":
        cx, cy = ox + 3.5 * m, oy + 3.5 * m
        ctx.new_sub_path()
        ctx.arc(cx, cy, 3.5 * m, 0, 2 * pi)
        ctx.new_sub_path()
        ctx.arc(cx, cy, 2.5 * m, 0, 2 * pi)
        ctx.fill()
        ctx.new_sub_path()
        ctx.arc(cx, cy, 1.5 * m, 0, 2 * pi)
        ctx.fill()

    elif eye_style == "extra_rounded":
        _cairo_rounded_rect(ctx, ox, oy, outer_w, outer_w, 2.45 * m)
        _cairo_rounded_rect(ctx, ox + m, oy + m, 5.0 * m, 5.0 * m, 1.65 * m)
        ctx.fill()
        ctx.new_sub_path()
        ctx.arc(ox + 3.5 * m, oy + 3.5 * m, 1.5 * m, 0, 2 * pi)
        ctx.fill()

    elif eye_style == "leaf":
        ro, ri, rc = 2.25 * m, 1.45 * m, 1.1 * m
        s_o, s_i, s_c = 0.25 * m, 0.15 * m, 0.15 * m
        # Sharp corner points inward toward the QR center.
        if corner == "tl":
            o_radii = (ro, ro, s_o, ro)
            i_radii = (ri, ri, s_i, ri)
            c_radii = (rc, rc, s_c, rc)
        elif corner == "tr":
            o_radii = (ro, ro, ro, s_o)
            i_radii = (ri, ri, ri, s_i)
            c_radii = (rc, rc, rc, s_c)
        else:  # "bl"
            o_radii = (ro, s_o, ro, ro)
            i_radii = (ri, s_i, ri, ri)
            c_radii = (rc, s_c, rc, rc)
        _cairo_var_rounded_rect(ctx, ox, oy, outer_w, outer_w, *o_radii)
        _cairo_var_rounded_rect(ctx, ox + m, oy + m, 5.0 * m, 5.0 * m, *i_radii)
        ctx.fill()
        _cairo_var_rounded_rect(ctx, inner_x, inner_y, inner_w, inner_w, *c_radii)
        ctx.fill()

    elif eye_style == "frame_dot":
        _cairo_rounded_rect(ctx, ox, oy, outer_w, outer_w, 1.15 * m)
        _cairo_rounded_rect(ctx, ox + m, oy + m, 5.0 * m, 5.0 * m, 0.55 * m)
        ctx.fill()
        ctx.new_sub_path()
        ctx.arc(ox + 3.5 * m, oy + 3.5 * m, 1.5 * m, 0, 2 * pi)
        ctx.fill()

    ctx.restore()


def _draw_cairo_modules(
    ctx: cairo.Context,
    grid: list[list[bool]],
    gx: float,
    gy: float,
    m: float,
    style: QrStyle,
    cutout: tuple[float, float, float] | None,
) -> None:
    n = len(grid)
    ms = style.module_style

    def active(x: int, y: int) -> bool:
        if not (0 <= x < n and 0 <= y < n):
            return False
        if not grid[y][x]:
            return False
        if _is_finder_module(x, y, n):
            return False
        if _in_logo_cutout(x, y, cutout, style.logo_shape):
            return False
        return True

    _set_fg_pattern(ctx, style, gx, gy, n * m)

    if ms == "horizontal":
        pad_y = 0.11 * m
        bar_h = m - 2 * pad_y
        rad = bar_h / 2.0
        for y in range(n):
            x = 0
            while x < n:
                if not active(x, y):
                    x += 1
                    continue
                x0 = x
                while x + 1 < n and active(x + 1, y):
                    x += 1
                run_w = (x - x0 + 1) * m - 0.08 * m
                _cairo_rounded_rect(ctx, gx + x0 * m + 0.04 * m, gy + y * m + pad_y, run_w, bar_h, rad)
                x += 1
        ctx.fill()
        return

    if ms == "vertical":
        pad_x = 0.11 * m
        bar_w = m - 2 * pad_x
        rad = bar_w / 2.0
        for x in range(n):
            y = 0
            while y < n:
                if not active(x, y):
                    y += 1
                    continue
                y0 = y
                while y + 1 < n and active(x, y + 1):
                    y += 1
                run_h = (y - y0 + 1) * m - 0.08 * m
                _cairo_rounded_rect(ctx, gx + x * m + pad_x, gy + y0 * m + 0.04 * m, bar_w, run_h, rad)
                y += 1
        ctx.fill()
        return

    eps = 0.02 * m
    for y in range(n):
        for x in range(n):
            if not active(x, y):
                continue
            px = gx + x * m
            py = gy + y * m

            if ms == "square":
                ctx.rectangle(px - eps, py - eps, m + 2 * eps, m + 2 * eps)

            elif ms == "rounded":
                ins = 0.06 * m
                _cairo_rounded_rect(ctx, px + ins, py + ins, m - 2 * ins, m - 2 * ins, 0.28 * m)

            elif ms == "dots":
                ctx.new_sub_path()
                ctx.arc(px + 0.5 * m, py + 0.5 * m, 0.43 * m, 0, 2 * pi)

            elif ms == "diamond":
                cx, cy = px + 0.5 * m, py + 0.5 * m
                r = 0.48 * m
                ctx.new_sub_path()
                ctx.move_to(cx, cy - r)
                ctx.line_to(cx + r, cy)
                ctx.line_to(cx, cy + r)
                ctx.line_to(cx - r, cy)
                ctx.close_path()

            elif ms == "classy":
                ins = 0.05 * m
                _cairo_var_rounded_rect(
                    ctx,
                    px + ins,
                    py + ins,
                    m - 2 * ins,
                    m - 2 * ins,
                    0.06 * m,
                    0.44 * m,
                    0.06 * m,
                    0.44 * m,
                )

            elif ms == "fluid":
                t = active(x, y - 1)
                r_n = active(x + 1, y)
                b = active(x, y + 1)
                l = active(x - 1, y)
                rad = 0.44 * m
                rtl = 0.0 if (t or l) else rad
                rtr = 0.0 if (t or r_n) else rad
                rbr = 0.0 if (b or r_n) else rad
                rbl = 0.0 if (b or l) else rad
                _cairo_var_rounded_rect(
                    ctx,
                    px - (eps if l else 0.0),
                    py - (eps if t else 0.0),
                    m + (eps if l else 0.0) + (eps if r_n else 0.0),
                    m + (eps if t else 0.0) + (eps if b else 0.0),
                    rtl,
                    rtr,
                    rbr,
                    rbl,
                )
    ctx.fill()


def _draw_cairo_logo(
    ctx: cairo.Context,
    gx: float,
    gy: float,
    m: float,
    style: QrStyle,
    cutout: tuple[float, float, float] | None,
) -> None:
    if cutout is None:
        return
    cx_mod, cy_mod, half_mod = cutout
    cx = gx + cx_mod * m
    cy = gy + cy_mod * m
    box_w = half_mod * 2.0 * m
    bx = cx - box_w / 2.0
    by = cy - box_w / 2.0

    bg_r, bg_g, bg_b = _hex_to_rgb(style.bg_color)
    ctx.save()
    ctx.set_source_rgb(bg_r, bg_g, bg_b)
    if style.logo_shape == "circle":
        ctx.arc(cx, cy, box_w * 0.54, 0, 2 * pi)
        ctx.fill()
    else:
        _cairo_rounded_rect(ctx, bx - 0.15 * m, by - 0.15 * m, box_w + 0.30 * m, box_w + 0.30 * m, box_w * 0.22)
        ctx.fill()
    ctx.restore()

    inner_pad = box_w * 0.10
    ix = bx + inner_pad
    iy = by + inner_pad
    iw = box_w - 2 * inner_pad

    if style.logo_wifi:
        ctx.save()
        er, eg, eb = _hex_to_rgb(style.eye_color)
        ctx.set_source_rgb(er, eg, eb)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.set_line_width(iw * 0.115)
        wcy = cy + iw * 0.28
        for radius in (iw * 0.28, iw * 0.50, iw * 0.72):
            ctx.new_sub_path()
            ctx.arc(cx, wcy, radius, -0.76 * pi, -0.24 * pi)
            ctx.stroke()
        ctx.new_sub_path()
        ctx.arc(cx, wcy, iw * 0.10, 0, 2 * pi)
        ctx.fill()
        ctx.restore()
        return

    if not style.logo_png:
        return

    try:
        logo_surf = cairo.ImageSurface.create_from_png(io.BytesIO(style.logo_png))
    except Exception:
        return

    lw = logo_surf.get_width()
    lh = logo_surf.get_height()
    if lw <= 0 or lh <= 0:
        return

    ctx.save()
    if style.logo_shape == "circle":
        ctx.arc(cx, cy, iw / 2.0, 0, 2 * pi)
        ctx.clip()
    else:
        _cairo_rounded_rect(ctx, ix, iy, iw, iw, iw * 0.20)
        ctx.clip()

    scale = min(iw / lw, iw / lh)
    dw = lw * scale
    dh = lh * scale
    dx = cx - dw / 2.0
    dy = cy - dh / 2.0
    ctx.translate(dx, dy)
    ctx.scale(scale, scale)
    ctx.set_source_surface(logo_surf, 0, 0)
    ctx.get_source().set_filter(cairo.FILTER_BEST)
    ctx.paint()
    ctx.restore()


def render_qr_png(text: str, ec_level: str = "M", size: int = 640, style: QrStyle | None = None) -> bytes:
    st = style or QrStyle()
    effective_ec = "H" if st.has_logo else ec_level
    grid = generate_qr_matrix(text, ec_level=effective_ec)
    n = len(grid)
    cutout = _logo_cutout_bounds(n, st)

    w, h, qx, qy, qsize = _compute_layout(size, st.frame_style)
    qz = 2.5 if st.frame_style != "none" else 3.0
    m = qsize / (n + 2.0 * qz)
    gx = qx + qz * m
    gy = qy + qz * m

    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    ctx = cairo.Context(surface)
    ctx.set_antialias(cairo.ANTIALIAS_BEST)

    _draw_cairo_frame_bg(ctx, w, h, qx, qy, qsize, st)
    _draw_cairo_modules(ctx, grid, gx, gy, m, st, cutout)

    er, eg, eb = _hex_to_rgb(st.eye_color)
    ctx.set_source_rgb(er, eg, eb)
    _draw_cairo_eye(ctx, gx, gy, m, st.eye_style, "tl")
    _draw_cairo_eye(ctx, gx + (n - 7) * m, gy, m, st.eye_style, "tr")
    _draw_cairo_eye(ctx, gx, gy + (n - 7) * m, m, st.eye_style, "bl")

    _draw_cairo_logo(ctx, gx, gy, m, st, cutout)

    out = io.BytesIO()
    surface.write_to_png(out)
    return out.getvalue()


# --- Pure vector SVG renderer ---


def _svg_var_rounded_rect_path(
    x: float, y: float, w: float, h: float, rtl: float, rtr: float, rbr: float, rbl: float
) -> str:
    max_r = min(w / 2.0, h / 2.0)
    rtl, rtr, rbr, rbl = min(rtl, max_r), min(rtr, max_r), min(rbr, max_r), min(rbl, max_r)
    parts = [f"M {x + rtl:.2f} {y:.2f}", f"H {x + w - rtr:.2f}"]
    if rtr > 0:
        parts.append(f"A {rtr:.2f} {rtr:.2f} 0 0 1 {x + w:.2f} {y + rtr:.2f}")
    parts.append(f"V {y + h - rbr:.2f}")
    if rbr > 0:
        parts.append(f"A {rbr:.2f} {rbr:.2f} 0 0 1 {x + w - rbr:.2f} {y + h:.2f}")
    parts.append(f"H {x + rbl:.2f}")
    if rbl > 0:
        parts.append(f"A {rbl:.2f} {rbl:.2f} 0 0 1 {x:.2f} {y + h - rbl:.2f}")
    parts.append(f"V {y + rtl:.2f}")
    if rtl > 0:
        parts.append(f"A {rtl:.2f} {rtl:.2f} 0 0 1 {x + rtl:.2f} {y:.2f}")
    parts.append("Z")
    return " ".join(parts)


def _svg_eye_elements(ox: float, oy: float, m: float, eye_style: str, corner: str, color: str) -> list[str]:
    outer_w = 7.0 * m
    ix, iy, iw = ox + 2.0 * m, oy + 2.0 * m, 3.0 * m
    elems: list[str] = []

    if eye_style == "square":
        d = (
            f"M {ox:.2f} {oy:.2f} h {outer_w:.2f} v {outer_w:.2f} h {-outer_w:.2f} Z "
            f"M {ox + m:.2f} {oy + m:.2f} h {5*m:.2f} v {5*m:.2f} h {-5*m:.2f} Z"
        )
        elems.append(f'<path fill-rule="evenodd" fill="{color}" d="{d}"/>')
        elems.append(f'<rect x="{ix:.2f}" y="{iy:.2f}" width="{iw:.2f}" height="{iw:.2f}" fill="{color}"/>')

    elif eye_style == "rounded":
        d = (
            _svg_var_rounded_rect_path(ox, oy, outer_w, outer_w, 1.65*m, 1.65*m, 1.65*m, 1.65*m)
            + " "
            + _svg_var_rounded_rect_path(ox + m, oy + m, 5*m, 5*m, 0.95*m, 0.95*m, 0.95*m, 0.95*m)
        )
        elems.append(f'<path fill-rule="evenodd" fill="{color}" d="{d}"/>')
        elems.append(f'<rect x="{ix:.2f}" y="{iy:.2f}" width="{iw:.2f}" height="{iw:.2f}" rx="{0.78*m:.2f}" fill="{color}"/>')

    elif eye_style == "circle":
        cx, cy = ox + 3.5 * m, oy + 3.5 * m
        elems.append(f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="{3.0*m:.2f}" fill="none" stroke="{color}" stroke-width="{m:.2f}"/>')
        elems.append(f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="{1.5*m:.2f}" fill="{color}"/>')

    elif eye_style == "extra_rounded":
        d = (
            _svg_var_rounded_rect_path(ox, oy, outer_w, outer_w, 2.45*m, 2.45*m, 2.45*m, 2.45*m)
            + " "
            + _svg_var_rounded_rect_path(ox + m, oy + m, 5*m, 5*m, 1.65*m, 1.65*m, 1.65*m, 1.65*m)
        )
        elems.append(f'<path fill-rule="evenodd" fill="{color}" d="{d}"/>')
        elems.append(f'<circle cx="{ox + 3.5*m:.2f}" cy="{oy + 3.5*m:.2f}" r="{1.5*m:.2f}" fill="{color}"/>')

    elif eye_style == "leaf":
        ro, ri, rc = 2.25 * m, 1.45 * m, 1.1 * m
        s_o, s_i, s_c = 0.25 * m, 0.15 * m, 0.15 * m
        if corner == "tl":
            o_r, i_r, c_r = (ro, ro, s_o, ro), (ri, ri, s_i, ri), (rc, rc, s_c, rc)
        elif corner == "tr":
            o_r, i_r, c_r = (ro, ro, ro, s_o), (ri, ri, ri, s_i), (rc, rc, rc, s_c)
        else:
            o_r, i_r, c_r = (ro, s_o, ro, ro), (ri, s_i, ri, ri), (rc, s_c, rc, rc)
        d = _svg_var_rounded_rect_path(ox, oy, outer_w, outer_w, *o_r) + " " + _svg_var_rounded_rect_path(ox + m, oy + m, 5*m, 5*m, *i_r)
        elems.append(f'<path fill-rule="evenodd" fill="{color}" d="{d}"/>')
        elems.append(f'<path fill="{color}" d="{_svg_var_rounded_rect_path(ix, iy, iw, iw, *c_r)}"/>')

    elif eye_style == "frame_dot":
        d = (
            _svg_var_rounded_rect_path(ox, oy, outer_w, outer_w, 1.15*m, 1.15*m, 1.15*m, 1.15*m)
            + " "
            + _svg_var_rounded_rect_path(ox + m, oy + m, 5*m, 5*m, 0.55*m, 0.55*m, 0.55*m, 0.55*m)
        )
        elems.append(f'<path fill-rule="evenodd" fill="{color}" d="{d}"/>')
        elems.append(f'<circle cx="{ox + 3.5*m:.2f}" cy="{oy + 3.5*m:.2f}" r="{1.5*m:.2f}" fill="{color}"/>')

    return elems


def render_qr_svg(text: str, ec_level: str = "M", style: QrStyle | None = None) -> bytes:
    st = style or QrStyle()
    effective_ec = "H" if st.has_logo else ec_level
    grid = generate_qr_matrix(text, ec_level=effective_ec)
    n = len(grid)
    cutout = _logo_cutout_bounds(n, st)

    size = 1000
    w, h, qx, qy, qsize = _compute_layout(size, st.frame_style)
    qz = 2.5 if st.frame_style != "none" else 3.0
    m = qsize / (n + 2.0 * qz)
    gx = qx + qz * m
    gy = qy + qz * m

    has_grad = st.fg_color.lower() != st.fg_color2.lower()
    fg_fill = "url(#qr-fg)" if has_grad else st.fg_color
    label = xml_escape((st.frame_text or "SCAN ME").strip()[:28])

    defs: list[str] = []
    if has_grad:
        defs.append(
            f'<linearGradient id="qr-fg" x1="0%" y1="0%" x2="100%" y2="100%">'
            f'<stop offset="0%" stop-color="{st.fg_color}"/>'
            f'<stop offset="100%" stop-color="{st.fg_color2}"/>'
            f"</linearGradient>"
        )

    body: list[str] = []
    frame = st.frame_style

    if frame == "badge":
        body.append(f'<rect x="0" y="0" width="{w}" height="{h}" rx="{w*0.075:.1f}" fill="{fg_fill}"/>')
        ip = w * 0.048
        ps = w - 2 * ip
        body.append(f'<rect x="{ip:.1f}" y="{ip:.1f}" width="{ps:.1f}" height="{ps:.1f}" rx="{w*0.05:.1f}" fill="{st.bg_color}"/>')
        if label:
            tc = _contrast_text_color(st.fg_color)
            ty = ip + ps + (h - ip - ps) / 2.0
            body.append(
                f'<text x="{w/2:.1f}" y="{ty:.1f}" text-anchor="middle" dominant-baseline="central" '
                f'font-family="Adwaita Sans, Cantarell, sans-serif" font-weight="700" font-size="{w*0.068:.1f}" fill="{tc}">{label}</text>'
            )
    else:
        body.append(f'<rect x="0" y="0" width="{w}" height="{h}" fill="{st.bg_color}"/>')
        if frame == "simple":
            ins = w * 0.032
            body.append(
                f'<rect x="{ins:.1f}" y="{ins:.1f}" width="{w-2*ins:.1f}" height="{h-2*ins:.1f}" '
                f'rx="{w*0.055:.1f}" fill="none" stroke="{st.eye_color}" stroke-width="{w*0.014:.1f}"/>'
            )
        elif frame == "corners":
            ins, arm, rad = w * 0.038, w * 0.14, w * 0.045
            d = (
                f"M {ins:.1f} {ins+arm:.1f} V {ins+rad:.1f} A {rad:.1f} {rad:.1f} 0 0 1 {ins+rad:.1f} {ins:.1f} H {ins+arm:.1f} "
                f"M {w-ins-arm:.1f} {ins:.1f} H {w-ins-rad:.1f} A {rad:.1f} {rad:.1f} 0 0 1 {w-ins:.1f} {ins+rad:.1f} V {ins+arm:.1f} "
                f"M {w-ins:.1f} {h-ins-arm:.1f} V {h-ins-rad:.1f} A {rad:.1f} {rad:.1f} 0 0 1 {w-ins-rad:.1f} {h-ins:.1f} H {w-ins-arm:.1f} "
                f"M {ins+arm:.1f} {h-ins:.1f} H {ins+rad:.1f} A {rad:.1f} {rad:.1f} 0 0 1 {ins:.1f} {h-ins-rad:.1f} V {h-ins-arm:.1f}"
            )
            body.append(
                f'<path d="{d}" fill="none" stroke="{st.eye_color}" stroke-width="{w*0.022:.1f}" stroke-linecap="round" stroke-linejoin="round"/>'
            )
        elif frame == "banner_bottom":
            ins = w * 0.034
            band_h = h - w
            body.append(
                f'<rect x="{ins:.1f}" y="{ins:.1f}" width="{w-2*ins:.1f}" height="{w-1.5*ins:.1f}" '
                f'rx="{w*0.05:.1f}" fill="none" stroke="{st.eye_color}" stroke-width="{w*0.014:.1f}"/>'
            )
            py, ph = w - ins * 0.15, band_h - ins * 0.85
            body.append(f'<rect x="{ins:.1f}" y="{py:.1f}" width="{w-2*ins:.1f}" height="{ph:.1f}" rx="{ph*0.48:.1f}" fill="{fg_fill}"/>')
            if label:
                tc = _contrast_text_color(st.fg_color)
                body.append(
                    f'<text x="{w/2:.1f}" y="{py+ph/2:.1f}" text-anchor="middle" dominant-baseline="central" '
                    f'font-family="Adwaita Sans, Cantarell, sans-serif" font-weight="700" font-size="{ph*0.44:.1f}" fill="{tc}">{label}</text>'
                )
        elif frame == "banner_top":
            ins = w * 0.034
            band_h = h - w
            py, ph = ins, band_h - ins * 0.85
            body.append(f'<rect x="{ins:.1f}" y="{py:.1f}" width="{w-2*ins:.1f}" height="{ph:.1f}" rx="{ph*0.48:.1f}" fill="{fg_fill}"/>')
            if label:
                tc = _contrast_text_color(st.fg_color)
                body.append(
                    f'<text x="{w/2:.1f}" y="{py+ph/2:.1f}" text-anchor="middle" dominant-baseline="central" '
                    f'font-family="Adwaita Sans, Cantarell, sans-serif" font-weight="700" font-size="{ph*0.44:.1f}" fill="{tc}">{label}</text>'
                )
            by_box = py + ph + ins * 0.45
            body.append(
                f'<rect x="{ins:.1f}" y="{by_box:.1f}" width="{w-2*ins:.1f}" height="{h-by_box-ins:.1f}" '
                f'rx="{w*0.05:.1f}" fill="none" stroke="{st.eye_color}" stroke-width="{w*0.014:.1f}"/>'
            )
        elif frame == "polaroid":
            ins = w * 0.025
            body.append(
                f'<rect x="{ins:.1f}" y="{ins:.1f}" width="{w-2*ins:.1f}" height="{h-2*ins:.1f}" '
                f'rx="{w*0.04:.1f}" fill="none" stroke="{st.fg_color}" stroke-opacity="0.22" stroke-width="{w*0.008:.1f}"/>'
            )
            if label:
                body.append(
                    f'<text x="{w/2:.1f}" y="{w+(h-w)*0.46:.1f}" text-anchor="middle" dominant-baseline="central" '
                    f'font-family="Adwaita Sans, Cantarell, sans-serif" font-weight="700" font-size="{w*0.062:.1f}" fill="{st.fg_color}">{label}</text>'
                )

    def active(x: int, y: int) -> bool:
        if not (0 <= x < n and 0 <= y < n):
            return False
        if not grid[y][x] or _is_finder_module(x, y, n):
            return False
        return not _in_logo_cutout(x, y, cutout, st.logo_shape)

    ms = st.module_style
    paths: list[str] = []
    if ms == "horizontal":
        pad_y = 0.11 * m
        bh = m - 2 * pad_y
        rad = bh / 2.0
        for y in range(n):
            x = 0
            while x < n:
                if not active(x, y):
                    x += 1
                    continue
                x0 = x
                while x + 1 < n and active(x + 1, y):
                    x += 1
                rw = (x - x0 + 1) * m - 0.08 * m
                paths.append(_svg_var_rounded_rect_path(gx + x0 * m + 0.04 * m, gy + y * m + pad_y, rw, bh, rad, rad, rad, rad))
                x += 1
    elif ms == "vertical":
        pad_x = 0.11 * m
        bw = m - 2 * pad_x
        rad = bw / 2.0
        for x in range(n):
            y = 0
            while y < n:
                if not active(x, y):
                    y += 1
                    continue
                y0 = y
                while y + 1 < n and active(x, y + 1):
                    y += 1
                rh = (y - y0 + 1) * m - 0.08 * m
                paths.append(_svg_var_rounded_rect_path(gx + x * m + pad_x, gy + y0 * m + 0.04 * m, bw, rh, rad, rad, rad, rad))
                y += 1
    else:
        for y in range(n):
            for x in range(n):
                if not active(x, y):
                    continue
                px, py = gx + x * m, gy + y * m
                if ms == "square":
                    paths.append(f"M {px:.2f} {py:.2f} h {m+0.15:.2f} v {m+0.15:.2f} h {-(m+0.15):.2f} Z")
                elif ms == "rounded":
                    ins = 0.06 * m
                    r = 0.28 * m
                    paths.append(_svg_var_rounded_rect_path(px + ins, py + ins, m - 2 * ins, m - 2 * ins, r, r, r, r))
                elif ms == "dots":
                    cx, cy, r = px + 0.5 * m, py + 0.5 * m, 0.43 * m
                    paths.append(f"M {cx-r:.2f} {cy:.2f} a {r:.2f} {r:.2f} 0 1 0 {2*r:.2f} 0 a {r:.2f} {r:.2f} 0 1 0 {-2*r:.2f} 0")
                elif ms == "diamond":
                    cx, cy, r = px + 0.5 * m, py + 0.5 * m, 0.48 * m
                    paths.append(f"M {cx:.2f} {cy-r:.2f} L {cx+r:.2f} {cy:.2f} L {cx:.2f} {cy+r:.2f} L {cx-r:.2f} {cy:.2f} Z")
                elif ms == "classy":
                    ins = 0.05 * m
                    paths.append(_svg_var_rounded_rect_path(px + ins, py + ins, m - 2 * ins, m - 2 * ins, 0.06*m, 0.44*m, 0.06*m, 0.44*m))
                elif ms == "fluid":
                    t, rn, b, l = active(x, y - 1), active(x + 1, y), active(x, y + 1), active(x - 1, y)
                    rad = 0.44 * m
                    paths.append(
                        _svg_var_rounded_rect_path(
                            px, py, m + (0.15 if rn else 0.0), m + (0.15 if b else 0.0),
                            0.0 if (t or l) else rad,
                            0.0 if (t or rn) else rad,
                            0.0 if (b or rn) else rad,
                            0.0 if (b or l) else rad,
                        )
                    )

    if paths:
        body.append(f'<path fill="{fg_fill}" d="{" ".join(paths)}"/>')

    body.extend(_svg_eye_elements(gx, gy, m, st.eye_style, "tl", st.eye_color))
    body.extend(_svg_eye_elements(gx + (n - 7) * m, gy, m, st.eye_style, "tr", st.eye_color))
    body.extend(_svg_eye_elements(gx, gy + (n - 7) * m, m, st.eye_style, "bl", st.eye_color))

    if cutout is not None:
        cx_mod, cy_mod, half_mod = cutout
        cx, cy = gx + cx_mod * m, gy + cy_mod * m
        box_w = half_mod * 2.0 * m
        bx, by = cx - box_w / 2.0, cy - box_w / 2.0
        if st.logo_shape == "circle":
            body.append(f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="{box_w*0.54:.2f}" fill="{st.bg_color}"/>')
        else:
            body.append(
                f'<rect x="{bx-0.15*m:.2f}" y="{by-0.15*m:.2f}" width="{box_w+0.30*m:.2f}" height="{box_w+0.30*m:.2f}" '
                f'rx="{box_w*0.22:.2f}" fill="{st.bg_color}"/>'
            )

        ip = box_w * 0.10
        ix, iy, iw = bx + ip, by + ip, box_w - 2 * ip
        if st.logo_wifi:
            wcy = cy + iw * 0.28
            sw = iw * 0.115
            for rad in (iw * 0.28, iw * 0.50, iw * 0.72):
                dx = rad * 0.7289686  # cos(0.24*pi)
                dy = rad * 0.6845471  # sin(0.24*pi)
                body.append(
                    f'<path d="M {cx-dx:.2f} {wcy-dy:.2f} A {rad:.2f} {rad:.2f} 0 0 1 {cx+dx:.2f} {wcy-dy:.2f}" '
                    f'fill="none" stroke="{st.eye_color}" stroke-width="{sw:.2f}" stroke-linecap="round"/>'
                )
            body.append(f'<circle cx="{cx:.2f}" cy="{wcy:.2f}" r="{iw*0.10:.2f}" fill="{st.eye_color}"/>')
        elif st.logo_png:
            if st.logo_shape == "circle":
                defs.append(f'<clipPath id="logo-clip"><circle cx="{cx:.2f}" cy="{cy:.2f}" r="{iw/2:.2f}"/></clipPath>')
            else:
                defs.append(f'<clipPath id="logo-clip"><rect x="{ix:.2f}" y="{iy:.2f}" width="{iw:.2f}" height="{iw:.2f}" rx="{iw*0.20:.2f}"/></clipPath>')
            b64 = base64.b64encode(st.logo_png).decode("ascii")
            body.append(
                f'<image x="{ix:.2f}" y="{iy:.2f}" width="{iw:.2f}" height="{iw:.2f}" '
                f'preserveAspectRatio="xMidYMid meet" clip-path="url(#logo-clip)" href="data:image/png;base64,{b64}"/>'
            )

    defs_block = f"<defs>{''.join(defs)}</defs>" if defs else ""
    svg = (
        f'<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
        f"{defs_block}{''.join(body)}</svg>\n"
    )
    return svg.encode("utf-8")


def generate_qr_png(text: str, ec_level: str = "M", size: int = 640, style: QrStyle | None = None) -> bytes:
    return render_qr_png(text, ec_level=ec_level, size=size, style=style)


def generate_qr_svg(text: str, ec_level: str = "M", style: QrStyle | None = None) -> bytes:
    return render_qr_svg(text, ec_level=ec_level, style=style)


def normalize_export_path(
    dest: str | Path, default_format: str = "png"
) -> tuple[Path, str]:
    dest_path = Path(dest)
    fmt = default_format.lower() if default_format.lower() in EXPORT_FORMATS else "png"
    ext = dest_path.suffix.lower()
    if ext == ".svg":
        return dest_path, "svg"
    if ext == ".png":
        return dest_path, "png"
    return dest_path.with_name(f"{dest_path.name}.{fmt}"), fmt


def export_qr_file(
    text: str,
    dest: str | Path,
    ec_level: str = "M",
    size: int = 1024,
    style: QrStyle | None = None,
    fmt: str | None = None,
) -> Path:
    if fmt is not None:
        dest_path, resolved_fmt = normalize_export_path(dest, fmt)
    else:
        dest_path = Path(dest)
        resolved_fmt = "svg" if dest_path.suffix.lower() == ".svg" else "png"
    if resolved_fmt == "svg":
        data = render_qr_svg(text, ec_level=ec_level, style=style)
    else:
        data = render_qr_png(text, ec_level=ec_level, size=size, style=style)
    dest_path.write_bytes(data)
    return dest_path


def export_qr_async(
    text: str,
    dest: str | Path,
    ec_level: str,
    on_done: Callable[[Path | None, str], None],
    size: int = 1024,
    style: QrStyle | None = None,
    fmt: str = "png",
) -> None:
    def worker() -> None:
        try:
            saved = export_qr_file(
                text,
                dest,
                ec_level=ec_level,
                size=size,
                style=style,
                fmt=fmt,
            )
            GLib.idle_add(on_done, saved, "")
        except FileNotFoundError:
            GLib.idle_add(on_done, None, "The zxing-cpp package is required for generation.")
        except subprocess.TimeoutExpired:
            GLib.idle_add(on_done, None, "QR code export timed out.")
        except (OSError, ValueError, RuntimeError) as error:
            GLib.idle_add(on_done, None, str(error))

    threading.Thread(target=worker, daemon=True).start()


def generate_qr_async(
    text: str,
    ec_level: str,
    on_done: Callable[[bytes | None, str], None],
    size: int = 640,
    style: QrStyle | None = None,
) -> None:
    def worker() -> None:
        try:
            data = render_qr_png(text, ec_level=ec_level, size=size, style=style)
            GLib.idle_add(on_done, data, "")
        except FileNotFoundError:
            GLib.idle_add(on_done, None, "The zxing-cpp package is required for generation.")
        except subprocess.TimeoutExpired:
            GLib.idle_add(on_done, None, "QR code generation timed out.")
        except (OSError, ValueError, RuntimeError) as error:
            GLib.idle_add(on_done, None, str(error))

    threading.Thread(target=worker, daemon=True).start()
