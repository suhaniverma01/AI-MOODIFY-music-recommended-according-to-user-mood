"""Original poster-style artwork for albums and songs (no copyrighted assets).

make_poster() draws a square, typographic music poster with PIL: one of five graphic styles
(sunset, rings, equaliser, waves, split) in a category-based palette, a dark scrim for legibility,
and the title / artist set in a bold poster layout. Rendered at 2x and downsampled for smooth edges.
"""
import io
import math
import random
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageFilter

FONT_DIR = Path(__file__).resolve().parent / "fonts"
BOLD, REG = FONT_DIR / "DejaVuSans-Bold.ttf", FONT_DIR / "DejaVuSans.ttf"

# (bg-top, bg-bottom, accent-1, accent-2)
PALETTES = {
    "bollywood":       [("#3a0a3d", "#be185d", "#fbbf24", "#fb7185"), ("#4a044e", "#9d174d", "#fde68a", "#f472b6"), ("#7f1d1d", "#db2777", "#fcd34d", "#fdba74")],
    "k-pop":           [("#2e1065", "#c026d3", "#67e8f9", "#f9a8d4"), ("#1e1b4b", "#7c3aed", "#f0abfc", "#a5f3fc"), ("#500724", "#a855f7", "#fde047", "#f9a8d4")],
    "hindi-music":     [("#1e1b4b", "#6A2FC8", "#D1B8FF", "#FADCFE"), ("#25134D", "#838BCC", "#C7F3F6", "#FADCFE"), ("#312e81", "#9D71E8", "#F2E9FF", "#A4C6E9")],
    "indian-regional": [("#431407", "#c2410c", "#fcd34d", "#fdba74"), ("#134e4a", "#0f766e", "#fde68a", "#99f6e4"), ("#4c0519", "#b45309", "#fef08a", "#fda4af")],
    "international":   [("#0B0720", "#3b82f6", "#C7F3F6", "#A4C6E9"), ("#172554", "#0ea5e9", "#a5f3fc", "#e0e7ff"), ("#0B0720", "#6A2FC8", "#67e8f9", "#D1B8FF")],
}
DEFAULT_PAL = [("#25134D", "#6A2FC8", "#D1B8FF", "#9D71E8")]
STYLES = ["sunset", "rings", "equaliser", "waves", "split"]


def _rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _font(path, size):
    try:
        return ImageFont.truetype(str(path), size)
    except OSError:
        return ImageFont.load_default()


def _gradient(size, top, bottom):
    base = Image.new("RGB", (1, size))
    px = base.load()
    a, b = _rgb(top), _rgb(bottom)
    for y in range(size):
        t = y / (size - 1)
        px[0, y] = tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))
    return base.resize((size, size))


def _layer(size):
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    return img, ImageDraw.Draw(img)


