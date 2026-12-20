# QR PC

QR PC scans and generates QR codes completely offline using `zxing-cpp`. Its interface is built with GTK 4 and Libadwaita following GNOME design guidelines, automatically adapting to light/dark themes, system accent colors, and window width.

## Features

### Scan (`Alt+1`)
- Drag and drop an image, open a file (`Ctrl+O`), or paste a screenshot from the clipboard (`Ctrl+V`).
- **Screen** (`Ctrl+Shift+S`): interactive screen region capture via `xdg-desktop-portal` (with `slurp` + `grim` fallback on Wayland).
- **Camera** (`Ctrl+K`): live webcam QR scanning via GStreamer.
- Highlights detected QR codes, supports multiple codes in a single image, identifies links and Wi-Fi networks, and lets you copy content (`Ctrl+Shift+C`) or open links (`Ctrl+Enter`).

### Create (`Alt+2`)
- Live QR code generation for **Text or URL** and **Wi-Fi Networks** (SSID, password, WPA/WEP/None, hidden network).
- Configurable error correction level (`L`, `M`, `Q`, `H`).
- Export to **PNG** (1024×1024) or vector **SVG** (`Ctrl+S`), copy the QR image to the clipboard, or verify it immediately with **Test Scan**.

## Arch Linux

Required packages: `python`, `python-gobject`, `python-cairo`, `gtk4`, `libadwaita`, `zxing-cpp>=3.1`.
Optional packages for screen capture and webcam scanning: `libportal-gtk4`, `gstreamer`, `gst-plugins-base`, `gst-plugins-good`, `grim`, `slurp`.

```bash
./qr_pc.py
./qr_pc.py /path/to/screenshot.png
```

Run `makepkg -si` to build and install the package with the **QR PC** launcher entry and the `qr-pc` command.
