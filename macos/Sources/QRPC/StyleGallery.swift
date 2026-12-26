import SwiftUI

enum Gallery: String, Identifiable, CaseIterable {
    case modules = "Module Style"
    case eyes = "Corner Eyes"
    case frame = "Frame"
    case theme = "Color Theme"

    var id: String { rawValue }
    var symbol: String {
        switch self {
        case .modules: "square.grid.3x3"
        case .eyes: "viewfinder"
        case .frame: "rectangle.inset.filled"
        case .theme: "paintpalette"
        }
    }

    @MainActor func selection(_ model: CreateController) -> String {
        switch self {
        case .modules: model.style.moduleStyle.label
        case .eyes: model.style.eyeStyle.label
        case .frame: model.style.frameStyle.label
        case .theme: ColorThemePreset.find(model.themeID).label
        }
    }
}

struct StyleGallery: View {
    let gallery: Gallery
    let model: CreateController
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        VStack(spacing: 18) {
            HStack {
                Text(gallery.rawValue).font(.title2.bold())
                Spacer()
                Button("Cancel") { dismiss() }.keyboardShortcut(.cancelAction)
            }
            LazyVGrid(columns: Array(repeating: GridItem(.fixed(132)), count: 4), spacing: 12) {
                switch gallery {
                case .modules:
                    ForEach(ModuleStyle.allCases) { option in
                        tile(option.label, modify: { $0.moduleStyle = option }) {
                            model.style.moduleStyle = option
                        }
                    }
                case .eyes:
                    ForEach(EyeStyle.allCases) { option in
                        tile(option.label, modify: { $0.eyeStyle = option }) {
                            model.style.eyeStyle = option
                        }
                    }
                case .frame:
                    ForEach(FrameStyle.allCases) { option in
                        tile(option.label, modify: { $0.frameStyle = option }) {
                            model.style.frameStyle = option
                        }
                    }
                case .theme:
                    ForEach(ColorThemePreset.all) { option in
                        tile(option.label, modify: { if option.id != "custom" { $0.applyTheme(option) } }) {
                            model.themeID = option.id
                        }
                    }
                }
            }
        }
        .padding(22)
        .frame(width: 610)
    }

    private func tile(_ title: String, modify: (inout QrStyle) -> Void,
                      select: @escaping () -> Void) -> some View {
        var style = model.style
        modify(&style)
        let selected = gallery.selection(model) == title
        return Button {
            select()
            dismiss()
        } label: {
            VStack {
                SampleCode(style: style)
                    .frame(width: 108, height: 118)
                Text(title).font(.callout).lineLimit(1)
            }
            .frame(width: 130, height: 162)
            .background(.background, in: RoundedRectangle(cornerRadius: 12))
            .overlay {
                RoundedRectangle(cornerRadius: 12)
                    .stroke(selected ? Color.accentColor : .secondary.opacity(0.2), lineWidth: selected ? 2 : 1)
            }
        }
        .buttonStyle(.plain)
        .accessibilityAddTraits(selected ? .isSelected : [])
    }
}

private struct SampleCode: View {
    let style: QrStyle
    @State private var image: NSImage?

    var body: some View {
        Group {
            if let image {
                Image(nsImage: image).resizable().interpolation(.high).scaledToFit()
            } else {
                ProgressView().controlSize(.small)
            }
        }
        .task(id: style) {
            let input = RenderRequest(text: qrPreviewURL, level: .M, style: style)
            if let output = try? await input.render(size: 288), !Task.isCancelled {
                image = NSImage(data: output.png)
            }
        }
    }
}