def _sunset(S, c1, c2, rnd):
    img, d = _layer(S)
    r = int(S * 0.30); cx, cy = S // 2, int(S * 0.42)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=_rgb(c1) + (255,))
    d.ellipse([cx - int(r * .62), cy - int(r * .62), cx + int(r * .62), cy + int(r * .62)], fill=_rgb(c2) + (170,))
    gap = int(S * 0.012)
    y = cy + int(r * 0.15)
    k = 0
    while y < cy + r:                      # horizontal cut-outs through the sun
        h = gap * (1 + k * 0.7)
        d.rectangle([cx - r - 5, y, cx + r + 5, y + h], fill=(0, 0, 0, 0))
        y += int(h + gap * 3.2); k += 1
    # horizon grid
    for i in range(-6, 8):
        d.line([(S // 2 + i * S * .03, cy + r), (S // 2 + i * S * .20, S)], fill=_rgb(c2) + (110,), width=max(2, S // 400))
    return img


def _rings(S, c1, c2, rnd):
    img, d = _layer(S)
    cx, cy = (int(S * rnd.choice([.25, .75])), int(S * rnd.choice([.25, .4])))
    n = 9
    for i in range(n, 0, -1):
        r = int(S * 0.09 * i)
        col = _rgb(c1 if i % 2 else c2) + (200 if i % 2 else 150,)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=col, width=int(S * 0.022))
    d.ellipse([cx - S * .07, cy - S * .07, cx + S * .07, cy + S * .07], fill=_rgb(c1) + (255,))
    return img


def _equaliser(S, c1, c2, rnd):
    img, d = _layer(S)
    n = 15; gap = S * 0.018; w = (S * .86 - gap * (n - 1)) / n; x0 = S * .07
    base = S * .66
    for i in range(n):
        env = math.sin(math.pi * (i + .5) / n)
        h = S * (.12 + .42 * env * (.45 + .55 * rnd.random()))
        x = x0 + i * (w + gap)
        d.rounded_rectangle([x, base - h, x + w, base], radius=w / 2, fill=_rgb(c1 if i % 3 else c2) + (235,))
        d.rounded_rectangle([x, base + gap * 1.5, x + w, base + gap * 1.5 + h * .22], radius=w / 2, fill=_rgb(c1) + (70,))
    return img


def _waves(S, c1, c2, rnd):
    img, d = _layer(S)
    for i in range(7):
        amp = S * (.035 + .02 * i); ph = rnd.random() * 6.28; base = S * (.18 + i * .09)
        pts = [(x, base + amp * math.sin(x / S * (5 + i * .6) + ph)) for x in range(0, S + 8, 8)]
        pts += [(S, S), (0, S)]
        d.polygon(pts, fill=_rgb(c1 if i % 2 else c2) + (int(70 + i * 18),))
    return img


def _split(S, c1, c2, rnd):
    img, d = _layer(S)
    d.polygon([(0, 0), (S, 0), (S, S * .38), (0, S * .72)], fill=_rgb(c2) + (120,))
    r = int(S * .24); cx, cy = int(S * .66), int(S * .42)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=_rgb(c1) + (255,))
    step = int(S * .045)                                    # halftone dots
    for gx in range(int(S * .06), int(S * .5), step):
        for gy in range(int(S * .08), int(S * .56), step):
            rr = max(1, int(step * .30 * (1 - gx / (S * .5)) + 2))
            d.ellipse([gx - rr, gy - rr, gx + rr, gy + rr], fill=(255, 255, 255, 120))
    return img


_DRAW = dict(sunset=_sunset, rings=_rings, equaliser=_equaliser, waves=_waves, split=_split)


def _wrap_fit(draw, text, max_w, max_lines, start, min_size, path):
    text = text.upper()
    for size in range(start, min_size - 1, -4):
        f = _font(path, size)
        for width in range(26, 5, -1):
            lines = textwrap.wrap(text, width=width, break_long_words=False) or [text]
            if len(lines) <= max_lines and all(draw.textlength(l, font=f) <= max_w for l in lines):
                return lines, f
    f = _font(path, min_size)
    return textwrap.wrap(text, 12)[:max_lines], f


def make_poster(title, artist="", label="", category_slug="", seed=0, size=1000):
    S = size * 2
    rnd = random.Random(seed * 7919 + len(title))
    pals = PALETTES.get(category_slug, DEFAULT_PAL)
    top, bot, c1, c2 = pals[seed % len(pals)]
    style = STYLES[(seed + len(title)) % len(STYLES)]

    img = _gradient(S, top, bot).convert("RGBA")
    img = Image.alpha_composite(img, _DRAW[style](S, c1, c2, rnd))

    # dark scrim at the bottom so the type always reads
    scrim = Image.new("RGBA", (S, S), (0, 0, 0, 0)); sp = scrim.load()
    for y in range(int(S * .45), S):
        a = int(215 * ((y - S * .45) / (S * .55)) ** 1.4)
        for x in range(0, S, 1):
            sp[x, y] = (8, 4, 24, a)
    for y in range(0, int(S * .2)):                       # soft top shade for the header text
        a = int(120 * (1 - y / (S * .2)) ** 1.6)
        for x in range(0, S):
            sp[x, y] = (8, 4, 24, a)
    img = Image.alpha_composite(img, scrim)

    d = ImageDraw.Draw(img); pad = int(S * .075)
    d.text((pad, pad), "MOODIFY", font=_font(BOLD, int(S * .032)), fill=(255, 255, 255, 235))
    if label:
        lf = _font(BOLD, int(S * .026)); lw = d.textlength(label.upper(), font=lf)
        d.text((S - pad - lw, pad + 4), label.upper(), font=lf, fill=(255, 255, 255, 200))
    d.line([(pad, pad + int(S * .052)), (S - pad, pad + int(S * .052))], fill=(255, 255, 255, 90), width=max(2, S // 500))

    lines, f = _wrap_fit(d, title, S - 2 * pad, 3, int(S * .105), int(S * .05), BOLD)
    lh = int(f.size * 1.08); af = _font(REG, int(S * .036))
    y = S - pad - int(S * .045) - lh * len(lines) - int(S * .03)
    for ln in lines:
        d.text((pad, y), ln, font=f, fill=(255, 255, 255, 255)); y += lh
    d.rectangle([pad, S - pad - int(S * .05), pad + int(S * .11), S - pad - int(S * .05) + int(S * .008)], fill=_rgb(c1) + (255,))
    if artist:
        d.text((pad, S - pad - int(S * .037)), artist.upper(), font=af, fill=_rgb(c1) + (255,))

    out = img.convert("RGB").resize((size, size), Image.LANCZOS)
    buf = io.BytesIO(); out.save(buf, "PNG", optimize=True)
    return buf.getvalue()
