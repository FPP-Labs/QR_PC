%global _python_bytecompile_errors_terminate_build 0
%global debug_package %{nil}

Name:           qr-pc
Version:        1.0.2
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
    %{sourcedir}/io.github.fpp_labs.QR_PC.png \
    %{sourcedir}/io.github.fpp_labs.QR_PC.svg \
    %{sourcedir}/io.github.fpp_labs.QR_PC-symbolic.svg
install -Dm644 %{sourcedir}/io.github.fpp_labs.QR_PC.desktop %{buildroot}%{_datadir}/applications/io.github.fpp_labs.QR_PC.desktop
install -Dm644 %{sourcedir}/io.github.fpp_labs.QR_PC.metainfo.xml %{buildroot}%{_datadir}/metainfo/io.github.fpp_labs.QR_PC.metainfo.xml
install -Dm644 %{sourcedir}/io.github.fpp_labs.QR_PC.png %{buildroot}%{_datadir}/icons/hicolor/128x128/apps/io.github.fpp_labs.QR_PC.png
install -Dm644 %{sourcedir}/io.github.fpp_labs.QR_PC.svg %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/io.github.fpp_labs.QR_PC.svg
install -Dm644 %{sourcedir}/io.github.fpp_labs.QR_PC-symbolic.svg %{buildroot}%{_datadir}/icons/hicolor/symbolic/apps/io.github.fpp_labs.QR_PC-symbolic.svg
install -Dm644 %{sourcedir}/LICENSE %{buildroot}%{_datadir}/licenses/qr-pc/LICENSE
install -d %{buildroot}%{_bindir}
ln -s ../share/qr-pc/qr_pc.py %{buildroot}%{_bindir}/qr-pc

%files
%license %{_datadir}/licenses/qr-pc/LICENSE
%{_bindir}/qr-pc
%{_datadir}/qr-pc/
%{_datadir}/applications/io.github.fpp_labs.QR_PC.desktop
%{_datadir}/metainfo/io.github.fpp_labs.QR_PC.metainfo.xml
%{_datadir}/icons/hicolor/128x128/apps/io.github.fpp_labs.QR_PC.png
%{_datadir}/icons/hicolor/scalable/apps/io.github.fpp_labs.QR_PC.svg
%{_datadir}/icons/hicolor/symbolic/apps/io.github.fpp_labs.QR_PC-symbolic.svg
