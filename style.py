STYLE = """
.scan-frame {
    border-radius: 12px;
    background-color: var(--card-bg-color);
    box-shadow: 0 0 0 1px var(--card-shade-color);
    transition: box-shadow 200ms ease;
}

.scan-frame.scan-error {
    box-shadow: 0 0 0 1px color-mix(in srgb, var(--error-color) 55%, transparent);
}

.drop-overlay {
    margin: 12px;
    border-radius: 14px;
    border: 2px dashed var(--accent-bg-color);
    background-color: color-mix(in srgb, var(--accent-bg-color) 14%, var(--window-bg-color));
}

.result-scroller {
    padding: 4px 8px;
}

textview.result-textview,
textview.result-textview text {
    background-color: transparent;
    color: var(--view-fg-color);
    font-family: "Adwaita Mono", "JetBrains Mono", monospace;
    font-size: 13px;
}

textview.gen-textview,
textview.gen-textview text {
    background-color: transparent;
    color: var(--view-fg-color);
    font-size: 14px;
}

.gen-placeholder {
    color: color-mix(in srgb, var(--view-fg-color) 45%, transparent);
    font-size: 14px;
}

.qr-preview-card {
    padding: 20px;
}

.qr-stage {
    border-radius: 14px;
    margin: 8px;
    border: 1px solid rgba(0, 0, 0, 0.10);
    box-shadow: 0 3px 10px rgba(0, 0, 0, 0.12);
}

.qr-empty-box {
    border-radius: 14px;
    margin: 8px;
    border: 1px dashed var(--card-shade-color);
    padding: 18px;
}

.style-thumb {
    border-radius: 8px;
    border: 1px solid var(--card-shade-color);
    background-color: #ffffff;
}

button.style-card {
    padding: 12px 10px 10px 10px;
    border-radius: 14px;
    background-color: var(--card-bg-color);
    box-shadow: 0 0 0 1px var(--card-shade-color);
    transition: background-color 150ms ease, box-shadow 150ms ease;
}

button.style-card:hover {
    background-color: color-mix(in srgb, var(--accent-bg-color) 8%, var(--card-bg-color));
    box-shadow: 0 0 0 1px color-mix(in srgb, var(--accent-bg-color) 45%, transparent);
}

button.style-card.style-card-selected {
    background-color: color-mix(in srgb, var(--accent-bg-color) 12%, var(--card-bg-color));
    box-shadow: 0 0 0 2px var(--accent-bg-color);
}

.style-card-preview {
    border-radius: 10px;
    box-shadow: 0 1px 4px rgba(0, 0, 0, 0.14);
}

.style-card-title {
    font-size: 0.92em;
    font-weight: 600;
}
"""
