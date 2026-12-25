import ast
from pathlib import Path
import re
import sys
import types
import unittest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _install_stubs() -> None:
    """Provide minimal cairo/gi stubs so pure-logic modules can be tested headless."""
    if "cairo" not in sys.modules:
        cairo_mod = types.ModuleType("cairo")
        cairo_mod.FORMAT_RGB24 = 1
        cairo_mod.FORMAT_ARGB32 = 0

        class FakeImageSurface:
            def __init__(self, raw, fmt, width, height, stride):
                self.raw = raw
                self.fmt = fmt
                self.width = width
                self.height = height
                self.stride = stride

            @classmethod
            def create_for_data(cls, raw, fmt, width, height, stride):
                return cls(raw, fmt, width, height, stride)

            @staticmethod
            def format_stride_for_width(_fmt, width):
                return width * 4

            def write_to_png(self, buf):
                buf.write(b"\x89PNG\r\n\x1a\n" + bytes(self.raw))

        cairo_mod.ImageSurface = FakeImageSurface
        cairo_mod.Context = object
        sys.modules["cairo"] = cairo_mod

    if "gi" not in sys.modules:
        gi_mod = types.ModuleType("gi")
        gi_mod.require_version = lambda *_args, **_kwargs: None
        repo_mod = types.ModuleType("gi.repository")

        class _Dummy:
            def __getattr__(self, _name):
                return _Dummy()

        glib_mod = types.SimpleNamespace(
            Error=RuntimeError,
            idle_add=lambda fn, *args: fn(*args),
            Bytes=types.SimpleNamespace(new=lambda b: b),
        )
        repo_mod.GLib = glib_mod
        repo_mod.GdkPixbuf = _Dummy()
        repo_mod.Gdk = _Dummy()
        repo_mod.Gio = _Dummy()
        repo_mod.Gtk = _Dummy()
        repo_mod.Adw = types.SimpleNamespace(Dialog=object)

        gi_mod.repository = repo_mod
        sys.modules["gi"] = gi_mod
        sys.modules["gi.repository"] = repo_mod


_install_stubs()

import capture  # noqa: E402
import favicon  # noqa: E402
import generator  # noqa: E402
import style_picker  # noqa: E402


class TestFaviconPrivacyAndCache(unittest.TestCase):
    def setUp(self) -> None:
        with favicon._CACHE_LOCK:
            favicon._FAVICON_CACHE.clear()

    def test_extract_domain_accepts_public_urls(self) -> None:
        self.assertEqual(favicon.extract_domain("https://GitHub.com/FPP-Labs"), "github.com")
        self.assertEqual(favicon.extract_domain("http://sub.example.co.uk:8080/a"), "sub.example.co.uk")
        self.assertEqual(favicon.extract_domain("example.org/docs"), "example.org")

    def test_extract_domain_rejects_ips_and_local_hosts(self) -> None:
        for blocked in (
            "http://localhost:8000",
            "http://127.0.0.1:8080/test",
            "192.168.1.1",
            "10.0.0.5/admin",
            "http://[::1]:8000",
            "http://[::ffff:192.168.1.1]/",
            "http://nas.local/files",
            "http://printer.lan",
            "http://service.internal/api",
            "http://router.home.arpa",
            "WIFI:T:WPA;S:My.Network;P:secret;;",
            "not a url",
            "https://bad..example.com",
        ):
            self.assertEqual(favicon.extract_domain(blocked), "", f"Should reject {blocked}")

    def test_favicon_cache_is_bounded_lru(self) -> None:
        for i in range(favicon._MAX_CACHE_ENTRIES + 10):
            favicon._cache_put(f"site{i}.example.com", f"img-{i}".encode())
        with favicon._CACHE_LOCK:
            self.assertEqual(len(favicon._FAVICON_CACHE), favicon._MAX_CACHE_ENTRIES)
            self.assertNotIn("site0.example.com", favicon._FAVICON_CACHE)
            self.assertIn(f"site{favicon._MAX_CACHE_ENTRIES + 9}.example.com", favicon._FAVICON_CACHE)


