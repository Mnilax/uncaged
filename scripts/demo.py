"""Draw real uncaged terminal output into README images: an animated GIF and still PNGs.

    FORCE_COLOR=1 python uncaged.py pick > pick.txt
    FORCE_COLOR=1 python uncaged.py top --fits --top 12 > top.txt
    python scripts/demo.py gif assets/demo.gif "uncaged pick" pick.txt "uncaged top --fits --top 12" top.txt
    python scripts/demo.py png assets/demo-top.png "uncaged top --fits --top 12" top.txt

The text is what the commands printed, colors included; nothing is edited. Needs Pillow (not needed to run uncaged).
"""
import re
import sys

from PIL import Image, ImageDraw, ImageFont

FONT_DIRS = ["C:/Windows/Fonts/", "/System/Library/Fonts/", "/usr/share/fonts/truetype/dejavu/"]
FONTS = {False: ["consola.ttf", "Menlo.ttc", "DejaVuSansMono.ttf"], True: ["consolab.ttf", "Menlo.ttc", "DejaVuSansMono-Bold.ttf"]}
SIZE, LINE, PAD, BAR = 16, 22, 22, 38
COLS, ROWS = 112, 30
BG, BAR_BG, FG, BOLD_FG = (13, 13, 16), (24, 24, 28), (205, 205, 212), (244, 244, 247)
PALETTE = {"38;5;208": (255, 138, 42), "90": (120, 120, 130), "32": (74, 222, 128), "31": (248, 113, 113)}
PROMPT = "PS C:\\Users\\you> "


def font(bold):
    for name in FONTS[bold]:
        for d in FONT_DIRS:
            try:
                return ImageFont.truetype(d + name, SIZE)
            except OSError:
                pass
    return ImageFont.load_default()


REG, BLD = font(False), font(True)
CW = REG.getlength("M")


def parse(text):
    """Lines of (text, color, bold) runs from ANSI-colored output."""
    out = []
    for raw in text.replace("\r", "").split("\n"):
        runs, color, bold = [], FG, False
        for part in re.split(r"(\x1b\[[0-9;]*m)", raw):
            m = re.fullmatch(r"\x1b\[([0-9;]*)m", part)
            if m:
                code = m.group(1)
                if code in ("0", ""):
                    color, bold = FG, False
                elif code == "1":
                    bold = True
                else:
                    color = PALETTE.get(code, color)
            elif part:
                runs.append((part, color, bold))
        out.append(runs)
    while out and not out[-1]:
        out.pop()
    while out and not out[0]:
        out.pop(0)
    return out


def clip(runs, cols=COLS):
    left, out = cols, []
    for t, c, b in runs:
        if left <= 0:
            break
        if len(t) > left:
            t = t[:left - 1] + "…"
        out.append((t, c, b))
        left -= len(t)
    return out


def frame(lines, title="uncaged"):
    w, h = int(PAD * 2 + CW * COLS), BAR + PAD * 2 + LINE * ROWS
    im = Image.new("RGB", (w, h), BG)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, w, BAR], fill=BAR_BG)
    for i, col in enumerate([(255, 95, 87), (254, 188, 46), (40, 200, 64)]):
        d.ellipse([16 + i * 22, BAR // 2 - 6, 28 + i * 22, BAR // 2 + 6], fill=col)
    d.text((w / 2, BAR / 2), title, font=REG, fill=(140, 140, 150), anchor="mm")
    y = BAR + PAD
    for runs in lines[-ROWS:]:
        x = PAD
        for t, c, b in clip(runs):
            f = BLD if b else REG
            d.text((x, y), t, font=f, fill=BOLD_FG if (b and c == FG) else c)
            x += CW * len(t)
        y += LINE
    return im


def prompt(cmd, cursor=False):
    return [(PROMPT, (120, 120, 130), False), (cmd + ("█" if cursor else ""), BOLD_FG, True)]


def scene(cmd, text, hold):
    """Frames and their durations (ms): the command typed, then the output block by block."""
    out, frames = parse(text), []
    for i in range(0, len(cmd) + 1, 2):
        frames.append(([prompt(cmd[:i], True)], 45))
    frames.append(([prompt(cmd)], 350))
    shown = [prompt(cmd)]
    block = []
    for runs in out:
        block.append(runs)
        if not runs:                       # a blank line ends a block
            shown += block
            block = []
            frames.append((list(shown), 420))
    shown += block
    frames.append((list(shown), hold))
    return frames


def gif(path, pairs):
    frames = []
    for cmd, f in pairs:
        frames += scene(cmd, open(f, encoding="utf-8").read(), 3200)
    images = [frame(lines).quantize(colors=128, method=Image.Quantize.MEDIANCUT) for lines, _ in frames]
    images[0].save(path, save_all=True, append_images=images[1:], duration=[ms for _, ms in frames],
                   loop=0, optimize=True, disposal=1)


def png(path, cmd, f):
    global ROWS
    lines = [prompt(cmd)] + parse(open(f, encoding="utf-8").read())
    ROWS = len(lines)
    frame(lines).save(path, optimize=True)


if __name__ == "__main__":
    kind, path, *rest = sys.argv[1:]
    if kind == "gif":
        gif(path, list(zip(rest[::2], rest[1::2])))
    else:
        png(path, rest[0], rest[1])
    print(path)
