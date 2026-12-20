%global _python_bytecompile_errors_terminate_build 0
%global debug_package %{nil}

Name:           qr-pc
Version:        1.0.0
Release:        1
Summary:        Scan and create styled QR codes with a GNOME Libadwaita interface
License:        MIT
URL:            https://github.com/FPP-Labs/QR_PC
BuildArch:      noarch

Requires:       python3
Requires:       python3-gobject
Requires:       python3-cairo
Requires:       gtk4
Requires:       libadwaita
Requires:       zxing-cpp

Recommends:     libportal-gtk4
Recommends:     gstreamer1
Recommends:     gstreamer1-plugins-base
Recommends:     gstreamer1-plugins-good
Recommends:     grim
Recommends:     slurp

%description
QR PC scans and generates styled QR codes using GTK 4, Libadwaita, and
zxing-cpp. It supports drag-and-drop, clipboard paste, interactive screen
capture, live webcam scanning, Wi-Fi QR codes, custom visual styles, frames,
color themes, and website favicon or custom center logos.

%install
install -Dm755 %{sourcedir}/qr_pc.py %{buildroot}%{_datadir}/qr-pc/qr_pc.py
install -Dm644 -t %{buildroot}%{_datadir}/qr-pc \
    %{sourcedir}/scan_view.py \
    %{sourcedir}/scanner.py \
    %{sourcedir}/generator.py \
    %{sourcedir}/favicon.py \
    %{sourcedir}/capture.py \
    %{sourcedir}/style.py \
    %{sourcedir}/style_picker.py \
    %{sourcedir}/qr-pc.png \
    %{sourcedir}/qr-pc.svg \
    %{sourcedir}/qr-pc-symbolic.svg
install -Dm644 %{sourcedir}/qr-pc.desktop %{buildroot}%{_datadir}/applications/qr-pc.desktop
install -Dm644 %{sourcedir}/qr-pc.png %{buildroot}%{_datadir}/icons/hicolor/128x128/apps/qr-pc.png
install -Dm644 %{sourcedir}/qr-pc.svg %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/qr-pc.svg
install -Dm644 %{sourcedir}/qr-pc-symbolic.svg %{buildroot}%{_datadir}/icons/hicolor/symbolic/apps/qr-pc-symbolic.svg
install -d %{buildroot}%{_bindir}
ln -s ../share/qr-pc/qr_pc.py %{buildroot}%{_bindir}/qr-pc

%files
%{_bindir}/qr-pc
%{_datadir}/qr-pc/
%{_datadir}/applications/qr-pc.desktop
%{_datadir}/icons/hicolor/128x128/apps/qr-pc.png
%{_datadir}/icons/hicolor/scalable/apps/qr-pc.svg
%{_datadir}/icons/hicolor/symbolic/apps/qr-pc-symbolic.svg
