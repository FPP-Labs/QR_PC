from collections.abc import Callable
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import threading

import gi

gi.require_version("GLib", "2.0")
from gi.repository import GLib

EC_LEVELS = ("L", "M", "Q", "H")
MAX_QR_BYTES = 2900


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


def _run_zxing_writer(text: str, ec_level: str, output_path: Path, size: int | None) -> None:
    if not text:
        raise ValueError("Введите текст для создания QR-кода.")
    if len(text.encode("utf-8")) > MAX_QR_BYTES:
        raise ValueError("Слишком длинный текст для одного QR-кода.")

    level = ec_level if ec_level in EC_LEVELS else "M"
    cmd = ["ZXingWriter", "-options", f"ecLevel={level}"]
    if size is not None:
        cmd.extend(["-scale", str(-abs(size))])
    cmd.extend(["QRCode", text, str(output_path)])

    process = subprocess.run(
        cmd,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=10,
    )
    if process.returncode != 0 or not output_path.exists():
        detail = process.stderr.strip()
        if "too large" in detail.lower() or "data" in detail.lower():
            raise ValueError("Слишком много данных для выбранного уровня коррекции ошибок.")
        raise ValueError(detail or "Не удалось создать QR-код.")


def generate_qr_png(text: str, ec_level: str = "M", size: int = 640) -> bytes:
    with TemporaryDirectory(prefix="qr-pc-gen-") as directory:
        out_path = Path(directory) / "qr.png"
        _run_zxing_writer(text, ec_level, out_path, size=size)
        return out_path.read_bytes()


def generate_qr_svg(text: str, ec_level: str = "M") -> bytes:
    with TemporaryDirectory(prefix="qr-pc-gen-") as directory:
        out_path = Path(directory) / "qr.svg"
        _run_zxing_writer(text, ec_level, out_path, size=None)
        return out_path.read_bytes()


def export_qr_file(text: str, dest: str | Path, ec_level: str = "M", size: int = 1024) -> None:
    dest_path = Path(dest)
    ext = dest_path.suffix.lower()
    if ext == ".svg":
        data = generate_qr_svg(text, ec_level=ec_level)
    elif ext in {".jpg", ".jpeg"}:
        with TemporaryDirectory(prefix="qr-pc-gen-") as directory:
            out_path = Path(directory) / "qr.jpg"
            _run_zxing_writer(text, ec_level, out_path, size=size)
            data = out_path.read_bytes()
    else:
        data = generate_qr_png(text, ec_level=ec_level, size=size)
    dest_path.write_bytes(data)


def generate_qr_async(
    text: str,
    ec_level: str,
    on_done: Callable[[bytes | None, str], None],
    size: int = 640,
) -> None:
    def worker() -> None:
        try:
            data = generate_qr_png(text, ec_level=ec_level, size=size)
            GLib.idle_add(on_done, data, "")
        except FileNotFoundError:
            GLib.idle_add(on_done, None, "Для генерации нужен пакет zxing-cpp.")
        except subprocess.TimeoutExpired:
            GLib.idle_add(on_done, None, "Генерация QR-кода заняла слишком много времени.")
        except (OSError, ValueError, RuntimeError) as error:
            GLib.idle_add(on_done, None, str(error))

    threading.Thread(target=worker, daemon=True).start()
