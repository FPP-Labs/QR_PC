import SwiftUI

struct CreateView: View {
    @Bindable var model: CreateController
    @State private var gallery: Gallery?

    var body: some View {
        let input = model.request
        let domain = model.domain
        HStack(spacing: 0) {
            Form {
                content
                appearance
                logo
                Section {
                    Picker("Error Correction", selection: input.style.hasLogo ? .constant(.H) : $model.correction) {
                        ForEach(ErrorCorrectionLevel.allCases) { Text($0.label).tag($0) }
                    }
                    .disabled(input.style.hasLogo)
                } footer: {
                    if input.style.hasLogo { Text("Center icons require high error correction.") }
                }
            }
            .formStyle(.grouped)
            .frame(minWidth: 350, idealWidth: 400, maxWidth: 460)
            Divider()
            preview(input)
                .frame(minWidth: 350, maxWidth: .infinity, maxHeight: .infinity)
                .background(.background)
        }
        .task(id: input) { await model.update(input) }
        .task(id: domain) { await model.fetchIcon(for: domain) }
        .sheet(item: $gallery) { StyleGallery(gallery: $0, model: model) }
    }

    private var content: some View {
        Section("Content") {
            Picker("Content", selection: $model.preset) {
                ForEach(CreatePreset.allCases) { Text($0.label).tag($0) }
            }
            .labelsHidden()
            .pickerStyle(.segmented)
            if model.preset == .text {
                TextField("Enter text or a URL", text: $model.text, axis: .vertical)
                    .labelsHidden()
                    .lineLimit(3...7)
                    .textFieldStyle(.plain)
                    .autocorrectionDisabled()
            } else {
                TextField("Network Name", text: $model.ssid, prompt: Text("SSID"))
                Picker("Security", selection: $model.security) {
                    ForEach(WifiSecurity.allCases) { Text($0.label).tag($0) }
                }
                if model.security != .nopass {
                    SecureField("Password", text: $model.password)
                }
                Toggle("Hidden Network", isOn: $model.hidden)
            }
        }
    }

    private var appearance: some View {
        Section("Appearance") {
            ForEach(Gallery.allCases) { item in
                Button { gallery = item } label: {
                    HStack {
                        Image(systemName: item.symbol).frame(width: 20).foregroundStyle(Color.accentColor)
                        Text(item.rawValue)
                        Spacer()
                        Text(item.selection(model)).foregroundStyle(.secondary)
                        Image(systemName: "chevron.right").font(.caption.bold()).foregroundStyle(.tertiary)
                    }
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                if item == .frame, model.style.frameStyle.hasLabel {
                    TextField("Caption", text: $model.style.frameText)
                }
            }
            if model.themeID == "custom" {
                color("Gradient Start", $model.style.fgColor)
                color("Gradient End", $model.style.fgColor2)
                color("Corner Eyes", $model.style.eyeColor)
                color("Background", $model.style.bgColor)
            }
        }
    }

    private func color(_ title: String, _ value: Binding<String>) -> some View {
        ColorPicker(title, selection: Binding(
            get: { RGBColor(hex: value.wrappedValue).swiftUIColor },
            set: { value.wrappedValue = $0.toHexString() }
        ), supportsOpacity: false)
    }

    private var logo: some View {
        Section("Center Icon") {
            Picker("Source", selection: $model.logo) {
                ForEach(LogoMode.allCases) { Text($0.label).tag($0) }
            }
            if model.logo == .custom {
                Button(model.customLogo == nil ? "Choose Image…" : "Change Image…") { model.chooseLogo() }
            } else if model.logo == .favicon {
                if let domain = model.domain {
                    HStack {
                        Text(domain).lineLimit(1).truncationMode(.middle)
                        Spacer()
                        if case .loading = model.faviconStatus {
                            ProgressView().controlSize(.small).accessibilityLabel("Loading website icon")
                        }
                    }
                    if case .unavailable = model.faviconStatus {
                        Text("No icon found at this address.").foregroundStyle(.secondary)
                    }
                } else {
                    Text("Enter a website address in Text / URL.").foregroundStyle(.secondary)
                }
            }
            if model.logo != .none {
                Picker("Shape", selection: $model.style.logoShape) {
                    ForEach(LogoShape.allCases) { Text($0.label).tag($0) }
                }
            }
        }
    }

    private func preview(_ input: RenderRequest) -> some View {
        VStack(spacing: 16) {
            ZStack {
                if let output = model.result, let image = NSImage(data: output.png) {
                    Image(nsImage: image)
                        .resizable().interpolation(.high).scaledToFit()
                        .frame(maxWidth: 440, maxHeight: 480)
                        .shadow(color: .black.opacity(0.13), radius: 10, y: 3)
                        .accessibilityLabel("Generated QR code")
                } else if input.text.isEmpty {
                    ContentUnavailableView("QR Preview", systemImage: "qrcode", description:
                        Text(model.preset == .text ? "Enter text or a URL to create a code." : "Enter a network name to start."))
                } else if let error = model.error {
                    ContentUnavailableView("Cannot Create QR", systemImage: "exclamationmark.triangle",
                                           description: Text(error))
                } else {
                    ProgressView()
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)

            Text(model.message ?? "\(input.text.utf8.count) bytes · \(input.level.label) correction")
                .font(.callout).foregroundStyle(.secondary).multilineTextAlignment(.center)
                .lineLimit(3).textSelection(.enabled)

            VStack(spacing: 12) {
                HStack {
                    Button("Copy Image", systemImage: "doc.on.doc") { model.copyImage() }
                    Button("Test Scan", systemImage: "viewfinder") { Task { await model.testScan() } }
                        .disabled(model.testing)
                }
                HStack {
                    Picker("Format", selection: $model.format) {
                        ForEach(ExportFormat.allCases, id: \.self) { Text($0.rawValue).tag($0) }
                    }
                    .labelsHidden().pickerStyle(.segmented).frame(width: 122)
                    Button("Save…", systemImage: "square.and.arrow.down") { model.save() }
                        .buttonStyle(.borderedProminent)
                }
            }
            .controlSize(.large)
            .disabled(model.result == nil)
        }
        .padding(24)
    }
}
