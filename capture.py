from collections.abc import Callable
import io
from pathlib import Path
import shutil
import subprocess
from tempfile import NamedTemporaryFile
import threading
import time

import cairo
import gi

gi.require_version("Gio", "2.0")
gi.require_version("GLib", "2.0")
gi.require_version("Gtk", "4.0")
from gi.repository import Gio, GLib, Gtk

from scanner import Result, decode_image

try:
    gi.require_version("Xdp", "1.0")
    gi.require_version("XdpGtk4", "1.0")
    from gi.repository import Xdp, XdpGtk4

    HAS_PORTAL = True
except (ValueError, ImportError):
    Xdp = None
    XdpGtk4 = None
    HAS_PORTAL = False

try:
    gi.require_version("Gst", "1.0")
    from gi.repository import Gst

    Gst.init(None)
    HAS_GST = True
except (ValueError, ImportError):
    Gst = None
    HAS_GST = False


def _capture_slurp_grim(on_done: Callable[[bytes | str | None, str], None]) -> None:
    def worker() -> None:
        try:
            slurp = subprocess.run(
                ["slurp"],
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                timeout=60,
            )
            if slurp.returncode != 0:
                # User pressed Escape / cancelled selection.
                GLib.idle_add(on_done, None, "")
                return
            region = slurp.stdout.strip()
            if not region:
                GLib.idle_add(on_done, None, "")
                return

            with NamedTemporaryFile(prefix="qr-pc-shot-", suffix=".png", delete=False) as tmp:
                tmp_path = Path(tmp.name)
            try:
                grim = subprocess.run(
                    ["grim", "-g", region, str(tmp_path)],
                    capture_output=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=10,
                )
                if grim.returncode != 0 or not tmp_path.exists():
                    GLib.idle_add(on_done, None, "Не удалось сделать снимок области экрана.")
                    return
                data = tmp_path.read_bytes()
                GLib.idle_add(on_done, data, "")
            finally:
                tmp_path.unlink(missing_ok=True)
        except subprocess.TimeoutExpired:
            GLib.idle_add(on_done, None, "Время выбора области экрана истекло.")
        except OSError as error:
            GLib.idle_add(on_done, None, f"Не удалось снять экран: {error}")

    threading.Thread(target=worker, daemon=True).start()


def capture_screen_async(
    window: Gtk.Window,
    on_done: Callable[[bytes | str | None, str], None],
) -> None:
    """Capture an interactive screenshot via XDG Desktop Portal with slurp+grim fallback."""
    has_slurp_grim = bool(shutil.which("slurp") and shutil.which("grim"))

    if HAS_PORTAL:
        try:
            portal = Xdp.Portal()
            parent = XdpGtk4.parent_new_gtk(window)
        except Exception:
            portal = None
            parent = None

        if portal is not None:
            def on_portal_done(src_portal, result) -> None:
                try:
                    uri = src_portal.take_screenshot_finish(result)
                except GLib.Error as error:
                    msg = (error.message or "").lower()
                    if "cancel" in msg or error.code == Gio.IOErrorEnum.CANCELLED:
                        on_done(None, "")
                        return
                    if has_slurp_grim:
                        _capture_slurp_grim(on_done)
                        return
                    on_done(None, "Не удалось сделать снимок экрана через портал.")
                    return

                if not uri:
                    on_done(None, "")
                    return
                file = Gio.File.new_for_uri(uri)
                path = file.get_path()
                if path:
                    on_done(path, "")
                else:
                    on_done(None, "Не удалось прочитать сохранённый снимок экрана.")

            portal.take_screenshot(parent, Xdp.ScreenshotFlags.INTERACTIVE, None, on_portal_done)
            return

    if has_slurp_grim:
        _capture_slurp_grim(on_done)
    else:
        on_done(None, "Для снимка экрана нужен xdg-desktop-portal или slurp + grim.")


def is_camera_available() -> bool:
    if not HAS_GST:
        return False
    if any(Path("/dev").glob("video*")):
        return True
    if HAS_PORTAL:
        try:
            return bool(Xdp.Portal().is_camera_present())
        except Exception:
            return False
    return False


