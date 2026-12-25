from collections import OrderedDict
from collections.abc import Callable
import ipaddress
from pathlib import Path
import threading
from urllib.error import URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

import gi

gi.require_version("GdkPixbuf", "2.0")
gi.require_version("GLib", "2.0")
from gi.repository import GdkPixbuf, GLib

_USER_AGENT = "QR-PC/1.0.3 (+https://github.com/FPP-Labs/QR_PC)"
_MAX_DOWNLOAD_BYTES = 2 * 1024 * 1024
_MAX_CACHE_ENTRIES = 64
_LOCAL_SUFFIXES = (
    ".local",
    ".localhost",
    ".internal",
    ".lan",
    ".home",
    ".home.arpa",
    ".localdomain",
    ".corp",
    ".intranet",
    ".arpa",
)
_FAVICON_CACHE: OrderedDict[str, bytes] = OrderedDict()
_CACHE_LOCK = threading.Lock()


def _cache_get(domain: str) -> bytes | None:
    with _CACHE_LOCK:
        data = _FAVICON_CACHE.get(domain)
        if data is not None:
            _FAVICON_CACHE.move_to_end(domain)
        return data


def _cache_put(domain: str, data: bytes) -> None:
    with _CACHE_LOCK:
        _FAVICON_CACHE[domain] = data
        _FAVICON_CACHE.move_to_end(domain)
        while len(_FAVICON_CACHE) > _MAX_CACHE_ENTRIES:
            _FAVICON_CACHE.popitem(last=False)


def _cache_pop(domain: str) -> None:
    with _CACHE_LOCK:
        _FAVICON_CACHE.pop(domain, None)


def _is_public_hostname(host: str) -> bool:
    if not host or "." not in host or len(host) > 253:
        return False
    try:
        ipaddress.ip_address(host)
        return False
    except ValueError:
        pass
    if host == "localhost" or any(host.endswith(suffix) for suffix in _LOCAL_SUFFIXES):
        return False
    labels = host.split(".")
    for label in labels:
        if not label or len(label) > 63 or label.startswith("-") or label.endswith("-"):
            return False
    return True


def extract_domain(text: str) -> str:
    candidate = text.strip()
    if not candidate or any(ch.isspace() for ch in candidate):
        return ""
    if "://" not in candidate:
        # Allow bare domain inputs like "github.com/user"
        if "." in candidate.split("/")[0] and not candidate.upper().startswith("WIFI:"):
            candidate = "https://" + candidate
        else:
            return ""
    parsed = urlsplit(candidate)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
        return ""
    host = parsed.hostname.lower().strip(".")
    if not _is_public_hostname(host):
        return ""
    return host


def _pixbuf_to_logo_png(pixbuf: GdkPixbuf.Pixbuf, max_dim: int = 256) -> bytes:
    w = pixbuf.get_width()
    h = pixbuf.get_height()
    if w < 1 or h < 1:
        raise ValueError("Invalid image dimensions.")
    if w > max_dim or h > max_dim:
        scale = min(max_dim / w, max_dim / h)
        pixbuf = pixbuf.scale_simple(
            max(1, round(w * scale)),
            max(1, round(h * scale)),
            GdkPixbuf.InterpType.HYPER,
        )
    ok, data = pixbuf.save_to_bufferv("png", [], [])
    if not ok or not data:
        raise ValueError("Could not encode logo image.")
    return bytes(data)


def load_logo_file(path: str | Path) -> bytes:
    try:
        pixbuf = GdkPixbuf.Pixbuf.new_from_file(str(path))
    except GLib.Error as error:
        raise ValueError("Could not open logo image.") from error
    if pixbuf is None:
        raise ValueError("Could not open logo image.")
    oriented = pixbuf.apply_embedded_orientation()
    return _pixbuf_to_logo_png(oriented if oriented is not None else pixbuf)


def _decode_bytes_to_logo_png(raw: bytes) -> bytes | None:
    if not raw or len(raw) < 32:
        return None
    loader = GdkPixbuf.PixbufLoader()
    try:
        loader.write(raw)
        loader.close()
        pixbuf = loader.get_pixbuf()
    except GLib.Error:
        try:
            loader.close()
        except GLib.Error:
            pass
        return None
    if pixbuf is None or pixbuf.get_width() < 16 or pixbuf.get_height() < 16:
        return None
    return _pixbuf_to_logo_png(pixbuf, max_dim=256)


def _download_bytes(url: str, timeout: float = 4.0) -> bytes | None:
    req = Request(url, headers={"User-Agent": _USER_AGENT})
    try:
        with urlopen(req, timeout=timeout) as resp:
            if getattr(resp, "status", 200) >= 400:
                return None
            return resp.read(_MAX_DOWNLOAD_BYTES)
    except (URLError, TimeoutError, OSError, ValueError):
        return None


def fetch_favicon_sync(domain: str) -> bytes | None:
    if not _is_public_hostname(domain):
        return None
    cached = _cache_get(domain)
    if cached is not None:
        return cached

    encoded = quote(domain, safe="")
    candidates = (
        f"https://{domain}/apple-touch-icon.png",
        f"https://www.google.com/s2/favicons?domain={encoded}&sz=128",
        f"https://icons.duckduckgo.com/ip3/{encoded}.ico",
        f"https://{domain}/favicon.ico",
    )
    for url in candidates:
        raw = _download_bytes(url)
        if raw is None:
            continue
        png = _decode_bytes_to_logo_png(raw)
        if png is not None:
            _cache_put(domain, png)
            return png
    return None


def fetch_favicon_async(
    domain: str,
    on_done: Callable[[str, bytes | None, str], None],
    force: bool = False,
) -> None:
    if force:
        _cache_pop(domain)
    else:
        cached = _cache_get(domain)
        if cached is not None:
            GLib.idle_add(on_done, domain, cached, "")
            return

    def worker() -> None:
        png = fetch_favicon_sync(domain)
        if png is not None:
            GLib.idle_add(on_done, domain, png, "")
        else:
            GLib.idle_add(on_done, domain, None, f"Could not fetch icon for {domain}")

    threading.Thread(target=worker, daemon=True).start()
