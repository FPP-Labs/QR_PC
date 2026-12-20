pkgname=qr-pc
pkgver=1.0.2
pkgrel=1
pkgdesc='Scan and create styled QR codes with a GNOME Libadwaita interface'
arch=('any')
url='https://github.com/FPP-Labs/QR_PC'
license=('MIT')
depends=('python' 'python-gobject' 'python-cairo' 'gtk4' 'libadwaita' 'zxing-cpp>=3.1')
optdepends=(
    'libportal-gtk4: interactive screen capture and sandboxed camera via xdg-desktop-portal'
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
    'io.github.fpp_labs.QR_PC.desktop'
    'io.github.fpp_labs.QR_PC.metainfo.xml'
    'io.github.fpp_labs.QR_PC.png'
    'io.github.fpp_labs.QR_PC.svg'
    'io.github.fpp_labs.QR_PC-symbolic.svg'
    'LICENSE'
)
sha256sums=(
    '16565155644b7e8985012cce868ba9fecbae14220b7ed0bc28ff5c2fd5884ba1'
    '142cfad4fa89c7165d0d93668e3b0dc3e7512190fefbb8235589639b09c1ce0f'
    'b816128fc7fa054635c0e82d4d5f439ef9edab87fd1b46dfafb0431e35c7558a'
    '70a0d0eb29898f8fae80287002a59a029fb87378aad91a68a0a92bb2043b847b'
    '68b75f2442d7518585ba59d962950f1208b5e421cd3ef87a139e1e7cd3107a93'
    'd6f391e545bf28898996254dbbcf5f1a0c57feaca86d0d538e5ef96beb67dc5e'
    '61dc439e8062ab4984bb610d7bd73fb45406ba8e8de8076c044d1f4950f357d3'
    '108c349e89e4258d9746ee20a8acca895b5f731122cdf5348d2fb42f0a2a6f95'
    '39bfc2e21a48e86ba55f094a3cab975486460f9b2020b9f10835b63ed46881f3'
    'cce089abce96b4e5114fbc87aea796e516c64592b0bae86deb6df1b05adc3353'
    'd8c37aa2acc947b530dd26eb7a962c922f47ccc1bc70afb4e155de7f9229f7fe'
    'baf179c5e47d582b6c3b2a17bacd96f7735cdd90149e33fe3b165f24b6af8905'
    '081c9fadad14eccbaf3769be1a9ce9510fdd8aecfafba640fb826a8bf9785971'
    '7d106fbe6f30c21cb0df1149cfb24f6cc606398bd6a8c6944f5b87132303f1ea'
)

package() {
    install -Dm755 qr_pc.py "$pkgdir/usr/share/qr-pc/qr_pc.py"
    install -Dm644 -t "$pkgdir/usr/share/qr-pc" \
        scan_view.py scanner.py generator.py favicon.py capture.py style.py style_picker.py \
        io.github.fpp_labs.QR_PC.png io.github.fpp_labs.QR_PC.svg io.github.fpp_labs.QR_PC-symbolic.svg
    install -Dm644 io.github.fpp_labs.QR_PC.desktop "$pkgdir/usr/share/applications/io.github.fpp_labs.QR_PC.desktop"
    install -Dm644 io.github.fpp_labs.QR_PC.metainfo.xml "$pkgdir/usr/share/metainfo/io.github.fpp_labs.QR_PC.metainfo.xml"
    install -Dm644 io.github.fpp_labs.QR_PC.png "$pkgdir/usr/share/icons/hicolor/128x128/apps/io.github.fpp_labs.QR_PC.png"
    install -Dm644 io.github.fpp_labs.QR_PC.svg "$pkgdir/usr/share/icons/hicolor/scalable/apps/io.github.fpp_labs.QR_PC.svg"
    install -Dm644 io.github.fpp_labs.QR_PC-symbolic.svg "$pkgdir/usr/share/icons/hicolor/symbolic/apps/io.github.fpp_labs.QR_PC-symbolic.svg"
    install -Dm644 LICENSE "$pkgdir/usr/share/licenses/$pkgname/LICENSE"
    install -d "$pkgdir/usr/bin"
    ln -s ../share/qr-pc/qr_pc.py "$pkgdir/usr/bin/qr-pc"
}