class CameraScanner:
    """Live GStreamer camera preview with periodic background QR decoding."""

    def __init__(
        self,
        on_frame: Callable[[cairo.ImageSurface], None],
        on_detected: Callable[[cairo.ImageSurface, list[Result]], None],
        on_error: Callable[[str], None],
    ) -> None:
        self._on_frame = on_frame
        self._on_detected = on_detected
        self._on_error = on_error
        self._pipeline = None
        self._running = False
        self._decoding = False
        self._last_decode = 0.0
        self._lock = threading.Lock()

    @property
    def active(self) -> bool:
        return self._running

    def start(self) -> tuple[bool, str]:
        if self._running:
            return True, ""
        if not HAS_GST:
            return False, "Для камеры требуется GStreamer (gst-plugins-base и gst-plugins-good)."
        if not is_camera_available():
            return False, "Камера не найдена. Подключите веб-камеру и попробуйте снова."

        source_desc = self._choose_video_source()
        if source_desc is None:
            return False, "Не найден видеоисточник GStreamer (pipewiresrc или v4l2src)."

        desc = (
            f"{source_desc} ! videoconvert ! "
            "video/x-raw,format=BGRx ! "
            "appsink name=sink emit-signals=true drop=true max-buffers=1 sync=false"
        )
        try:
            pipeline = Gst.parse_launch(desc)
        except GLib.Error as error:
            return False, f"Не удалось запустить камеру: {error.message}"

        sink = pipeline.get_by_name("sink")
        if sink is None:
            return False, "Не удалось инициализировать захват видео."

        sink.connect("new-sample", self._on_new_sample)
        bus = pipeline.get_bus()
        bus.add_signal_watch()
        bus.connect("message::error", self._on_bus_error)

        state_ret = pipeline.set_state(Gst.State.PLAYING)
        if state_ret == Gst.StateChangeReturn.FAILURE:
            pipeline.set_state(Gst.State.NULL)
            return False, "Не удалось открыть камеру."

        self._pipeline = pipeline
        self._running = True
        self._decoding = False
        self._last_decode = 0.0
        return True, ""

    def stop(self) -> None:
        self._running = False
        pipeline = self._pipeline
        self._pipeline = None
        if pipeline is not None:
            bus = pipeline.get_bus()
            if bus is not None:
                bus.remove_signal_watch()
            pipeline.set_state(Gst.State.NULL)

    @staticmethod
    def _choose_video_source() -> str | None:
        if any(Path("/dev").glob("video*")) and Gst.ElementFactory.find("v4l2src"):
            return "v4l2src"
        if Gst.ElementFactory.find("pipewiresrc"):
            return "pipewiresrc"
        if Gst.ElementFactory.find("autovideosrc"):
            return "autovideosrc"
        return None

    def _on_bus_error(self, _bus, message) -> None:
        err, _debug = message.parse_error()
        self.stop()
        GLib.idle_add(self._on_error, f"Ошибка камеры: {err.message}")

    def _on_new_sample(self, sink) -> Gst.FlowReturn:
        if not self._running:
            return Gst.FlowReturn.OK

        sample = sink.emit("pull-sample")
        if sample is None:
            return Gst.FlowReturn.OK

        caps = sample.get_caps()
        structure = caps.get_structure(0)
        width = structure.get_value("width")
        height = structure.get_value("height")
        buf = sample.get_buffer()
        ok, map_info = buf.map(Gst.MapFlags.READ)
        if not ok:
            return Gst.FlowReturn.OK

        try:
            stride = cairo.ImageSurface.format_stride_for_width(cairo.FORMAT_RGB24, width)
            expected = stride * height
            if len(map_info.data) < expected:
                return Gst.FlowReturn.OK
            raw = bytearray(map_info.data[:expected])
        finally:
            buf.unmap(map_info)

        surface = cairo.ImageSurface.create_for_data(raw, cairo.FORMAT_RGB24, width, height, stride)
        # Keep a reference to the backing bytearray alive on the surface object.
        surface._backing_buffer = raw  # type: ignore[attr-defined]
        GLib.idle_add(self._deliver_frame, surface)

        now = time.monotonic()
        with self._lock:
            should_decode = not self._decoding and (now - self._last_decode) >= 0.35
            if should_decode:
                self._decoding = True
                self._last_decode = now

        if should_decode:
            threading.Thread(
                target=self._decode_frame_worker,
                args=(surface,),
                daemon=True,
            ).start()

        return Gst.FlowReturn.OK

    def _deliver_frame(self, surface: cairo.ImageSurface) -> bool:
        if self._running:
            self._on_frame(surface)
        return False

    def _decode_frame_worker(self, surface: cairo.ImageSurface) -> None:
        try:
            buf = io.BytesIO()
            surface.write_to_png(buf)
            results = decode_image(buf.getvalue())
            if results and self._running:
                GLib.idle_add(self._deliver_detection, surface, results)
        except Exception:
            pass
        finally:
            with self._lock:
                self._decoding = False

    def _deliver_detection(self, surface: cairo.ImageSurface, results: list[Result]) -> bool:
        if self._running:
            self.stop()
            self._on_detected(surface, results)
        return False
