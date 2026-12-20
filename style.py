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
"""
