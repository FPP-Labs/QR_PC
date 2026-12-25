pkgname=qr-pc
pkgver=1.0.3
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
    'a4d2463534844bdfd5e225c6b2a7125c6cb2a9f6b69bbbdb4372d7eb3bc93451'
    '142cfad4fa89c7165d0d93668e3b0dc3e7512190fefbb8235589639b09c1ce0f'
    'b816128fc7fa054635c0e82d4d5f439ef9edab87fd1b46dfafb0431e35c7558a'
    '9cbdd97c99aff6a03b97937ee7a5b8ca68b072fc89f68d1d8b15dab7e128fa8c'
    'a0cc133f53f0778de4430e396280b80377123771ea1a411476e4ab4d0891e375'
    '27908874ed7068f6f10bd8e045458fc1148cd4e1db006e227e532dc3c7cf86f1'
    '61dc439e8062ab4984bb610d7bd73fb45406ba8e8de8076c044d1f4950f357d3'
    '6e235625d7b7675d06da8cb135ddcc58bd06539db5b914e6e2b42e755a564769'
    '39bfc2e21a48e86ba55f094a3cab975486460f9b2020b9f10835b63ed46881f3'
    'eda8d7d44d910bb7f5ea250f1bd0189d1184d3d01adbd1a3d75e003b53e6e707'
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
