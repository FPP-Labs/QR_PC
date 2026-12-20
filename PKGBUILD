pkgname=qr-pc
pkgver=1.0.0
pkgrel=1
pkgdesc='Read QR codes from screenshots with a GNOME Libadwaita interface'
arch=('any')
url='https://github.com/FPP-Labs/QR_PC'
depends=('python' 'python-gobject' 'python-cairo' 'gtk4' 'libadwaita' 'zxing-cpp>=3.1')
source=(
    'qr_pc.py'
    'scan_view.py'
    'scanner.py'
    'style.py'
    'qr-pc.desktop'
    'qr-pc.png'
    'qr-pc.svg'
    'qr-pc-symbolic.svg'
)
sha256sums=(
    'd6ec0e01eb6b4f9646b35509d6352e03b7c225c209bf76499fd545c222bb0b02'
    '142cfad4fa89c7165d0d93668e3b0dc3e7512190fefbb8235589639b09c1ce0f'
    'ed1725c88b5c45d6c5964ca55f395ac4774e82b239dd0cddbc371b557a4b36ba'
    'fde96b431cad88545f35b502d33bcf94aebc69821f7961fdc1d8e80f009085fa'
    'cb2ee0bbcc4c3f0e105bf31725f1c9c0f18b80e1c33706b91929feb1a6c547df'
    'd8c37aa2acc947b530dd26eb7a962c922f47ccc1bc70afb4e155de7f9229f7fe'
    'baf179c5e47d582b6c3b2a17bacd96f7735cdd90149e33fe3b165f24b6af8905'
    '081c9fadad14eccbaf3769be1a9ce9510fdd8aecfafba640fb826a8bf9785971'
)

package() {
    install -Dm755 qr_pc.py "$pkgdir/usr/share/qr-pc/qr_pc.py"
    install -Dm644 -t "$pkgdir/usr/share/qr-pc" scan_view.py scanner.py style.py qr-pc.png qr-pc.svg qr-pc-symbolic.svg
    install -Dm644 qr-pc.desktop "$pkgdir/usr/share/applications/qr-pc.desktop"
    install -Dm644 qr-pc.png "$pkgdir/usr/share/icons/hicolor/128x128/apps/qr-pc.png"
    install -Dm644 qr-pc.svg "$pkgdir/usr/share/icons/hicolor/scalable/apps/qr-pc.svg"
    install -Dm644 qr-pc-symbolic.svg "$pkgdir/usr/share/icons/hicolor/symbolic/apps/qr-pc-symbolic.svg"
    install -d "$pkgdir/usr/bin"
    ln -s ../share/qr-pc/qr_pc.py "$pkgdir/usr/bin/qr-pc"
}
