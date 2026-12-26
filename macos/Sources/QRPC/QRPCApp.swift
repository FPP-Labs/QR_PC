import SwiftUI
import UniformTypeIdentifiers

@main
struct QRPCApp: App {
    @State private var tab = AppTab.scan
    @State private var create = CreateController()
    @StateObject private var scan = ScanController()

    var body: some Scene {
        Window("QR PC", id: "main") {
            Group {
                switch tab {
                case .scan:
                    ScanView(controller: scan)
                        .onDisappear { scan.stopCamera() }
                case .create:
                    CreateView(model: create)
                        .onDrop(of: [.fileURL, .image], isTargeted: nil) { providers in
                            guard scan.receive(providers) else { return false }
                            tab = .scan
                            return true
                        }
                }
            }
            .frame(minWidth: 760, minHeight: 480)
            .toolbar {
                ToolbarItem(placement: .principal) {
                    Picker("Mode", selection: $tab) {
                        ForEach(AppTab.allCases) {
                            Label($0.title, systemImage: $0.systemImage).tag($0)
                        }
                    }
                    .labelsHidden()
                    .pickerStyle(.segmented)
                    .frame(width: 210)
                }
            }
            .onOpenURL { url in
                guard url.isFileURL else { return }
                tab = .scan
                scan.open(url)
            }
        }
        .defaultSize(width: 940, height: 610)
        .commands {
            CommandGroup(replacing: .newItem) {
                Button("Open Image…") {
                    tab = .scan
                    scan.openFile()
                }.keyboardShortcut("o")
            }
            CommandGroup(replacing: .saveItem) {
                Button("Save QR Code…") { create.save() }
                    .keyboardShortcut("s")
                    .disabled(tab != .create || create.result == nil)
            }
            CommandMenu("QR Code") {
                Button("Scan") { tab = .scan }.keyboardShortcut("1")
                Button("Create") { tab = .create }.keyboardShortcut("2")
                Divider()
                Button("Capture Screen Region") {
                    tab = .scan
                    scan.capture()
                }.keyboardShortcut("s", modifiers: [.command, .shift])
                Button(scan.usingCamera ? "Stop Camera" : "Start Camera") {
                    tab = .scan
                    scan.toggleCamera()
                }.keyboardShortcut("k")
                Button("Copy Result") { scan.copyResult() }
                    .keyboardShortcut("c", modifiers: [.command, .shift])
                    .disabled(tab != .scan || scan.selected == nil)
                Button("Open Link") { scan.openLink() }
                    .keyboardShortcut(.return)
                    .disabled(tab != .scan || scan.selected?.url == nil)
                Button("Clear Scan") { scan.clear() }
                    .keyboardShortcut(.escape, modifiers: [])
                    .disabled(tab != .scan)
            }
        }
    }
}
