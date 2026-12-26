<div align="center">
  <img src="io.github.fpp_labs.QR_PC.svg" width="112" height="112" alt="QR PC Icon" />
  <h1>QR PC</h1>
  <p><strong>Scan and design QR codes offline on GNOME and macOS.</strong></p>
  <p>
    <img src="https://img.shields.io/badge/macOS-14%2B-222222?style=flat-square" alt="macOS 14+" />
    <img src="https://img.shields.io/badge/GTK-4-3584e4?style=flat-square" alt="GTK 4" />
    <img src="https://img.shields.io/badge/Libadwaita-GNOME%20HIG-1c71d8?style=flat-square" alt="Libadwaita" />
    <img src="https://img.shields.io/badge/Engine-ZXing--C%2B%2B-26a269?style=flat-square" alt="ZXing" />
    <img src="https://img.shields.io/badge/Packages-Arch%20%C2%B7%20DEB%20%C2%B7%20RPM-5e5c64?style=flat-square" alt="Packages" />
  </p>
</div>

---

## macOS

[Download QR PC for macOS (DMG)](https://github.com/FPP-Labs/QR_PC/releases/download/v1.0.4/QR-PC-macOS-arm64.dmg) for Apple Silicon with macOS 14 or newer. Open the disk image and drag **QR PC** into **Applications**. The app is ad hoc signed and has not been notarized by Apple.

The native SwiftUI app uses Vision for scanning, Core Image for generation and AVFoundation for the camera. To build from source, use Swift 6 and the macOS SDK from the repository root.

```bash
swift test --package-path macos
./macos/build-app.sh
open "dist/QR PC.app"
```

The build produces a locally signed app and a ZIP for the build machine’s architecture in `dist/`. Launch the app bundle for camera support. macOS may request permission for Camera or Screen & System Audio Recording when you use those features.

<table>
  <tr>
    <td width="55%"><img src="screenshots/macos-create.png" alt="macOS editor with an Ocean Teal QR code and a caption" /></td>
    <td><img src="screenshots/macos-scan.png" alt="macOS scanner with two codes and a selected link" /></td>
  </tr>
</table>

- **Scan** (`⌘1`) opens images from Finder, file drop, Open (`⌘O`) or Paste (`⌘V`). Capture a region with `⌘⇧S` or start the camera with `⌘K`. Select a highlighted code to copy its contents (`⌘⇧C`) or open a web link (`⌘Return`). Press `Esc` to clear.
- **Create** (`⌘2`) accepts text, URLs and Wi-Fi settings. Pick styles from the galleries, verify the preview with **Test Scan**, then copy the image or save a PNG or SVG with `⌘S`. Custom images are embedded in SVG as PNG data. Choose **Website Favicon** to load an icon automatically over HTTPS from the displayed host after a short pause in typing. The request excludes the URL path and query.

## GNOME screenshots

<table>
  <tr>
    <td align="center" width="50%">
      <img src="screenshots/create-dark.png" alt="Create Styled QR Code (Dark)" /><br />
      <sub><strong>Create — Dark Theme</strong> · Fluid modules, Leaf eyes, Card Badge &amp; website favicon</sub>
    </td>
    <td align="center" width="50%">
      <img src="screenshots/style-picker.png" alt="Visual Style Picker Gallery" /><br />
      <sub><strong>Visual Style Gallery</strong> · Live scannable examples for modules, eyes, frames &amp; themes</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="screenshots/scan-dark.png" alt="Scan QR Code with Detection Highlight" /><br />
      <sub><strong>Scan</strong> · Animated preview, multi-QR selector, link &amp; Wi-Fi detection</sub>
    </td>
    <td align="center" width="50%">
      <img src="screenshots/create-light.png" alt="Create Wi-Fi QR Code (Light)" /><br />
      <sub><strong>Create — Light Theme</strong> · Wi-Fi preset, Horizontal Bars, Viewfinder &amp; Wi-Fi icon</sub>
    </td>
  </tr>
</table>

---

## GNOME features

### Scan (`Alt+1`)
- **Multiple input sources**: drag and drop images anywhere in the window, open files (`Ctrl+O`), paste screenshots from the clipboard (`Ctrl+V`), capture a screen region interactively (`Ctrl+Shift+S`), or scan live with a webcam (`Ctrl+K`).
- **Animated detection preview**: highlights every detected QR code right on top of the image and lets you switch between multiple codes on the same screenshot.
- **Smart result actions**: automatically identifies `http`/`https` links (with domain badge and one-click browser launch) and `WIFI:` networks (displaying the SSID).

### Create (`Alt+2`)
- **Text, URL & Wi-Fi presets**: live QR code generation as you type, including WPA/WPA2, WEP, open, and hidden Wi-Fi credentials.
- **Visual style galleries**: click **Module Style**, **Corner Eyes**, **Frame**, or **Color Theme** to browse live scannable preview cards (all example QR codes point to `https://github.com/FPP-Labs`).
  - **8 module / bar styles**: Classic, Rounded, Dots, Fluid, Horizontal Bars, Vertical Bars, Diamonds, Classy Leaf.
  - **6 corner eye styles**: Square, Rounded, Circle, Squircle, Leaf, Square + Dot.
  - **7 frame styles**: None, Thin Border, Viewfinder, Bottom Label, Top Label, Card Badge, Polaroid (with custom caption text).
  - **8 color themes**: Classic Black, GNOME Blue, Ocean Teal, Sunset, Violet, Slate, Dark Card, plus Custom color pickers.
- **Center icon**: automatically fetch the target **Website Favicon**, pick a **Custom Image** (`PNG`, `SVG`, `JPEG`, `WebP`, `ICO`), or insert the built-in **Wi-Fi Symbol** (with rounded square or circle mask and automatic High `30%` error correction).
- **Export & verify**: save high-resolution **PNG** (`1024 px`) or pure vector **SVG** (`Ctrl+S`), copy the QR image directly to the clipboard, or click **Test Scan** to verify scannability immediately.

### Built for GNOME
- Native **GTK 4** + **Libadwaita** UI following GNOME Human Interface Guidelines.
- Automatically adapts to system Light/Dark mode, system accent color, and narrow window widths (`Adw.Breakpoint`).
- Runs completely offline via `zxing-cpp` (network is only used if you explicitly enable **Website Favicon**).

---

## Linux installation

Pre-built packages (`.pkg.tar.zst`, `.deb`, `.rpm`) are available on the [v1.0.3 Linux release](https://github.com/FPP-Labs/QR_PC/releases/tag/v1.0.3).

### Arch Linux (`.pkg.tar.zst` or `makepkg`)

Install a pre-built Arch package archive:
```bash
sudo pacman -U qr-pc-1.0.3-1-any.pkg.tar.zst
```

Or build directly from this repository:
```bash
makepkg -si
```

### Debian / Ubuntu / Linux Mint (`.deb`)

```bash
sudo apt install ./qr-pc_1.0.3-1_all.deb
```

### Fedora / openSUSE / RHEL (`.rpm`)

```bash
# Fedora
sudo dnf install ./qr-pc-1.0.3-1.noarch.rpm

# openSUSE
sudo zypper install ./qr-pc-1.0.3-1.noarch.rpm
```

### Run from Source

Required runtime packages:
- **Arch Linux**: `python`, `python-gobject`, `python-cairo`, `gtk4`, `libadwaita`, `zxing-cpp>=3.1`
- **Debian / Ubuntu**: `python3`, `python3-gi`, `python3-gi-cairo`, `gir1.2-gtk-4.0`, `gir1.2-adw-1`, `gir1.2-gdkpixbuf-2.0`, `zxing-cpp-tools`
- **Fedora**: `python3`, `python3-gobject`, `python3-cairo`, `gtk4`, `libadwaita`, `zxing-cpp`

Optional packages for screen capture and live camera scanning: `libportal-gtk4`, `gstreamer` (`base` + `good` plugins), `grim`, `slurp`.

```bash
./qr_pc.py
./qr_pc.py /path/to/screenshot.png
```

---

## Building Linux packages

Build `.deb`, `.rpm`, and Arch `.pkg.tar.zst` packages (plus `SHA256SUMS`) into `dist/`:

```bash
./packaging/build-packages.sh
```

Requires `makepkg`, `dpkg-deb` (`dpkg`), and `rpmbuild` (`rpm-tools`).

---

## GNOME keyboard shortcuts

| Shortcut | Action |
| --- | --- |
| `Alt+1` / `Alt+2` | Switch between **Scan** and **Create** |
| `Ctrl+O` | Open image file |
| `Ctrl+Shift+S` | Capture screen region |
| `Ctrl+V` | Paste screenshot from clipboard |
| `Ctrl+K` | Toggle live webcam scanner |
| `Ctrl+Shift+C` | Copy decoded QR content |
| `Ctrl+Enter` | Open detected link in browser |
| `Ctrl+S` | Save generated QR code (PNG / SVG) |
| `Esc` | Clear current scan |
| `Ctrl+?` / `F1` | Show keyboard shortcuts dialog |
| `Ctrl+Q` / `Ctrl+W` | Quit / Close window |
