pkgname=qr-pc
pkgver=1.0.0
pkgrel=1
pkgdesc='Scan and create QR codes with a GNOME Libadwaita interface'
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
    'capture.py'
    'style.py'
    'qr-pc.desktop'
    'qr-pc.png'
    'qr-pc.svg'
    'qr-pc-symbolic.svg'
)
sha256sums=(
    '950dee2ad9575a292988a5e825975bfbdaeadfa2bba874f1af742d08f20d80f0'
    '142cfad4fa89c7165d0d93668e3b0dc3e7512190fefbb8235589639b09c1ce0f'
    'b816128fc7fa054635c0e82d4d5f439ef9edab87fd1b46dfafb0431e35c7558a'
    '064caa5ee55ae2f571d71f39591670ecb93c917309aac7d89ec1e4bc6fe24bfa'
    '115bf36741f8355b83bd8e346144ea20f7c1704ca6cf0f662ae5c9d4651bd608'
    '82e2e27de51d9f5a37953e1e6e7302b837ec6e624031a4e58ba3370b56f8c938'
    'ed51b9b230c7662db90b0af3bf519abad339b619ff0a9a780b038cd48a692852'
    'd8c37aa2acc947b530dd26eb7a962c922f47ccc1bc70afb4e155de7f9229f7fe'
    'baf179c5e47d582b6c3b2a17bacd96f7735cdd90149e33fe3b165f24b6af8905'
    '081c9fadad14eccbaf3769be1a9ce9510fdd8aecfafba640fb826a8bf9785971'
)

package() {
    install -Dm755 qr_pc.py "$pkgdir/usr/share/qr-pc/qr_pc.py"
    install -Dm644 -t "$pkgdir/usr/share/qr-pc" scan_view.py scanner.py generator.py capture.py style.py qr-pc.png qr-pc.svg qr-pc-symbolic.svg
    install -Dm644 qr-pc.desktop "$pkgdir/usr/share/applications/qr-pc.desktop"
    install -Dm644 qr-pc.png "$pkgdir/usr/share/icons/hicolor/128x128/apps/qr-pc.png"
    install -Dm644 qr-pc.svg "$pkgdir/usr/share/icons/hicolor/scalable/apps/qr-pc.svg"
    install -Dm644 qr-pc-symbolic.svg "$pkgdir/usr/share/icons/hicolor/symbolic/apps/qr-pc-symbolic.svg"
    install -d "$pkgdir/usr/bin"
    ln -s ../share/qr-pc/qr_pc.py "$pkgdir/usr/bin/qr-pc"
}
