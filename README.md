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

## Features

### Scan
- **Multiple input sources**: drag and drop images anywhere in the window, open files, paste screenshots from the clipboard, capture a screen region interactively, or scan live with a webcam.
- **Animated detection preview**: highlights every detected QR code right on top of the image and lets you switch between multiple codes on the same screenshot.
- **Smart result actions**: automatically identifies `http`/`https` links (with domain badge and one-click browser launch) and `WIFI:` networks (displaying the SSID).

### Create
- **Text, URL & Wi-Fi presets**: live QR code generation as you type, including WPA/WPA2, WEP, open, and hidden Wi-Fi credentials.
- **Visual style galleries**: click **Module Style**, **Corner Eyes**, **Frame**, or **Color Theme** to browse live scannable preview cards (all example QR codes point to `https://github.com/FPP-Labs`).
  - **8 module / bar styles**: Classic, Rounded, Dots, Fluid, Horizontal Bars, Vertical Bars, Diamonds, Classy Leaf.
  - **6 corner eye styles**: Square, Rounded, Circle, Squircle, Leaf, Square + Dot.
  - **7 frame styles**: None, Thin Border, Viewfinder, Bottom Label, Top Label, Card Badge, Polaroid (with custom caption text).
  - **8 color themes**: Classic Black, GNOME Blue, Ocean Teal, Sunset, Violet, Slate, Dark Card, plus Custom color pickers.
- **Center icon**: automatically fetch the target **Website Favicon**, pick a **Custom Image** (`PNG`, `SVG`, `JPEG`, `WebP`, `ICO`), or insert the built-in **Wi-Fi Symbol** (with rounded square or circle mask and automatic High `30%` error correction).
- **Export & verify**: save high-resolution **PNG** (`1024 px`) or pure vector **SVG**, copy the QR image directly to the clipboard, or click **Test Scan** to verify scannability immediately.

### Desktop integration
- **GNOME** uses GTK 4, Libadwaita and ZXing-C++. The interface follows system appearance and adapts to narrow windows.
- **macOS** uses SwiftUI, Vision, Core Image and AVFoundation.
- Scanning and generation run locally. **Website Favicon** uses the network when selected. On macOS, the request goes to the displayed host over HTTPS without the URL path or query.


---

## Screenshots

### GNOME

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

### macOS

<table>
  <tr>
    <td align="center" width="50%">
      <img src="screenshots/macos-create.png" alt="macOS editor with an Ocean Teal QR code and a caption" /><br />
      <sub><strong>Create</strong> · Ocean Teal, Fluid modules and a Card Badge</sub>
    </td>
    <td align="center" width="50%">
      <img src="screenshots/macos-scan.png" alt="macOS scanner with two codes and a selected link" /><br />
      <sub><strong>Scan</strong> · Two detected codes and a selected link</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="screenshots/macos-wifi.png" alt="macOS Wi-Fi QR editor in dark appearance" /><br />
      <sub><strong>Wi-Fi</strong> · Network settings and a center icon</sub>
    </td>
    <td align="center" width="50%">
      <img src="screenshots/macos-styles.png" alt="macOS module style gallery with QR previews" /><br />
      <sub><strong>Module Style</strong> · Live previews for all eight styles</sub>
    </td>
  </tr>
</table>

---

## Installation

### macOS

[Download QR PC for macOS (DMG)](https://github.com/FPP-Labs/QR_PC/releases/download/v1.0.4/QR-PC-macOS-arm64.dmg) for Apple Silicon with macOS 14 or newer. Open the disk image and drag **QR PC** into **Applications**. The app is ad hoc signed and has not been notarized by Apple.

macOS may request Camera or Screen & System Audio Recording permission when you use those features.

### Linux

Pre-built packages (`.pkg.tar.zst`, `.deb`, `.rpm`) are available on the [v1.0.3 Linux release](https://github.com/FPP-Labs/QR_PC/releases/tag/v1.0.3).

#### Arch Linux (`.pkg.tar.zst` or `makepkg`)

Install a pre-built Arch package archive:
```bash
sudo pacman -U qr-pc-1.0.3-1-any.pkg.tar.zst
```

Or build directly from this repository:
```bash
makepkg -si
```

#### Debian / Ubuntu / Linux Mint (`.deb`)

```bash
sudo apt install ./qr-pc_1.0.3-1_all.deb
```

#### Fedora / openSUSE / RHEL (`.rpm`)

```bash
# Fedora / RHEL
sudo dnf install ./qr-pc-1.0.3-1.noarch.rpm

# openSUSE
sudo zypper install ./qr-pc-1.0.3-1.noarch.rpm
```

## Build from source

### macOS

Build with Swift 6 and the macOS SDK from the repository root.

```bash
swift test --package-path macos
./macos/build-app.sh
open "dist/QR PC.app"
```

The build produces a locally signed app and a ZIP for the build machine’s architecture in `dist/`. Launch the app bundle for camera support.

### Linux

Required runtime packages:
- **Arch Linux**: `python`, `python-gobject`, `python-cairo`, `gtk4`, `libadwaita`, `zxing-cpp>=3.1`
- **Debian / Ubuntu**: `python3`, `python3-gi`, `python3-gi-cairo`, `gir1.2-gtk-4.0`, `gir1.2-adw-1`, `gir1.2-gdkpixbuf-2.0`, `zxing-cpp-tools`
- **Fedora**: `python3`, `python3-gobject`, `python3-cairo`, `gtk4`, `libadwaita`, `zxing-cpp`

Optional packages for screen capture and live camera scanning: `libportal-gtk4`, `gstreamer` (`base` + `good` plugins), `grim`, `slurp`.

```bash
./qr_pc.py
./qr_pc.py /path/to/screenshot.png
```

#### Build Linux packages

Build `.deb`, `.rpm`, and Arch `.pkg.tar.zst` packages (plus `SHA256SUMS`) into `dist/`:

```bash
./packaging/build-packages.sh
```

Requires `makepkg`, `dpkg-deb` (`dpkg`), and `rpmbuild` (`rpm-tools`).

## Keyboard shortcuts

| Action | GNOME | macOS |
| --- | --- | --- |
| Switch between **Scan** and **Create** | `Alt+1` / `Alt+2` | `⌘1 / ⌘2` |
| Open image file | `Ctrl+O` | `⌘O` |
| Capture screen region | `Ctrl+Shift+S` | `⌘⇧S` |
| Paste screenshot from clipboard | `Ctrl+V` | `⌘V` |
| Toggle live webcam scanner | `Ctrl+K` | `⌘K` |
| Copy decoded QR content | `Ctrl+Shift+C` | `⌘⇧C` |
| Open detected link in browser | `Ctrl+Enter` | `⌘Return` |
| Save generated QR code (PNG / SVG) | `Ctrl+S` | `⌘S` |
| Clear current scan | `Esc` | `Esc` |
| Show keyboard shortcuts dialog | `Ctrl+?` / `F1` | — |
| Quit / Close window | `Ctrl+Q` / `Ctrl+W` | `⌘Q / ⌘W` |
