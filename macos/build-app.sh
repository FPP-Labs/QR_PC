#!/bin/bash
set -euo pipefail

cd "$(dirname "$0")"
swift build -c release
bin="$(swift build -c release --show-bin-path)"
app="../dist/QR PC.app"
icons=".build/AppIcon.iconset"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources" "$icons"
plutil -lint Info.plist
cp Info.plist "$app/Contents/"
install -m 755 "$bin/QRPC" "$app/Contents/MacOS/QRPC"

sips -s format png -z 1024 1024 ../io.github.fpp_labs.QR_PC.svg --out .build/AppIcon.png >/dev/null
for points in 16 32 128 256 512; do
    base="$icons/icon_${points}x${points}"
    sips -z "$points" "$points" .build/AppIcon.png --out "$base.png" >/dev/null
    pixels=$((points * 2))
    sips -z "$pixels" "$pixels" .build/AppIcon.png --out "$base@2x.png" >/dev/null
done
iconutil -c icns "$icons" -o "$app/Contents/Resources/AppIcon.icns"

codesign --force --sign - "$app"
codesign --verify --strict "$app"
ditto -c -k --keepParent "$app" "../dist/QR-PC-macOS-$(uname -m).zip"
echo "Built $app"
