from collections.abc import Callable
import io
import os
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
                    GLib.idle_add(on_done, None, "Could not capture the selected screen area.")
                    return
                data = tmp_path.read_bytes()
                GLib.idle_add(on_done, data, "")
            finally:
                tmp_path.unlink(missing_ok=True)
        except subprocess.TimeoutExpired:
            GLib.idle_add(on_done, None, "Screen selection timed out.")
        except OSError as error:
            GLib.idle_add(on_done, None, f"Could not capture screen: {error}")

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
                    on_done(None, "Could not take a screenshot via the desktop portal.")
                    return

                if not uri:
                    on_done(None, "")
                    return
                file = Gio.File.new_for_uri(uri)
                path = file.get_path()
                if path:
                    on_done(path, "")
                else:
                    on_done(None, "Could not read the captured screenshot.")

            portal.take_screenshot(parent, Xdp.ScreenshotFlags.INTERACTIVE, None, on_portal_done)
            return

    if has_slurp_grim:
        _capture_slurp_grim(on_done)
    else:
        on_done(None, "Screen capture requires xdg-desktop-portal or slurp + grim.")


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
        self._pw_fd: int | None = None
        self._running = False
        self._decoding = False
        self._last_decode = 0.0
        self._pending_frame: tuple[bytearray, int, int, int] | None = None
        self._frame_scheduled = False
        self._lock = threading.Lock()

    @staticmethod
    def _make_surface(
        raw: bytearray, width: int, height: int, stride: int
    ) -> cairo.ImageSurface:
        surface = cairo.ImageSurface.create_for_data(
            raw, cairo.FORMAT_RGB24, width, height, stride
        )
        # Keep a reference to the backing bytearray alive on the surface object.
        surface._backing_buffer = raw  # type: ignore[attr-defined]
        return surface

    @property
    def active(self) -> bool:
        return self._running

    def start_async(
        self,
        window: Gtk.Window,
        on_result: Callable[[bool, str], None],
    ) -> None:
        if self._running:
            on_result(True, "")
            return
        if not HAS_GST:
            on_result(False, "Camera scanning requires GStreamer (gst-plugins-base and gst-plugins-good).")
            return
        if not is_camera_available():
            on_result(False, "No camera found. Connect a webcam and try again.")
            return

        if HAS_PORTAL and Xdp.Portal.running_under_sandbox() and Gst.ElementFactory.find("pipewiresrc"):
            try:
                portal = Xdp.Portal()
                parent = XdpGtk4.parent_new_gtk(window)
            except Exception:
                portal = None
                parent = None

            if portal is not None:
                def on_portal_camera(src_portal, result) -> None:
                    try:
                        allowed = src_portal.access_camera_finish(result)
                    except GLib.Error:
                        on_result(False, "Camera access was denied.")
                        return
                    if not allowed:
                        on_result(False, "Camera access was denied.")
                        return
                    fd = src_portal.open_pipewire_remote_for_camera()
                    if fd < 0:
                        on_result(False, "Could not open camera stream via PipeWire.")
                        return
                    ok, err = self._launch_pipeline(f"pipewiresrc fd={fd}", pw_fd=fd)
                    on_result(ok, err)

                portal.access_camera(parent, Xdp.CameraFlags.NONE, None, on_portal_camera)
                return

        source_desc = self._choose_video_source()
        if source_desc is None:
            on_result(False, "No GStreamer video source found (pipewiresrc or v4l2src).")
            return
        ok, err = self._launch_pipeline(source_desc)
        on_result(ok, err)

    def _launch_pipeline(self, source_desc: str, pw_fd: int | None = None) -> tuple[bool, str]:
        desc = (
            f"{source_desc} ! videoconvert ! "
            "video/x-raw,format=BGRx ! "
            "appsink name=sink emit-signals=true drop=true max-buffers=1 sync=false"
        )
        try:
            pipeline = Gst.parse_launch(desc)
        except GLib.Error as error:
            if pw_fd is not None:
                try:
                    os.close(pw_fd)
                except OSError:
                    pass
            return False, f"Could not start camera: {error.message}"

        sink = pipeline.get_by_name("sink")
        if sink is None:
            if pw_fd is not None:
                try:
                    os.close(pw_fd)
                except OSError:
                    pass
            return False, "Could not initialize video capture."

        sink.connect("new-sample", self._on_new_sample)
        bus = pipeline.get_bus()
        bus.add_signal_watch()
        bus.connect("message::error", self._on_bus_error)

        state_ret = pipeline.set_state(Gst.State.PLAYING)
        if state_ret == Gst.StateChangeReturn.FAILURE:
            pipeline.set_state(Gst.State.NULL)
            if pw_fd is not None:
                try:
                    os.close(pw_fd)
                except OSError:
                    pass
            return False, "Could not open camera."

        self._pipeline = pipeline
        self._pw_fd = pw_fd
        self._running = True
        self._decoding = False
        self._last_decode = 0.0
        return True, ""

    def stop(self) -> None:
        with self._lock:
            self._running = False
            self._pending_frame = None
            self._frame_scheduled = False
        pipeline = self._pipeline
        self._pipeline = None
        if pipeline is not None:
            bus = pipeline.get_bus()
            if bus is not None:
                bus.remove_signal_watch()
            pipeline.set_state(Gst.State.NULL)
        if self._pw_fd is not None:
            fd = self._pw_fd
            self._pw_fd = None
            try:
                os.close(fd)
            except OSError:
                pass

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
        GLib.idle_add(self._on_error, f"Camera error: {err.message}")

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

        now = time.monotonic()
        decode_raw: bytearray | None = None
        with self._lock:
            if not self._running:
                return Gst.FlowReturn.OK
            self._pending_frame = (raw, width, height, stride)
            schedule_ui = not self._frame_scheduled
            if schedule_ui:
                self._frame_scheduled = True
            should_decode = not self._decoding and (now - self._last_decode) >= 0.35
            if should_decode:
                self._decoding = True
                self._last_decode = now
                decode_raw = bytearray(raw)

        if schedule_ui:
            GLib.idle_add(self._deliver_pending_frame)

        if decode_raw is not None:
            threading.Thread(
                target=self._decode_frame_worker,
                args=(decode_raw, width, height, stride),
                daemon=True,
            ).start()

        return Gst.FlowReturn.OK

    def _deliver_pending_frame(self) -> bool:
        with self._lock:
            self._frame_scheduled = False
            frame = self._pending_frame
            self._pending_frame = None
            running = self._running
        if running and frame is not None:
            raw, width, height, stride = frame
            self._on_frame(self._make_surface(raw, width, height, stride))
        return False

    def _decode_frame_worker(
        self, raw: bytearray, width: int, height: int, stride: int
    ) -> None:
        try:
            surface = self._make_surface(raw, width, height, stride)
            buf = io.BytesIO()
            surface.write_to_png(buf)
            del surface
            results = decode_image(buf.getvalue())
            if results and self._running:
                GLib.idle_add(self._deliver_detection, raw, width, height, stride, results)
        except Exception:
            pass
        finally:
            with self._lock:
                self._decoding = False

    def _deliver_detection(
        self,
        raw: bytearray,
        width: int,
        height: int,
        stride: int,
        results: list[Result],
    ) -> bool:
        if self._running:
            self.stop()
            self._on_detected(self._make_surface(raw, width, height, stride), results)
        return False
