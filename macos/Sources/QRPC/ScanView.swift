import AppKit
import SwiftUI
import UniformTypeIdentifiers

@MainActor
final class ScanController: ObservableObject {
    @Published private(set) var image: CGImage?
    @Published private(set) var source = ""
    @Published private(set) var results: [ScanResult] = []
    @Published var index = 0
    @Published private(set) var message: String?
    @Published private(set) var usingCamera = false
    @Published private(set) var busy = false
    @Published private(set) var copiedID: UUID?
    private var task: Task<Void, Never>?
    private var dropProgress: Progress?
    private var dropID: UUID?

    var selected: ScanResult? {
        results.indices.contains(index) ? results[index] : nil
    }

    func clear() {
        task?.cancel()
        task = nil
        dropProgress?.cancel()
        dropProgress = nil
        dropID = nil
        usingCamera = false
        busy = false
        message = nil
        copiedID = nil
        image = nil
        index = 0
        results = []
        source = ""
    }

    func openFile() {
        stopCamera()
        let panel = NSOpenPanel()
        panel.allowedContentTypes = [.image]
        panel.canChooseDirectories = false
        if panel.runModal() == .OK, let url = panel.url { open(url) }
    }

    func open(_ url: URL) {
        scan(url.lastPathComponent) { try QRScanner.image(url: url) }
    }

    func paste() {
        let board = NSPasteboard.general
        if let file = (board.readObjects(forClasses: [NSURL.self], options: [.urlReadingFileURLsOnly: true]) as? [URL])?.first {
            open(file)
        } else if let data = board.data(forType: .png) ?? board.data(forType: .tiff) {
            scan("Clipboard") { try QRScanner.image(data: data) }
        } else {
            message = "No image found on the clipboard."
        }
    }

    func receive(_ providers: [NSItemProvider]) -> Bool {
        guard let item = providers.first else { return false }
        let isFile = item.hasItemConformingToTypeIdentifier(UTType.fileURL.identifier)
        let type: UTType = isFile ? .fileURL : .image
        guard item.hasItemConformingToTypeIdentifier(type.identifier) else { return false }
        clear()
        busy = true
        let id = UUID()
        dropID = id
        dropProgress = item.loadDataRepresentation(forTypeIdentifier: type.identifier) { [weak self] data, _ in
            Task { @MainActor in
                guard let self, self.dropID == id else { return }
                self.dropProgress = nil
                self.dropID = nil
                self.busy = false
                guard let data else {
                    self.message = "Could not read the image."
                    return
                }
                if isFile, let url = URL(dataRepresentation: data, relativeTo: nil) {
                    self.open(url)
                } else {
                    self.scan("Image") { try QRScanner.image(data: data) }
                }
            }
        }
        return true
    }

    func capture() {
        scan("Screen Capture") { try await QRScanner.captureScreenRegion() }
    }

    private func scan(_ name: String, load: @escaping @Sendable () async throws -> CGImage?) {
        clear()
        source = name
        busy = true
        task = Task {
            defer { if !Task.isCancelled { busy = false } }
            do {
                try Task.checkCancellation()
                guard let snapshot = try await load() else {
                    if !Task.isCancelled { source = "" }
                    return
                }
                try Task.checkCancellation()
                image = snapshot
                let decoded = try await QRScanner.scan(snapshot)
                try Task.checkCancellation()
                results = decoded
                if decoded.isEmpty { message = "No QR code found. Try cropping closer to the code." }
            } catch {
                if !Task.isCancelled { message = error.localizedDescription }
            }
        }
    }

    func toggleCamera() {
        if usingCamera {
            stopCamera()
            return
        }
        clear()
        usingCamera = true
        source = "Live Camera"
        task = Task {
            defer { if !Task.isCancelled { usingCamera = false } }
            do {
                let camera = CameraScanner()
                defer { camera.stop() }
                for try await frame in try await camera.frames() {
                    try Task.checkCancellation()
                    image = frame.image
                    if !frame.results.isEmpty {
                        results = frame.results
                        source = "Camera Snapshot"
                    }
                }
            } catch {
                if !Task.isCancelled { message = error.localizedDescription }
            }
        }
    }

    func stopCamera() {
        if usingCamera { clear() }
    }

    func copyResult() {
        guard let selected else { return }
        let board = NSPasteboard.general
        board.clearContents()
        if board.setString(selected.text, forType: .string) { copiedID = selected.id }
    }

    func openLink() {
        guard let url = selected?.url else { return }
        if !NSWorkspace.shared.open(url) { message = "Could not open this link." }
    }
}

struct ScanView: View {
    @ObservedObject var controller: ScanController
    @State private var dropping = false
    @FocusState private var focused: Bool
    private let inputTypes: [UTType] = [.fileURL, .image]

