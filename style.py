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

.qr-paper {
    background-color: #ffffff;
    border-radius: 14px;
    padding: 10px;
    margin: 8px;
    border: 1px solid rgba(0, 0, 0, 0.08);
    box-shadow: 0 2px 6px rgba(0, 0, 0, 0.08);
}

.qr-empty-box {
    min-width: 220px;
    min-height: 220px;
    border-radius: 14px;
    margin: 8px;
    border: 1px dashed var(--card-shade-color);
    padding: 18px;
}
"""
