from collections.abc import Callable
from dataclasses import dataclass
import io
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import threading
from urllib.parse import urlsplit

import cairo
import gi

gi.require_version("Gdk", "4.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, GLib


@dataclass(frozen=True)
class Result:
    text: str
    outline: tuple[tuple[float, float], ...]

    @property
    def url(self) -> str:
        candidate = self.text.strip()
        if not candidate or any(ch.isspace() for ch in candidate):
            return ""
        parsed = urlsplit(candidate)
        if parsed.scheme.lower() in {"http", "https"} and parsed.hostname:
            return candidate
        return ""

    @property
    def host(self) -> str:
        url = self.url
        if not url:
            return ""
        return urlsplit(url).hostname or ""

    @property
    def wifi_ssid(self) -> str:
        text = self.text.strip()
        if not text.upper().startswith("WIFI:"):
            return ""
        match = re.search(r"(?:^|[;:])S:((?:\\.|[^;])*)", text[5:])
        if not match:
            return ""
        return re.sub(r"\\(.)", r"\1", match.group(1))


def _load_pixbuf(source: str | Path | Gdk.Texture | bytes) -> GdkPixbuf.Pixbuf:
    try:
        if isinstance(source, Gdk.Texture):
            raw = source.save_to_png_bytes().get_data()
            loader = GdkPixbuf.PixbufLoader.new_with_type("png")
            loader.write(raw)
            loader.close()
            pixbuf = loader.get_pixbuf()
        elif isinstance(source, (bytes, bytearray)):
            loader = GdkPixbuf.PixbufLoader()
            loader.write(bytes(source))
            loader.close()
            pixbuf = loader.get_pixbuf()
        else:
            pixbuf = GdkPixbuf.Pixbuf.new_from_file(str(source))
    except GLib.Error as error:
        raise ValueError(
            "Could not open image. Try another PNG, JPEG, or WebP file."
        ) from error

    if pixbuf is None:
        raise ValueError("Could not open image. Try another PNG, JPEG, or WebP file.")

    oriented = pixbuf.apply_embedded_orientation()
    return oriented if oriented is not None else pixbuf


def _make_preview_surface(pixbuf: GdkPixbuf.Pixbuf) -> cairo.ImageSurface:
    width = pixbuf.get_width()
    height = pixbuf.get_height()
    scale = min(1.0, 1400 / max(1, width), 900 / max(1, height))
    if scale < 1.0:
        preview = pixbuf.scale_simple(
            max(1, round(width * scale)),
            max(1, round(height * scale)),
            GdkPixbuf.InterpType.BILINEAR,
        )
    else:
        preview = pixbuf
    ok, data = preview.save_to_bufferv("png", [], [])
    if not ok or not data:
        raise ValueError("Could not prepare image preview.")
    return cairo.ImageSurface.create_from_png(io.BytesIO(data))


def decode_image(
    source: str | Path | Gdk.Texture | bytes,
    on_preview: Callable[[cairo.ImageSurface], None] | None = None,
) -> list[Result]:
    pixbuf = _load_pixbuf(source)
    width = pixbuf.get_width()
    height = pixbuf.get_height()

    if on_preview is not None:
        surface = _make_preview_surface(pixbuf)
        on_preview(surface)

    # Composite transparency over white so transparent QR exports retain contrast.
    if pixbuf.get_has_alpha():
        opaque = pixbuf.composite_color_simple(
            width,
            height,
            GdkPixbuf.InterpType.NEAREST,
            255,
            16,
            0xFFFFFFFF,
            0xFFFFFFFF,
        )
        if opaque is None:
            raise ValueError("Image is too large. Try cropping it.")
        working = opaque
    else:
        working = pixbuf

    with TemporaryDirectory(prefix="qr-pc-") as directory:
        path = Path(directory) / "screen.png"
        try:
            working.savev(str(path), "png", [], [])
        except GLib.Error as error:
            raise ValueError("Could not prepare image for scanning.") from error

        process = subprocess.run(
            [
                "ZXingReader",
                "-formats",
                "QRCode,MicroQRCode,rMQRCode",
                "-json",
                "-mode",
                "plain",
                str(path),
            ],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=12,
        )

    results: list[Result] = []
    for line in process.stdout.splitlines():
        if not line.startswith("{"):
            continue
        entry = json.loads(line)
        text = entry.get("Text")
        if not text:
            continue
        points = tuple(
            (int(x) / max(1, width), int(y) / max(1, height))
            for x, y in re.findall(r"(-?\d+)x(-?\d+)", entry.get("Position", ""))
        )
        results.append(Result(text, points))

    if not results and process.stderr.strip():
        raise ValueError("Could not decode image. Try another screenshot.")
    return results


def start_scan_async(
    source: str | Path | Gdk.Texture | bytes,
    on_preview: Callable[[cairo.ImageSurface], None],
    on_finished: Callable[[list[Result], str], None],
) -> None:
    def worker() -> None:
        try:
            results = decode_image(
                source,
                on_preview=lambda surface: GLib.idle_add(on_preview, surface),
            )
            GLib.idle_add(on_finished, results, "")
        except FileNotFoundError:
            GLib.idle_add(on_finished, [], "The zxing-cpp package is required for scanning.")
        except subprocess.TimeoutExpired:
            GLib.idle_add(
                on_finished,
                [],
                "Scanning took too long. Try cropping the image.",
            )
        except (OSError, ValueError, RuntimeError) as error:
            GLib.idle_add(on_finished, [], str(error))

    threading.Thread(target=worker, daemon=True).start()