    var body: some View {
        VStack(spacing: 16) {
            if controller.image == nil && !controller.usingCamera && !controller.busy {
                VStack(spacing: 12) {
                    Image(systemName: "qrcode.viewfinder")
                        .font(.system(size: 66, weight: .light))
                        .foregroundStyle(.tint)
                    Text("Drop an image to scan")
                        .font(.title2.bold())
                    Text("Choose a file or paste a screenshot with ⌘V. Scanning stays on your Mac.")
                        .foregroundStyle(.secondary)
                    sources.padding(.top, 12)
                    if let message = controller.message {
                        Label(message, systemImage: "exclamationmark.triangle")
                            .foregroundStyle(.orange)
                    }
                }
                .multilineTextAlignment(.center)
                .padding()
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .background(.background, in: RoundedRectangle(cornerRadius: 16))
                .overlay {
                    RoundedRectangle(cornerRadius: 16)
                        .strokeBorder(.secondary.opacity(0.35), style: StrokeStyle(lineWidth: 1.5, dash: [6, 5]))
                }
            } else {
                HStack {
                    sources
                    Spacer()
                    Button("Clear", systemImage: "xmark.circle", action: controller.clear)
                }
                HStack(spacing: 18) {
                    VStack {
                        preview
                        Text(controller.source)
                            .foregroundStyle(.secondary)
                            .lineLimit(1)
                            .truncationMode(.middle)
                    }
                    details
                        .padding(18)
                        .frame(width: 300)
                        .frame(maxHeight: .infinity)
                        .background(.background, in: RoundedRectangle(cornerRadius: 14))
                }
            }
        }
        .padding(22)
        .contentShape(Rectangle())
        .focusable()
        .focusEffectDisabled()
        .focused($focused)
        .onAppear { focused = true }
        .onPasteCommand(of: inputTypes) { _ = controller.receive($0) }
        .onDrop(of: inputTypes, isTargeted: $dropping, perform: controller.receive)
        .overlay {
            if dropping {
                RoundedRectangle(cornerRadius: 16)
                    .fill(.tint.opacity(0.1))
                    .stroke(.tint, lineWidth: 2)
                    .padding(12)
                    .allowsHitTesting(false)
            }
        }
    }

    private var sources: some View {
        HStack(spacing: 10) {
            Button("Open Image…", systemImage: "folder", action: controller.openFile)
                .buttonStyle(.borderedProminent)
            Button("Paste", systemImage: "doc.on.clipboard", action: controller.paste)
            Button("Capture", systemImage: "viewfinder", action: controller.capture)
            Button(controller.usingCamera ? "Stop Camera" : "Camera",
                   systemImage: controller.usingCamera ? "stop.fill" : "camera",
                   action: controller.toggleCamera)
        }
        .controlSize(.large)
    }

    private var preview: some View {
        ZStack {
            if let image = controller.image {
                Image(decorative: image, scale: 1)
                    .resizable()
                    .scaledToFit()
                    .overlay {
                        ForEach(controller.results.indices, id: \.self) { i in
                            let active = i == controller.index
                            let outline = DetectionOutline(points: controller.results[i].outline)
                            outline
                                .fill(active ? Color.green.opacity(0.15) : Color.clear)
                                .stroke(.black.opacity(0.5), lineWidth: 5)
                                .stroke(active ? Color.green : Color.white, lineWidth: 2.5)
                                .contentShape(outline)
                                .onTapGesture { controller.index = i }
                                .animation(.easeInOut(duration: 0.18), value: active)
                        }
                    }
                    .padding(14)
            } else {
                ProgressView()
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(.quaternary.opacity(0.5), in: RoundedRectangle(cornerRadius: 14))
    }

    private var details: some View {
        VStack(alignment: .leading, spacing: 14) {
            if controller.results.count > 1 {
                Picker("QR code", selection: $controller.index) {
                    ForEach(controller.results.indices, id: \.self) { i in
                        Text("\(i + 1) of \(controller.results.count)").tag(i)
                    }
                }
            }
            if let selected = controller.selected {
                Group {
                    if let wifi = selected.wifiInfo {
                        Label(wifi.ssid, systemImage: "wifi")
                    } else if selected.url != nil {
                        Label(selected.host, systemImage: "link")
                    } else {
                        Label("QR Code Text", systemImage: "text.alignleft")
                    }
                }
                .font(.headline)
                .lineLimit(3)
                Divider()
                ScrollView {
                    Text(verbatim: selected.text)
                        .textSelection(.enabled)
                        .frame(maxWidth: .infinity, alignment: .leading)
                }
                HStack {
                    let copied = controller.copiedID == selected.id
                    Button(copied ? "Copied" : "Copy", systemImage: copied ? "checkmark" : "doc.on.doc",
                           action: controller.copyResult)
                    if selected.url != nil {
                        Spacer()
                        Button("Open Link", systemImage: "safari", action: controller.openLink)
                            .buttonStyle(.borderedProminent)
                    }
                }
            } else if controller.usingCamera || controller.busy {
                Label(controller.usingCamera ? "Point the camera at a QR code" : "Scanning…",
                      systemImage: "qrcode.viewfinder")
                    .font(.headline)
            }
            if let message = controller.message {
                Label(message, systemImage: "exclamationmark.triangle")
                    .foregroundStyle(.orange)
            }
        }
    }
}

private struct DetectionOutline: Shape {
    let points: [CGPoint]

    func path(in rect: CGRect) -> Path {
        var path = Path()
        path.addLines(points.map { CGPoint(x: $0.x * rect.width, y: $0.y * rect.height) })
        path.closeSubpath()
        return path
    }
}
