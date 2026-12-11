"""Draw the README "how it works" diagram: assets/flow-dark.svg and assets/flow-light.svg."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STEPS = [
    ("1", "Reads your machine", ["GPU and the VRAM already in use", "RAM, free disk, Apple Silicon"]),
    ("2", "Ranks ~2,000 models", ["UGI freedom + NatInt smarts", "Hugging Face downloads", "KV cache from the GGUF header"]),
    ("3", "Installs the best fit", ["Ollama, the best quant that fits", "the longest context left", "a real speed test"]),
    ("4", "You chat, offline", ["private browser chat", "terminal or any OpenAI-style app", "uncaged test: 20 refusal checks"]),
]
LANES = "best · smartest · writer · thinker · vision · fastest · most popular · trending"
THEMES = {
    "dark": {"bg": "#0d1117", "card": "#161b22", "line": "#30363d", "fg": "#e6edf3", "muted": "#8b949e"},
    "light": {"bg": "#ffffff", "card": "#f6f8fa", "line": "#d0d7de", "fg": "#1f2328", "muted": "#59636e"},
}
ACCENT = "#ff7a1a"
W, H, CARD_W, CARD_H, TOP = 1600, 380, 340, 205, 40


def svg(t):
    gap = (W - 80 - CARD_W * 4) / 3
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
           f'font-family="-apple-system,Segoe UI,Helvetica,Arial,sans-serif">',
           f'<rect width="{W}" height="{H}" rx="18" fill="{t["bg"]}"/>',
           f'<defs><marker id="a" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto">'
           f'<path d="M0 0L10 5L0 10z" fill="{ACCENT}"/></marker></defs>']
    for i, (n, title, lines) in enumerate(STEPS):
        x = 40 + i * (CARD_W + gap)
        out.append(f'<rect x="{x}" y="{TOP}" width="{CARD_W}" height="{CARD_H}" rx="16" fill="{t["card"]}" '
                   f'stroke="{ACCENT if i == 1 else t["line"]}" stroke-width="{2 if i == 1 else 1.5}"/>')
        out.append(f'<circle cx="{x + 44}" cy="{TOP + 48}" r="20" fill="{ACCENT}"/>'
                   f'<text x="{x + 44}" y="{TOP + 55}" text-anchor="middle" font-size="20" font-weight="700" '
                   f'fill="#111">{n}</text>')
        out.append(f'<text x="{x + 76}" y="{TOP + 56}" font-size="24" font-weight="700" fill="{t["fg"]}">{title}</text>')
        for j, line in enumerate(lines):
            out.append(f'<text x="{x + 30}" y="{TOP + 112 + j * 36}" font-size="19" fill="{t["muted"]}">'
                       f'<tspan fill="{ACCENT}">›</tspan> {line}</text>')
        if i < 3:
            ax = x + CARD_W + 8
            out.append(f'<line x1="{ax}" y1="{TOP + CARD_H / 2}" x2="{ax + gap - 16}" y2="{TOP + CARD_H / 2}" '
                       f'stroke="{ACCENT}" stroke-width="3" marker-end="url(#a)"/>')
    y = TOP + CARD_H + 60
    out.append(f'<text x="{W / 2}" y="{y}" text-anchor="middle" font-size="20" fill="{t["muted"]}">'
               f'One pick per goal, every one sized to your hardware:</text>')
    out.append(f'<text x="{W / 2}" y="{y + 38}" text-anchor="middle" font-size="22" font-weight="600" '
               f'font-family="ui-monospace,Consolas,Menlo,monospace" fill="{ACCENT}">{LANES}</text>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    for name, t in THEMES.items():
        path = os.path.join(ROOT, "assets", f"flow-{name}.svg")
        open(path, "w", encoding="utf-8", newline="\n").write(svg(t))
        print(path)