class TestStyleCacheKey(unittest.TestCase):
    def test_different_logos_same_length_have_distinct_keys(self) -> None:
        s1 = generator.QrStyle(logo_png=b"AAAA1111")
        s2 = generator.QrStyle(logo_png=b"BBBB2222")
        self.assertNotEqual(
            style_picker._style_cache_key(s1, 280),
            style_picker._style_cache_key(s2, 280),
        )

    def test_unlabeled_frame_ignores_frame_text(self) -> None:
        s1 = generator.QrStyle(frame_style="none", frame_text="HELLO")
        s2 = generator.QrStyle(frame_style="none", frame_text="WORLD")
        self.assertEqual(
            style_picker._style_cache_key(s1, 280),
            style_picker._style_cache_key(s2, 280),
        )

    def test_labeled_frame_includes_frame_text(self) -> None:
        s1 = generator.QrStyle(frame_style="badge", frame_text="HELLO")
        s2 = generator.QrStyle(frame_style="badge", frame_text="WORLD")
        self.assertNotEqual(
            style_picker._style_cache_key(s1, 280),
            style_picker._style_cache_key(s2, 280),
        )


class TestExportPathNormalization(unittest.TestCase):
    def test_normalize_export_path(self) -> None:
        self.assertEqual(
            generator.normalize_export_path("/tmp/my-qr", "svg"),
            (Path("/tmp/my-qr.svg"), "svg"),
        )
        self.assertEqual(
            generator.normalize_export_path("/tmp/my-qr", "png"),
            (Path("/tmp/my-qr.png"), "png"),
        )
        self.assertEqual(
            generator.normalize_export_path("/tmp/my-qr.svg", "png"),
            (Path("/tmp/my-qr.svg"), "svg"),
        )
        self.assertEqual(
            generator.normalize_export_path("/tmp/my-qr.PNG", "svg"),
            (Path("/tmp/my-qr.PNG"), "png"),
        )
        self.assertEqual(
            generator.normalize_export_path("/tmp/site.com", "svg"),
            (Path("/tmp/site.com.svg"), "svg"),
        )


class TestCameraScannerCoalescing(unittest.TestCase):
    def test_pending_frame_coalesces_and_does_not_share_surface(self) -> None:
        delivered = []
        detected = []
        cam = capture.CameraScanner(
            on_frame=delivered.append,
            on_detected=lambda surf, res: detected.append((surf, res)),
            on_error=lambda _err: None,
        )
        cam._running = True
        raw1 = bytearray(16)
        raw2 = bytearray(b"\x01" * 16)
        with cam._lock:
            cam._pending_frame = (raw1, 2, 2, 8)
            cam._pending_frame = (raw2, 2, 2, 8)
            cam._frame_scheduled = True

        cam._deliver_pending_frame()
        self.assertEqual(len(delivered), 1)
        self.assertEqual(delivered[0].raw, raw2)
        self.assertFalse(cam._frame_scheduled)

        # Detection creates its own surface on main thread and stops camera.
        det_raw = bytearray(b"\x02" * 16)
        cam._deliver_detection(det_raw, 2, 2, 8, [object()])
        self.assertFalse(cam.active)
        self.assertEqual(len(detected), 1)
        self.assertIsNot(detected[0][0], delivered[0])


class TestUiMarkupSafety(unittest.TestCase):
    def test_dynamic_action_rows_disable_markup(self) -> None:
        src = (ROOT / "qr_pc.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        disabled_attrs = set()
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "set_use_markup"
                and isinstance(node.func.value, ast.Attribute)
                and node.args
                and isinstance(node.args[0], ast.Constant)
                and node.args[0].value is False
            ):
                disabled_attrs.add(node.func.value.attr)
        for required in ("status_row", "favicon_row", "custom_logo_row", "selector_row"):
            self.assertIn(required, disabled_attrs)


class TestVersionConsistency(unittest.TestCase):
    def test_all_manifests_match_app_version(self) -> None:
        qr_src = (ROOT / "qr_pc.py").read_text(encoding="utf-8")
        app_ver = re.search(r'^APP_VERSION\s*=\s*"([^"]+)"', qr_src, re.M).group(1)
        self.assertIn(f"QR-PC/{app_ver} ", favicon._USER_AGENT)

        pkgbuild = (ROOT / "PKGBUILD").read_text(encoding="utf-8")
        self.assertEqual(re.search(r"^pkgver=(.+)$", pkgbuild, re.M).group(1), app_ver)

        spec = (ROOT / "packaging/qr-pc.spec").read_text(encoding="utf-8")
        self.assertEqual(re.search(r"^Version:\s*(\S+)$", spec, re.M).group(1), app_ver)

        metainfo = (ROOT / "io.github.fpp_labs.QR_PC.metainfo.xml").read_text(encoding="utf-8")
        self.assertEqual(re.search(r'<release version="([^"]+)"', metainfo).group(1), app_ver)


if __name__ == "__main__":
    unittest.main()
