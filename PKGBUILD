pkgname=qr-pc
pkgver=1.0.0
pkgrel=1
pkgdesc='Scan and create styled QR codes with a GNOME Libadwaita interface'
arch=('any')
url='https://github.com/FPP-Labs/QR_PC'
depends=('python' 'python-gobject' 'python-cairo' 'gtk4' 'libadwaita' 'zxing-cpp>=3.1')
optdepends=(
    'libportal-gtk4: interactive screen capture via xdg-desktop-portal'
    'gstreamer: live webcam QR scanning'
    'gst-plugins-base: live webcam QR scanning'
    'gst-plugins-good: live webcam QR scanning'
    'grim: fallback Wayland screen capture'
    'slurp: fallback Wayland region selection'
)
source=(
    'qr_pc.py'
    'scan_view.py'
    'scanner.py'
    'generator.py'
    'favicon.py'
    'capture.py'
    'style.py'
    'style_picker.py'
    'qr-pc.desktop'
    'qr-pc.png'
    'qr-pc.svg'
    'qr-pc-symbolic.svg'
)
sha256sums=(
    '2e4d4b715795bcac1b1c30e8a3525d0861cafa805992ae6518ae9df30114b078'
    '142cfad4fa89c7165d0d93668e3b0dc3e7512190fefbb8235589639b09c1ce0f'
    'b816128fc7fa054635c0e82d4d5f439ef9edab87fd1b46dfafb0431e35c7558a'
    '70a0d0eb29898f8fae80287002a59a029fb87378aad91a68a0a92bb2043b847b'
    '68b75f2442d7518585ba59d962950f1208b5e421cd3ef87a139e1e7cd3107a93'
    '115bf36741f8355b83bd8e346144ea20f7c1704ca6cf0f662ae5c9d4651bd608'
    '61dc439e8062ab4984bb610d7bd73fb45406ba8e8de8076c044d1f4950f357d3'
    '108c349e89e4258d9746ee20a8acca895b5f731122cdf5348d2fb42f0a2a6f95'
    'ed51b9b230c7662db90b0af3bf519abad339b619ff0a9a780b038cd48a692852'
    'd8c37aa2acc947b530dd26eb7a962c922f47ccc1bc70afb4e155de7f9229f7fe'
    'baf179c5e47d582b6c3b2a17bacd96f7735cdd90149e33fe3b165f24b6af8905'
    '081c9fadad14eccbaf3769be1a9ce9510fdd8aecfafba640fb826a8bf9785971'
)

package() {
    install -Dm755 qr_pc.py "$pkgdir/usr/share/qr-pc/qr_pc.py"
    install -Dm644 -t "$pkgdir/usr/share/qr-pc" scan_view.py scanner.py generator.py favicon.py capture.py style.py style_picker.py qr-pc.png qr-pc.svg qr-pc-symbolic.svg
    install -Dm644 qr-pc.desktop "$pkgdir/usr/share/applications/qr-pc.desktop"
    install -Dm644 qr-pc.png "$pkgdir/usr/share/icons/hicolor/128x128/apps/qr-pc.png"
    install -Dm644 qr-pc.svg "$pkgdir/usr/share/icons/hicolor/scalable/apps/qr-pc.svg"
    install -Dm644 qr-pc-symbolic.svg "$pkgdir/usr/share/icons/hicolor/symbolic/apps/qr-pc-symbolic.svg"
    install -d "$pkgdir/usr/bin"
    ln -s ../share/qr-pc/qr_pc.py "$pkgdir/usr/bin/qr-pc"
}
