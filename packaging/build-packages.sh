#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DIST_DIR="$ROOT_DIR/dist"
APP_ID="io.github.fpp_labs.QR_PC"
VERSION="$(awk -F= '/^pkgver=/{print $2}' "$ROOT_DIR/PKGBUILD")"
RELEASE="$(awk -F= '/^pkgrel=/{print $2}' "$ROOT_DIR/PKGBUILD")"

APP_FILES=(
    scan_view.py
    scanner.py
    generator.py
    favicon.py
    capture.py
    style.py
    style_picker.py
    "${APP_ID}.png"
    "${APP_ID}.svg"
    "${APP_ID}-symbolic.svg"
)

rm -rf "$DIST_DIR"
mkdir -p "$DIST_DIR"

WORK_DIR="$(mktemp -d -t qr-pc-pkg-XXXXXX)"
trap 'rm -rf "$WORK_DIR"' EXIT

echo "==> Building Arch Linux package (.pkg.tar.zst)..."
(
    cd "$ROOT_DIR"
    makepkg -fc
    cp -f "$ROOT_DIR/qr-pc-${VERSION}-${RELEASE}-any.pkg.tar.zst" "$DIST_DIR/"
)

echo "==> Building Debian / Ubuntu package (.deb)..."
DEB_ROOT="$WORK_DIR/deb"
install -Dm755 "$ROOT_DIR/qr_pc.py" "$DEB_ROOT/usr/share/qr-pc/qr_pc.py"
for file in "${APP_FILES[@]}"; do
    install -Dm644 "$ROOT_DIR/$file" "$DEB_ROOT/usr/share/qr-pc/$file"
done
install -Dm644 "$ROOT_DIR/${APP_ID}.desktop" "$DEB_ROOT/usr/share/applications/${APP_ID}.desktop"
install -Dm644 "$ROOT_DIR/${APP_ID}.metainfo.xml" "$DEB_ROOT/usr/share/metainfo/${APP_ID}.metainfo.xml"
install -Dm644 "$ROOT_DIR/${APP_ID}.png" "$DEB_ROOT/usr/share/icons/hicolor/128x128/apps/${APP_ID}.png"
install -Dm644 "$ROOT_DIR/${APP_ID}.svg" "$DEB_ROOT/usr/share/icons/hicolor/scalable/apps/${APP_ID}.svg"
install -Dm644 "$ROOT_DIR/${APP_ID}-symbolic.svg" "$DEB_ROOT/usr/share/icons/hicolor/symbolic/apps/${APP_ID}-symbolic.svg"
install -Dm644 "$ROOT_DIR/LICENSE" "$DEB_ROOT/usr/share/doc/qr-pc/copyright"
install -d "$DEB_ROOT/usr/bin"
ln -s ../share/qr-pc/qr_pc.py "$DEB_ROOT/usr/bin/qr-pc"

INSTALLED_KB="$(du -sk "$DEB_ROOT/usr" | awk '{print $1}')"
mkdir -p "$DEB_ROOT/DEBIAN"
cat > "$DEB_ROOT/DEBIAN/control" <<EOF
Package: qr-pc
Version: ${VERSION}-${RELEASE}
Section: utils
Priority: optional
Architecture: all
Installed-Size: ${INSTALLED_KB}
Maintainer: FPP-Labs <221811233+FPP-Labs@users.noreply.github.com>
Homepage: https://github.com/FPP-Labs/QR_PC
Depends: python3, python3-gi, python3-gi-cairo, gir1.2-gtk-4.0, gir1.2-adw-1, gir1.2-gdkpixbuf-2.0, zxing-cpp-tools | zxing-cpp
Recommends: gir1.2-xdp-1.0, gir1.2-xdpgtk4-1.0, gir1.2-gstreamer-1.0, gstreamer1.0-plugins-base, gstreamer1.0-plugins-good, grim, slurp
Description: Scan and create styled QR codes with a GNOME Libadwaita interface
 QR PC scans and generates styled QR codes locally using GTK 4, Libadwaita,
 and zxing-cpp. Supports drag-and-drop, clipboard paste, interactive screen
 capture, live webcam scanning, Wi-Fi QR codes, custom visual styles, frames,
 color themes, and website favicon or custom center logos.
EOF

dpkg-deb --root-owner-group --build "$DEB_ROOT" "$DIST_DIR/qr-pc_${VERSION}-${RELEASE}_all.deb"

echo "==> Building Fedora / openSUSE / RHEL package (.rpm)..."
RPM_TOP="$WORK_DIR/rpmbuild"
mkdir -p "$RPM_TOP"/{BUILD,RPMS,SOURCES,SPECS,SRPMS}
rpmbuild \
    --define "_topdir $RPM_TOP" \
    --define "sourcedir $ROOT_DIR" \
    --define "_binary_payload w2.zstdio" \
    -bb "$ROOT_DIR/packaging/qr-pc.spec"
cp -f "$RPM_TOP/RPMS/noarch/qr-pc-${VERSION}-${RELEASE}.noarch.rpm" "$DIST_DIR/"

echo "==> Generating SHA256SUMS..."
(
    cd "$DIST_DIR"
    sha256sum \
        "qr-pc_${VERSION}-${RELEASE}_all.deb" \
        "qr-pc-${VERSION}-${RELEASE}.noarch.rpm" \
        "qr-pc-${VERSION}-${RELEASE}-any.pkg.tar.zst" > SHA256SUMS
)

echo "==> Built packages in $DIST_DIR:"
ls -lh "$DIST_DIR"
