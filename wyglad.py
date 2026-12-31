# Herbaciana Przygoda: wygląd nakładki.
# Wszystko, co widać na ekranie, jest tu rysowane jako gładkie obrazki (Pillow, 4x większe i zmniejszone).
# Okno nakładki ma przezroczystość "albo tak, albo nie", dlatego każdy obrazek ma na zewnątrz
# cienką ciemną obwódkę: dzięki niej krawędzie wyglądają równo na każdym tle.

import functools
import random
import math
import os

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ART = os.path.join(HERE, "grafika")
SS = 4                                   # rysujemy 4x większe

INK = INK2 = (22, 25, 30)                # tło etykiet i okien: gładki grafit
RAISED, HOVER = (30, 34, 40), (42, 47, 55)   # przyciski i pola; zaznaczone albo pod myszą
BORDER, OFF = (52, 58, 67), (70, 77, 88)     # cienka obwódka i kreski; wyłączony przełącznik
EDGE = (5, 6, 9)                         # zewnętrzna obwódka (nigdy czysta czerń: ta jest przezroczysta)
CREAM = (244, 245, 247)
MUTED = (158, 165, 176)
GOLD = (255, 200, 110)
GOLD_LINE = (255, 184, 77)
GREEN = (92, 214, 140)
URGENT, URGENT_LINE = (255, 112, 92), (226, 70, 52)
RED = (232, 96, 74)
GREY = (96, 104, 116)
UP = (126, 208, 255)
DOWN = (255, 176, 96)
LINE = (70, 77, 88)                      # quiet: no colour at the edge (panels, stash)
SIDE = (140, 148, 160)                   # Temple: a card for the side
DANGER = (240, 66, 52)
GOOD = (116, 232, 146)                    # a good rune (more rarity, more experience)
PAPER = (232, 215, 178)
BROWN = (38, 26, 18)


# ---------- fonts and icons ----------
FILES = {"b": ("tekst-gruby.ttf", "segoeuib.ttf"), "r": ("tekst.ttf", "segoeui.ttf"), "h": ("tekst-gruby.ttf", "segoeuib.ttf")}


@functools.lru_cache(None)
def font(kind, px):
    """Our font; when the folder "grafika" is missing, the one from Windows."""
    ours, theirs = FILES[kind]
    for f in (os.path.join(ART, ours), os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", theirs)):
        try:
            return ImageFont.truetype(f, px)
        except OSError:
            pass
    return ImageFont.load_default(px)


@functools.lru_cache(None)
def icon(kind, size):
    """Currency picture, cut to its real edges, `size` px high."""
    im = Image.open(os.path.join(ART, kind + ".png")).convert("RGBA")
    box = im.getchannel("A").point(lambda v: 255 if v > 40 else 0).getbbox()
    im = im.crop(box)
    k = size / max(im.size)
    im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
    out = Image.new("RGBA", (size, size))
    out.paste(im, ((size - im.width) // 2, (size - im.height) // 2))
    return out


def width(text, kind, px):
    return font(kind, px).getlength(text)


# ---------- drawing helpers ----------
def hard(im):
    """Partly transparent pixels outside the outline are dropped, the rest becomes solid."""
    a = im.getchannel("A")
    solid = a.point(lambda v: 255 if v >= 110 else 0)
    base = Image.new("RGBA", im.size, EDGE + (255,))
    base.alpha_composite(im)
    base.putalpha(solid)
    return base


def shade(size, top, bottom):
    """Vertical colour change."""
    m = Image.linear_gradient("L").resize(size)
    return Image.composite(Image.new("RGB", size, bottom), Image.new("RGB", size, top), m)


def mix(a, b, k):
    return tuple(round(x + (y - x) * k) for x, y in zip(a, b))


def plate(w, h, line, radius, thick=1.6, tint=None, top=None, bottom=None, side=None):
    """Flat graphite label or window with a thin border. The colour `line` is only a strip: on the left of a label,
    on the top of a window. With `top` (buttons, options) there is no strip and `line` is the border."""
    accent = None if top or tuple(line) == LINE else "left" if side or side is None and h < 100 else "top"
    return _plate(w, h, tuple(line), min(radius, 9), tint and tuple(tint), tuple(bottom or top or INK), bool(top), accent).copy()


@functools.lru_cache(maxsize=160)
def _plate(w, h, line, radius, tint, body, framed, accent):
    W, H, r = w * SS, h * SS, radius * SS
    im = Image.new("RGBA", (W, H))
    d = ImageDraw.Draw(im)
    o, t = 1.3 * SS, 1.1 * SS                       # dark outline, border
    d.rounded_rectangle((0, 0, W - 1, H - 1), r, fill=EDGE + (255,))
    d.rounded_rectangle((o, o, W - 1 - o, H - 1 - o), max(1, r - o), fill=(line if framed else BORDER) + (255,))
    if tint:
        body = mix(body, tint, .22)
    d.rounded_rectangle((o + t, o + t, W - 1 - o - t, H - 1 - o - t), max(1, r - o - t), fill=body + (255,))
    if accent:
        m, z = Image.new("L", (W, H)), Image.new("L", (W, H))
        ImageDraw.Draw(m).rounded_rectangle((o, o, W - 1 - o, H - 1 - o), max(1, r - o), fill=255)
        n = max(3, min(5, (h if accent == "left" else w) * .09)) * SS + o
        ImageDraw.Draw(z).rectangle((0, 0, n, H) if accent == "left" else (0, 0, W, n), fill=255)
        im.paste(line, (0, 0), ImageChops.multiply(m, z))
    return im.resize((w, h), Image.LANCZOS)


def write(im, x, cy, text, kind, px, color):
    """Text centred vertically on cy (by the height of capital letters). Returns its right edge."""
    s, end = _text(text, kind, px)
    im.paste(color, (round(x) - 1, round(cy) - round(px)), s)
    return x + end


@functools.lru_cache(maxsize=600)
def _text(text, kind, px):
    f = font(kind, px * SS)
    w = int(f.getlength(text)) + 4 * SS
    top, bot = f.getbbox("H", anchor="ls")[1], 0
    t = Image.new("L", (w + 2 * SS, px * SS * 2))
    base = px * SS + round((bot - top) / 2)
    ImageDraw.Draw(t).text((SS, base), text, font=f, fill=255, anchor="ls")
    s = t.resize((max(1, round(t.width / SS)), max(1, round(t.height / SS))), Image.LANCZOS)
    return s, f.getlength(text) / SS


def arrow(im, x, cy, size, up, color):
    n = size * SS
    t = Image.new("L", (n, n))
    a, b = n * .12, n * .88
    p = [(n / 2, a), (b, b), (a, b)] if up else [(a, a), (b, a), (n / 2, b)]
    d = ImageDraw.Draw(t)
    d.polygon(p, fill=255)
    d.line(p + [p[0], p[1]], fill=255, width=SS, joint="curve")
    im.paste(color, (round(x), round(cy - size / 2)), t.resize((size, size), Image.LANCZOS))
    return x + size


@functools.lru_cache(None)
def skull(size, color):
    n = size * 8
    t = Image.new("L", (n, n))
    d = ImageDraw.Draw(t)
    q = lambda *v: tuple(n * k / 100 for k in v)
    d.ellipse(q(10, 4, 90, 76), fill=255)
    d.rounded_rectangle(q(27, 56, 73, 94), n * .08, fill=255)
    for x in (43, 57):
        d.line(q(x, 78, x, 96), fill=0, width=round(n * .05))
    d.ellipse(q(23, 34, 45, 58), fill=0)
    d.ellipse(q(55, 34, 77, 58), fill=0)
    d.polygon(q(50, 55, 44, 68, 56, 68), fill=0)
    out = Image.new("RGBA", (size, size), color + (0,))
    out.putalpha(t.resize((size, size), Image.LANCZOS))
    return out


def tick(size, color):
    """Check mark: a good rune."""
    n = size * 8
    t = Image.new("L", (n, n))
    d = ImageDraw.Draw(t)
    pts = [(n * x / 100, n * y / 100) for x, y in ((14, 54), (39, 79), (86, 24))]
    w = n * .17
    d.line(pts, fill=255, width=round(w), joint="curve")
    for x, y in pts:
        d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=255)
    out = Image.new("RGBA", (size, size), color + (0,))
    out.putalpha(t.resize((size, size), Image.LANCZOS))
    return out


# ---------- labels ----------
def label(parts, line=GOLD_LINE, k=1.0, tint=None, thick=1.6, h=38):
    """One label. parts: ("text"|"big"|"small", text, colour), ("icon", kind), ("up"|"down", text),
    ("sep",), ("skull"|"tick", colour), ("gap", px). k: size (1.0 at game height 1440)."""
    k = max(.72, k)
    H = round(h * k)
    pad = round(12 * k)
    size = {"big": round(23 * k), "text": round(20 * k), "small": round(17 * k), "up": round(17 * k), "down": round(17 * k)}
    font_of = {"big": "b", "text": "b", "small": "b", "up": "b", "down": "b", "thin": "r", "title": "h"}
    size["thin"], size["title"] = round(19 * k), round(19 * k)
    font_of["new"], size["new"] = "b", round(20 * k)       # green arrow and text: a newer version
    bag = round(30 * k)
    ic, gap, ar = round(27 * k), round(7 * k), round(11 * k)

    def wide(p):
        if p[0] == "icon":
            return ic
        if p[0] == "bag":
            return bag
        if p[0] in ("skull", "tick"):
            return round(23 * k)
        if p[0] == "sep":
            return round(15 * k)
        if p[0] == "gap":
            return round(p[1] * k)
        w = width(p[1], font_of[p[0]], size[p[0]])
        return w + ar + round((5 if p[0] == "new" else 3) * k) if p[0] in ("up", "down", "new") else w
    W = round(2 * pad + sum(wide(p) for p in parts) + gap * (len(parts) - 1))
    im = plate(W, H, line, round(9 * k), thick * max(.85, k), tint)
    x, cy = pad, H / 2
    for p in parts:
        t = p[0]
        if t == "icon":
            i = icon(p[1], ic)
            im.alpha_composite(i, (round(x), round(cy - ic / 2)))
        elif t == "bag":
            im.alpha_composite(icon("torebka", bag), (round(x), round(cy - bag / 2)))
        elif t in ("skull", "tick"):
            i = (skull if t == "skull" else tick)(round(23 * k), p[1])
            im.alpha_composite(i, (round(x), round(cy - i.height / 2)))
        elif t == "sep":
            c = round(x + wide(p) / 2)
            ImageDraw.Draw(im).line((c, H * .28, c, H * .7), fill=OFF + (255,), width=max(1, round(1.3 * k)))
        elif t in ("up", "down"):
            e = arrow(im, x, cy, ar, t == "up", UP if t == "up" else DOWN)
            write(im, e + round(3 * k), cy, p[1], "b", size[t], UP if t == "up" else DOWN)
        elif t == "new":
            e = arrow(im, x, cy, ar, True, GREEN)
            write(im, e + round(5 * k), cy, p[1], "b", size[t], GREEN)
        elif t != "gap":
            write(im, x, cy, p[1], font_of[t], size[t], p[2])
        x += wide(p) + gap
    return hard(im)


def _xp_ring(D, level, p, gain, lost, past, line):
    """The level in a circle; around it the experience: gold, blue for the map before, green for this one, red for what
    a death took."""
    n, k = D * SS, D / 70
    im = Image.new("RGBA", (n, n))
    d = ImageDraw.Draw(im)

    def disc(i, color):
        i = i * k * SS
        d.ellipse((i, i, n - 1 - i, n - 1 - i), fill=tuple(color) + (255,))
    disc(0, EDGE)
    disc(1.3, line)
    disc(3, (12, 14, 17))
    gain, past = (min(max(v, .025), max(p, .025)) if v > 0 else 0 for v in (gain, past))        # thinner could not be seen
    top = max(p, gain)
    past = min(past, top - gain)
    box = (4 * k * SS, 4 * k * SS, n - 1 - 4 * k * SS, n - 1 - 4 * k * SS)
    for a, b, color in ((0, top - gain - past, (240, 192, 116)), (top - gain - past, top - gain, UP), (top - gain, top, (116, 216, 136)),
                        (top, min(1, top + lost), (190, 66, 50))):
        if b - a > .002:
            d.pieslice(box, 360 * a - 90, 360 * b - 90, fill=color + (255,))
    disc(11, EDGE)
    disc(12, INK2)
    im = im.resize((D, D), Image.LANCZOS)
    px = round((27 if len(level) < 3 else 21) * k)
    write(im, D / 2 - width(level, "b", px) / 2, D / 2, level, "b", px, CREAM)
    return im


def xp_label(level, p, gain, lost, past, parts, line, k=1.0):
    """The level in a ring that fills up with experience, and the words next to it."""
    k = max(.72, k)
    D, x = round(70 * k), round(6 * k)
    im = label([("gap", 56)] + parts, line, k, h=42)
    out = Image.new("RGBA", (im.width + x, D))
    out.alpha_composite(im, (x, (D - im.height) // 2))
    out.alpha_composite(_xp_ring(D, level, p, gain, lost, past, line), (0, 0))
    return hard(out)


BURST = 14                                 # pictures of the flash after a map


def burst(im, f, k=1.0):
    """The flash when a map ends, picture f of BURST: rays behind the ring and a light that runs over the label.
    Returns (picture, margin): it grows by the margin at the top and on the sides, never at the bottom, where the bar
    of the game is."""
    k = max(.72, k)
    M, D, t = round(38 * k), im.height, (f + .5) / BURST
    out = Image.new("RGBA", ((im.width + 2 * M) * SS, (D + M) * SS))
    d, c = ImageDraw.Draw(out), ((M + D / 2) * SS, (M + D / 2) * SS)
    far = D / 2 + M * min(1, 1.9 * t)                      # the tips fly out, then the rays burn away from the inside
    near = D / 2 - 3 * k + (M + 3 * k) * max(0, (t - .35) / .65)
    for i in range(24):
        a, long = math.radians(i * 15 + 7.5), 1 if i % 2 else .62
        tip, root = D / 2 + (far - D / 2) * long, min(near, D / 2 + (far - D / 2) * long)
        if tip - root < 1.5:
            continue
        s, w = SS, math.radians(5.5 * (1 - .4 * t))
        d.polygon([(c[0] + root * s * math.cos(a - w), c[1] + root * s * math.sin(a - w)), (c[0] + tip * s * math.cos(a), c[1] + tip * s * math.sin(a)),
                   (c[0] + root * s * math.cos(a + w), c[1] + root * s * math.sin(a + w))], fill=(GOLD if i % 2 else GOOD) + (255,))
    out = hard(out.resize((im.width + 2 * M, D + M), Image.LANCZOS))
    lit = Image.new("L", im.size)                          # the light, only where the label is
    x, w = im.width * (1.5 * t - .15), 26 * k
    e = ImageDraw.Draw(lit)
    for q, v in ((1, 40), (.6, 80), (.25, 130)):
        e.polygon([(x - w * q + 14 * k, 0), (x + w * q + 14 * k, 0), (x + w * q - 14 * k, D), (x - w * q - 14 * k, D)], fill=v)
    lit = lit.filter(ImageFilter.GaussianBlur(5 * k))
    top = im.copy()
    top.paste((255, 250, 226, 255), (0, 0), ImageChops.multiply(lit, im.getchannel("A")))
    out.alpha_composite(top, (M, M))
    return out, M


def ring(w, h, color, thick, radius):
    """Empty rounded frame with a dark edge on both sides."""
    w, h = round(w), round(h)
    W, H = w * SS, h * SS
    im = Image.new("RGBA", (W, H))
    d = ImageDraw.Draw(im)
    e, t, r = 1.3 * SS, thick * SS, radius * SS
    for i, (col, off) in enumerate(((EDGE + (255,), 0), (color + (255,), e), (EDGE + (255,), e + t), ((0, 0, 0, 0), 2 * e + t))):
        d.rounded_rectangle((off, off, W - 1 - off, H - 1 - off), max(1, r - off), fill=col)
    return hard(im.resize((w, h), Image.LANCZOS))


def tray_icon(n=64):
    """The tea bag for the clock corner: wide, with big eyes, so that it is clear at 16 px too."""
    N = 512
    im = Image.new("RGBA", (N, N))
    d = ImageDraw.Draw(im)

    def q(*v):
        return [N * x / 100 for x in v]

    def bag(g, fill):
        d.polygon(q(24 - g, 100, 5 - g, 96, 5 - g, 40 - g * .4, 24 - g * .4, 15 - g, 62 + g * .4, 15 - g, 81 + g, 40 - g * .4,
                    81 + g, 96, 62, 100), fill=fill)
    d.line(q(43, 16, 50, 4, 76, 5, 84, 16), fill=(250, 244, 230), width=round(N * .045), joint="curve")
    bag(0, (92, 58, 24))
    d.polygon(q(10, 95, 10, 42, 27, 20, 59, 20, 76, 42, 76, 95), fill=(247, 226, 180))
    d.rectangle(q(10, 73, 76, 95), fill=(158, 78, 34))
    for x in (28, 58):
        d.ellipse(q(x - 15, 36, x + 15, 67), fill=(40, 26, 18))
        d.ellipse(q(x - 11.5, 39.5, x + 11.5, 63.5), fill=(255, 255, 255))
        d.ellipse(q(x - 5, 45, x + 8, 60), fill=(20, 14, 12))
    d.rounded_rectangle(q(70, 12, 99, 45), N * .04, fill=(110, 24, 16))
    d.rounded_rectangle(q(74, 16, 95, 41), N * .03, fill=(224, 68, 44))
    return im.resize((n, n), Image.LANCZOS)


# ---------- prices of rewards ----------
def _more(r):
    """What stands behind the price: ("text"|"thin"|"up"|"down", text, colour)."""
    if r["ex"] is None:
        return []
    out = []
    if r.get("unit"):
        out.append(("text", r["unit"].strip("()").replace("×", " × "), MUTED))
    if r.get("trend_txt"):
        up = r["trend"] > 0
        out.append(("up" if up else "down", f"{abs(r['trend']):.0f}%", UP if up else DOWN))
    if r["best"] and not out:
        out.append(("thin", "najlepsza", (178, 232, 190)))
    return out


def price_widths(rows, k):
    """(width of the price column, width of all tags): the same for the whole list."""
    big, px = round(25 * k), round(17 * k)
    a = max([width(r["label"], "b", big) for r in rows if r["ex"] is not None] + [44 * k])
    b, none = 0, 0
    for r in rows:
        m = _more(r)
        b = max(b, sum(width(t, "r" if q == "thin" else "b", px) + (14 * k if q in ("up", "down") else 0) for q, t, _ in m)
                + 9 * k * max(0, len(m) - 1))
        if r["ex"] is None:
            none = max(none, width(_none(r), "r", round(19 * k)))
    return a, round(max(a + (14 * k + b if b else 0), none) + 76 * k)


def _none(r):
    return "gem, brak ceny" if r["kind"] == "gem" else "brak ceny"


def price_tag(r, sizes, k=1.0, danger=False):
    """Price of one reward: currency, price and what stands behind it; green is the best, red has a bad rune."""
    first, W = sizes
    known, best = r["ex"] is not None, r["best"]
    line = DANGER if danger else GREEN if best else GOLD_LINE if known else GREY
    D, h = round(46 * k), round(38 * k)
    im = Image.new("RGBA", (W, D))
    im.alpha_composite(plate(W, h, line, round(7 * k), tint=line if best or danger else None), (0, (D - h) // 2))
    big, px, s = round(25 * k), round(17 * k), round(27 * k)
    x, cy = 14 * k, D / 2
    if not known:
        write(im, x, cy, _none(r), "r", round(19 * k), MUTED)
        return hard(im)
    if r.get("icon"):
        im.alpha_composite(icon(r["icon"], s), (round(x), round(cy - s / 2)))
    x += 34 * k
    write(im, x, cy, r["label"], "b", big, (190, 250, 208) if best else CREAM)
    x += first + 14 * k
    for kind, text, color in _more(r):
        if kind in ("up", "down"):
            x = arrow(im, x, cy, round(11 * k), kind == "up", color) + 3 * k
        x = write(im, x, cy, text, "r" if kind == "thin" else "b", px, color) + 9 * k
    return hard(im)


def rates_box(rates, W, k=1.0):
    """Market rates one under another. rates: [(kind, text, kind)]."""
    line, px, s = 31 * k, round(21 * k), round(27 * k)
    H = round(line * len(rates) + 20 * k)
    im = plate(W, H, GOLD_LINE, round(7 * k), side=True)
    num = max(width(t, "b", px) for _, t, _ in rates)
    x0 = (W - (2 * s + num + 58 * k)) / 2
    for i, (a, t, b) in enumerate(rates):
        y = 10 * k + line * (i + .5)
        x = write(im, x0, y, "1", "b", px, MUTED) + 6 * k
        im.alpha_composite(icon(a, s), (round(x), round(y - s / 2)))
        x = write(im, x + s + 8 * k, y, "=", "r", px, MUTED) + 9 * k
        write(im, x + (num - width(t, "b", px)) / 2, y, t, "b", px, GOLD)
        im.alpha_composite(icon(b, s), (round(x + num + 7 * k), round(y - s / 2)))
    return hard(im)


def stash_tag(text, kind, k):
    """Small price in a stash slot: divine on gold, exalt on navy blue; no frame, no light."""
    fam, px, ic = "b" if kind == "divine" else "r", max(12, round(17 * k)), max(10, round(15 * k))
    h = max(14, round(19 * k))
    w = round(width(text, fam, px)) + (ic + round(3 * k) if kind else 0) + round(8 * k)
    bg = (242, 200, 112) if kind == "divine" else HOVER
    shape = Image.new("L", (w * SS, h * SS))
    ImageDraw.Draw(shape).rounded_rectangle((0, 0, w * SS - 1, h * SS - 1), 2.6 * k * SS, fill=255)
    im = Image.new("RGBA", (w, h), bg + (255,))
    e = write(im, round(4 * k), h / 2, text, fam, px,
              (26, 16, 4) if kind == "divine" else (250, 246, 236) if kind else (200, 196, 188))
    if kind:
        im.alpha_composite(icon(kind, ic), (min(w - ic - 2, round(e + 2 * k)), round((h - ic) / 2)))
    im.putalpha(shape.resize((w, h), Image.LANCZOS).point(lambda v: 255 if v >= 110 else 0))
    return im


def charm_tag(n, k):
    px = max(13, round(18 * k))
    t = f"×{n}"
    w, h = round(width(t, "b", px)) + round(11 * k), max(16, round(22 * k))
    im = plate(w, h, GOLD_LINE if n else GREY, round(6 * k), top=INK)
    write(im, round(5.5 * k), h / 2, t, "b", px, GOLD if n else MUTED)
    return hard(im)


def rule(im, x0, x1, y, k):
    """Thin line across a window."""
    ImageDraw.Draw(im).line((round(x0), round(y), round(x1), round(y)), fill=BORDER + (255,), width=max(1, round(1.2 * k)))


def badge(im, cx, cy, text, px, color, fill=INK):
    """Number in a circle."""
    n = round(px * 1.75)
    b = Image.new("RGBA", (n * SS, n * SS))
    d = ImageDraw.Draw(b)
    d.ellipse((0, 0, n * SS - 1, n * SS - 1), fill=color + (255,))
    t = 2 * SS
    d.ellipse((t, t, n * SS - 1 - t, n * SS - 1 - t), fill=fill + (255,))
    im.alpha_composite(b.resize((n, n), Image.LANCZOS), (round(cx - n / 2), round(cy - n / 2)))
    write(im, cx - width(text, "b", px) / 2, cy, text, "b", px, CREAM)


def panel(title, rows, k=1.0, note=None, best=None):
    """Window with a title and rows of columns: (text, colour, "l"|"r"), ("icon", kind) or ("num", text, colour).
    best: index of the row on a green background."""
    k = max(.75, k)
    px, lh, pad = round(21 * k), round(38 * k), round(28 * k)
    ic, gap, num = round(27 * k), round(15 * k), round(29 * k)
    tpx, npx, bag = round(27 * k), round(19 * k), round(44 * k)

    def wide(c):
        return ic if c[0] == "icon" else num if c[0] == "num" else width(c[0], "b", px)
    n = max((len(r) for r in rows), default=0)
    ws = [max(wide(r[i]) for r in rows if len(r) > i) for i in range(n)]
    inner = max(sum(ws) + gap * max(0, n - 1), width(title, "h", tpx) + bag + gap, max(width(t, "r", npx) for t in note.split("\n")) if note else 0)
    W = round(inner + 2 * pad)
    head = round(76 * k)
    H = round(head + 12 * k + lh * len(rows) + (npx * (.7 + 1.35 * len(note.split("\n"))) if note else 0) + 16 * k)
    im = plate(W, H, GOLD_LINE, round(14 * k), 1.6)
    im.alpha_composite(icon("torebka", bag), (pad - round(4 * k), round(head / 2 - bag / 2)))
    write(im, pad + bag + round(8 * k), head / 2, title, "h", tpx, GOLD)
    rule(im, pad, W - pad, head, k)
    y = head + 12 * k + lh / 2
    for j, r in enumerate(rows):
        if j == best:
            z = Image.new("L", (W, H))
            ImageDraw.Draw(z).rounded_rectangle((pad - 12 * k, y - lh * .46, W - pad + 12 * k, y + lh * .46), 7 * k, fill=44)
            im.paste(GREEN, (0, 0), z)
        x = pad
        for i, c in enumerate(r):
            if c[0] == "icon":
                im.alpha_composite(icon(c[1], ic), (round(x), round(y - ic / 2)))
            elif c[0] == "num":
                badge(im, x + num / 2, y, c[1], round(17 * k), c[2])
            else:
                write(im, x + (ws[i] - width(c[0], "b", px) if c[2] == "r" else 0), y, c[0], "b", px, c[1])
            x += ws[i] + gap
        y += lh
    for j, t in enumerate(note.split("\n") if note else ()):
        write(im, pad, y + npx * (.35 + 1.35 * j), t, "r", npx, MUTED)
    return hard(im)


# ---------- rune menu ----------
@functools.lru_cache(None)
def _paper(n, seed):
    """Old parchment: uneven colour and darker corners."""
    import numpy as np
    rng = np.random.default_rng(seed)
    a = np.zeros((n, n), np.float32)
    for step, amp in ((6, 9), (14, 6), (40, 3)):
        z = Image.fromarray((rng.random((step, step)) * 255).astype(np.uint8)).resize((n, n), Image.BICUBIC)
        a += (np.asarray(z, np.float32) / 255 - .5) * 2 * amp
    y, x = np.mgrid[0:n, 0:n] / (n - 1) * 2 - 1
    a -= np.clip(np.hypot(x, y) - .62, 0, 1) * 52
    base = np.array(PAPER, np.float32)
    return Image.fromarray(np.clip(base + a[..., None] * (1, .95, .8), 0, 255).astype(np.uint8))


def smooth_rune(shape, n):
    """The 59 px rune enlarged with clean, soft edges (the original is small and grainy)."""
    big = shape.resize((n, n), Image.BICUBIC).filter(ImageFilter.GaussianBlur(n / 170))
    return big.point(lambda v: max(0, min(255, int((v - 118) * 255 / 84))))


def rune_tile(shape, size, ink, on=False, hot=False, seed=0, light=False, good=False):
    """Rune on parchment; on = marked (dark red, a good one green), hot = mouse over it."""
    n = size * SS
    r = round(size * .14) * SS
    im = Image.new("RGBA", (n, n))
    d = ImageDraw.Draw(im)
    line = (GOOD if good else (255, 122, 100)) if on else (255, 226, 160) if hot else (122, 96, 58)
    t = (2.6 if on or hot else 1.5) * SS
    d.rounded_rectangle((0, 0, n - 1, n - 1), r, fill=line + (255,))
    m = Image.new("L", (n, n))
    ImageDraw.Draw(m).rounded_rectangle((t, t, n - 1 - t, n - 1 - t), max(1, r - t), fill=255)
    if on:
        body = shade((n, n), *(((34, 128, 62), (12, 70, 34)) if good else ((166, 34, 26), (98, 14, 12))))
        ink = (232, 255, 236) if good else (255, 238, 222)
    else:
        body = _paper(n, seed % 5)
        if light:                                          # the white rune would vanish on light parchment
            body = ImageChops.multiply(body, Image.new("RGB", (n, n), (140, 130, 122)))
        if hot:
            body = Image.blend(body, Image.new("RGB", (n, n), (255, 246, 222)), .28)
    im.paste(body, (0, 0), m)
    g = smooth_rune(shape, round(n * .84))
    at = ((n - g.width) // 2,) * 2
    soft = Image.new("L", (n, n))
    soft.paste(g, (at[0], at[1] + SS))
    im.paste(((0, 24, 8) if good else (30, 0, 0)) if on else (255, 250, 235) if not light else (40, 32, 26), (0, 0),
             ImageChops.multiply(soft, m).point(lambda v: v * 5 // 12))
    im.paste(ink, at, g)
    return im.resize((size, size), Image.LANCZOS)


# rune menu: sizes at game height 1440
CELL_W, CELL_H, TILE = 96, 108, 76
RARE_INK, DARK_INK, GOLD_INK, WHITE_INK = (92, 40, 150), (35, 25, 20), (176, 116, 0), (252, 252, 255)


def menu_cell(name, shape, kind, k, on, hot, seed, good=False):
    """One rune with its name."""
    w, h, t = round(CELL_W * k), round(CELL_H * k), round(TILE * k)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ink = {"rare": RARE_INK, "gold": GOLD_INK, "white": WHITE_INK}.get(kind, DARK_INK)
    im.alpha_composite(rune_tile(shape, t, ink, on, hot, seed, kind == "white", good), ((w - t) // 2, round(6 * k)))
    if on:
        s = round(25 * k)
        r = round(29 * k)
        b = Image.new("RGBA", (r * SS, r * SS))
        d = ImageDraw.Draw(b)
        d.ellipse((0, 0, r * SS - 1, r * SS - 1), fill=(GOOD if good else (255, 122, 100)) + (255,))
        d.ellipse((SS * 1.6, SS * 1.6, r * SS - 1 - SS * 1.6, r * SS - 1 - SS * 1.6), fill=(8, 56, 26, 255) if good else (74, 10, 10, 255))
        b = b.resize((r, r), Image.LANCZOS)
        q = tick(round(s * .74), (232, 255, 236)) if good else skull(round(s * .74), (255, 236, 226))
        b.alpha_composite(q, ((r - q.width) // 2, (r - q.height) // 2))
        im.alpha_composite(b, (w - (w - t) // 2 - round(r * .72), 0))
    px = round(16 * k)
    color = (GOOD if good else (255, 150, 130)) if on else GOLD if hot else CREAM
    write(im, (w - width(name, "b", px)) / 2, (TILE + 19) * k, name, "b", px, color)
    return im


def menu_count(count, k, good=0):
    """How many runes are marked: the avoided ones and the good ones."""
    px, s = round(21 * k), round(25 * k)
    parts = []
    if count or not good:
        parts.append((f"Omijane runy: {count}" if count else "Nie omijasz żadnej runy", skull(s, (255, 122, 100)) if count else None,
                      (255, 150, 130) if count else MUTED))
    if good:
        parts.append((f"Dobre: {good}", tick(s, GOOD), GOOD))
    im = Image.new("RGBA", (round(sum(width(t, "b", px) + (s + 9 * k if i else 0) for t, i, _ in parts) + 26 * k * (len(parts) - 1)) + 4,
                            round(40 * k)), INK + (255,))
    x = 0
    for text, i, color in parts:
        if i:
            im.alpha_composite(i, (round(x), round(20 * k - s / 2)))
            x += s + 9 * k
        x = write(im, x, 20 * k, text, "b", px, color) + 26 * k
    return im


def button(text, k, main=False, hot=False):
    px, h = round(20 * k), round(42 * k)
    w = round(width(text, "b", px) + 40 * k)
    if main:
        body = (255, 206, 130) if hot else GOLD_LINE
        im, col = plate(w, h, body, round(7 * k), top=body), (26, 18, 6)
    else:
        im = plate(w, h, OFF if hot else BORDER, round(7 * k), top=HOVER if hot else RAISED)
        col = GOLD if hot else CREAM
    write(im, 20 * k, h / 2, text, "b", px, col)
    return im


# ---------- Temple ----------
def tile(k, text, main=True, dim=False):
    """Free cell to put a card on: dark amber diamond with a number (grey for the side ones).
    Smaller than the cell, so that the green light of the game stays visible around it."""
    px, k = (round(20 * k), k * .56) if dim else (round(27 * k), k * .8)
    w, h = round(132 * k), round(113 * k)
    line, fill = (GOLD_LINE, (92, 62, 24)) if main is True else (SIDE, HOVER) if not main else (main, (74, 18, 16))
    if dim:                                # a later step: small and dark, only to know what comes
        line, fill = mix((12, 15, 21), line, .62), mix((12, 15, 21), fill, .6)
    im = Image.new("RGBA", (w * SS, h * SS))
    d = ImageDraw.Draw(im)
    for o, c in ((0, EDGE), (2, line), (6, mix(fill, line, .35)), (8, fill)):
        x, y = o * k * SS * 1.3, o * k * SS * 1.12
        d.polygon([(w * SS / 2, y), (w * SS - x, h * SS / 2), (w * SS / 2, h * SS - y), (x, h * SS / 2)], fill=c + (255,))
    im = im.resize((w, h), Image.LANCZOS)
    badge(im, w / 2, h / 2, text, px, line)
    return hard(im)


def frame(k, w, h, color):
    """Empty diamond around a card or a goal."""
    w, h = round(w * k), round(h * k)
    im = Image.new("RGBA", (w * SS, h * SS))
    d = ImageDraw.Draw(im)
    for o, c in ((0, EDGE + (255,)), (1.6, color + (255,)), (6, EDGE + (255,)), (7.4, (0, 0, 0, 0))):
        x, y = o * k * SS * 1.5, o * k * SS * 1.5 * h / w
        d.polygon([(w * SS / 2, y), (w * SS - x, h * SS / 2), (w * SS / 2, h * SS - y), (x, h * SS / 2)], fill=c)
    return hard(im.resize((w, h), Image.LANCZOS))


def number(k, text, main=True, dim=False):
    n = round((38 if dim else 50) * k)
    im = Image.new("RGBA", (n, n))
    color = GOLD_LINE if main is True else main or SIDE
    badge(im, n / 2, n / 2, text, round((19 if dim else 26) * k), mix((12, 15, 21), color, .62) if dim else color)
    return hard(im)


def road(points, k):
    """Line through the points. Returns (picture, left, top)."""
    m = round(9 * k)
    x0, y0 = min(p[0] for p in points) - m, min(p[1] for p in points) - m
    w, h = round(max(p[0] for p in points) + m - x0), round(max(p[1] for p in points) + m - y0)
    im = Image.new("RGBA", (w * 2, h * 2))
    d = ImageDraw.Draw(im)
    q = [((x - x0) * 2, (y - y0) * 2) for x, y in points]
    for t, c in ((13, EDGE), (8, (255, 198, 110)), (3, (255, 236, 196))):
        d.line(q, fill=c + (255,), width=round(t * k * 2), joint="curve")
        for x, y in (q[0], q[-1]):
            r = t * k
            d.ellipse((x - r, y - r, x + r, y + r), fill=c + (255,))
    return hard(im.resize((w, h), Image.LANCZOS)), x0, y0


def pointer(a, b, k, color=GOLD_LINE):
    """Arc with an arrow from the card (a) to its cell (b). Returns (picture, left, top)."""
    side = 1 if b[0] > a[0] else -1
    b = b[0] - side * 58 * k, b[1] - 10 * k
    span = max(1.0, ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** .5)
    lift = min(230 * k, span * .2)
    pts = [(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t - lift * 4 * t * (1 - t)) for t in (n / 48 for n in range(49))]
    m = round(26 * k)
    x0, y0 = min(p[0] for p in pts) - m, min(p[1] for p in pts) - m
    w, h = round(max(p[0] for p in pts) + m - x0), round(max(p[1] for p in pts) + m - y0)
    im = Image.new("RGBA", (w * 2, h * 2))
    d = ImageDraw.Draw(im)
    q = [((x - x0) * 2, (y - y0) * 2) for x, y in pts]
    (x, y), (u, v) = q[-1], q[-4]
    q = q[:-1]
    n = max(1.0, ((x - u) ** 2 + (y - v) ** 2) ** .5)
    u, v = (x - u) / n, (y - v) / n
    for t, c in ((9, EDGE), (4.5, color)):
        d.line(q, fill=c + (255,), width=round(t * k * 2), joint="curve")
        s = (15 + (t - 4.5) * .9) * k * 2
        d.polygon([(x + u * s * .5, y + v * s * .5), (x - u * s - v * s * .75, y - v * s + u * s * .75),
                   (x - u * s + v * s * .75, y - v * s - u * s * .75)], fill=c + (255,))
    return hard(im.resize((w, h), Image.LANCZOS)), x0, y0


# ---------- settings ----------
def switch(on, k):
    w, h = round(52 * k), round(28 * k)
    z = Image.new("RGBA", (w * SS, h * SS))
    d = ImageDraw.Draw(z)
    d.rounded_rectangle((0, 0, z.width - 1, z.height - 1), z.height / 2, fill=(GREEN if on else OFF) + (255,))
    cx, r = z.width - z.height / 2 if on else z.height / 2, z.height * .37
    d.ellipse((cx - r, z.height / 2 - r, cx + r, z.height / 2 + r), fill=(255, 255, 255, 255))
    return z.resize((w, h), Image.LANCZOS)


# ---------- the window: names on the left, one page on the right ----------
WIN_W, WIN_H, NAV, LEFT, RIGHT = 1180, 740, 236, 262, 1154       # at game height 1440
RUNE_COLS = 9
SIGNS = {                                                   # small line drawings on a 24 x 24 grid
    "session": ["3,3 10,3 10,10 3,10 3,3", "14,3 21,3 21,10 14,10 14,3", "3,14 10,14 10,21 3,21 3,14", "14,14 21,14 21,21 14,21 14,14"],
    "money": ["3,4 3,20 21,20", "6,15 11,9 15,12 21,4"], "days": ["3,5 21,5 21,21 3,21 3,5", "3,10 21,10", "8,3 8,7", "16,3 16,7"],
    "ranking": ["7,3 17,3 17,9 15,13 12,14 9,13 7,9 7,3", "7,5 3,5 4,10 8,11", "17,5 21,5 20,10 16,11", "12,14 12,20", "7,21 17,21"],
    "history": ["12,3 18,5 21,12 18,19 12,21 6,19 3,12 6,5 12,3", "12,7 12,13 16,15"], "xp": ["3,13 12,4 21,13", "3,21 12,12 21,21"],
    "charms": ["12,2 15,9 22,12 15,15 12,22 9,15 2,12 9,9 12,2"], "runes": ["12,2 20,12 12,22 4,12 12,2", "12,8 12,16", "9,12 15,12"],
    "settings": ["3,6 21,6", "3,12 21,12", "3,18 21,18", "15,4 15,8", "8,10 8,14", "17,16 17,20"], "page": ["7,17 18,6", "9,6 18,6 18,15"]}


@functools.lru_cache(maxsize=200)
def sign(kind, size, color):
    im = Image.new("RGBA", (size * SS, size * SS), color + (0,))
    d, q = ImageDraw.Draw(im), size * SS / 24
    for line in SIGNS[kind]:
        d.line([tuple(float(v) * q for v in p.split(",")) for p in line.split()], fill=color + (255,), width=round(1.9 * q), joint="curve")
    return im.resize((size, size), Image.LANCZOS)


@functools.lru_cache(maxsize=4)
def scenery(w, h, r):
    """Evening over a forest: the background of the big number on the first page."""
    n, rnd = 2, random.Random(7)
    W, H = w * n, h * n
    im = Image.new("RGB", (W, H), RAISED)
    d, q = ImageDraw.Draw(im), H / 380
    for x in range(W):                                          # the sky, warmer to the right
        t = max(0.0, (x / W - .4) / .6)
        d.line((x, 0, x, H), fill=tuple(round(a + (b - a) * t) for a, b in zip(RAISED, (78, 61, 38))))
    for _ in range(60):
        x, y, s = W * (.45 + .55 * rnd.random()), H * .55 * rnd.random(), rnd.random() * 2 * q
        d.ellipse((x - s, y - s, x + s, y + s), fill=GOLD)
    cx, cy = W * .82, H * .40
    for s in (45, 68, 96):
        d.ellipse((cx - s * 2 * q, cy - s * 2 * q, cx + s * 2 * q, cy + s * 2 * q), outline=(112, 88, 54), width=2)
    d.ellipse((cx - 66 * q, cy - 66 * q, cx + 66 * q, cy + 66 * q), fill=GOLD)
    for j, col in enumerate(((58, 48, 38), (43, 38, 32), (27, 26, 26))):
        hill = [(x, H * (.60 + .14 * j) + q * (36 * math.sin(x / q / 104 + j * 2) + 16 * math.cos(x / q / 42 + j))) for x in range(0, W + 9, 8)]
        for x, y in hill:
            if j and rnd.random() > .3:
                t = q * (rnd.random() * 52 + 12) * (1.5 if j == 2 else .7)
                d.polygon([(x, y - t), (x - t * .2, y + 16 * q), (x + t * .2, y + 16 * q)], fill=col)
        d.polygon([(0, H)] + hill + [(W, H)], fill=col)
    fade = Image.new("L", (W, 1))
    fade.putdata([round(255 * max(0.0, min(1.0, 1 - (x / W - .42) / .3))) for x in range(W)])
    im.paste(RAISED, (0, 0), fade.resize((W, H)))
    mask = Image.new("L", (W, H))
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, W - 1, H - 1), r * n, fill=255)
    im.putalpha(mask)
    return im.resize((w, h), Image.LANCZOS)


def short(text, kind, px, room):
    """The text, cut with dots when there is no room for it."""
    if width(text, kind, px) <= room:
        return text
    while text and width(text + "...", kind, px) > room:
        text = text[:-1]
    return text.rstrip() + "..."


class Window:
    """The frame with the names of the pages. All places are given for game height 1440; `zones` collects what can be
    clicked: ((x0, y0, x1, y1), key, value)."""
    def __init__(self, k, sub_, nav, page, title, hot=None, update=("Sprawdź aktualizację", False)):
        """nav: [(heading,) or (page, text)]"""
        self.k, self.hot, self.zones = k, hot, []
        im = self.im = plate(self.p(WIN_W), self.p(WIN_H), GOLD_LINE, self.p(8))
        self.d = ImageDraw.Draw(im)
        self.pic(icon("torebka", self.p(44)), 22, 24)
        for y, t, px, c in ((34, "Herbaciana", 21, GOLD), (55, "Przygoda", 21, GOLD), (76, sub_, 16, MUTED)):
            self.text(74, y, t, "r" if px == 16 else "b", px, c)
        self.d.line((self.p(NAV), self.p(8), self.p(NAV), im.height - 4), fill=BORDER + (255,), width=max(1, self.p(1.2)))
        y = 122
        for key, *text in nav:
            if not text:
                self.text(28, y - 2, key, "b", 14, GREY)
                y += 32
                continue
            now, over = key == page, self.area(4, y - 19, NAV - 1, y + 19, "page", key)
            if now:
                self.d.rectangle((3, self.p(y - 19), self.p(NAV) - 1, self.p(y + 19)), fill=HOVER + (255,))
                self.d.rectangle((3, self.p(y - 19), 3 + self.p(4), self.p(y + 19)), fill=GOLD_LINE + (255,))
            col = CREAM if now else GOLD if over else (195, 200, 208)
            self.pic(sign(key, self.p(20), GOLD if now or over else MUTED), 26, y - 10)
            self.text(56, y, text[0], "b" if now else "r", 19, col)
            y += 38
        self.button(10, WIN_H - 62, update[0], "update", None, update[1])
        self.text(LEFT, 46, title, "b", 28, CREAM)
        self.button(RIGHT, WIN_H - 62, "Zamknij", "close", None, True, right=True)

    def p(self, v):
        return round(v * self.k)

    def pic(self, im, x, y):
        self.im.alpha_composite(im, (self.p(x), self.p(y)))

    def wide(self, text, kind, px):
        return width(text, kind, self.p(px)) / self.k

    def text(self, x, y, text, kind, px, color, right=False):
        """Returns where the text ends (or begins, when x is its right edge)."""
        if right:
            x -= self.wide(text, kind, px)
        end = write(self.im, x * self.k, y * self.k, text, kind, self.p(px), color) / self.k
        return x if right else end

    def area(self, x0, y0, x1, y1, key, value):
        self.zones.append((tuple(self.p(v) for v in (x0, y0, x1, y1)), key, value))
        return self.hot == (key, value)

    def button(self, x, y, text, key, value, main=False, right=False):
        b = button(text, self.k, main, self.hot == (key, value))
        x0, y0 = self.p(x) - (b.width if right else 0), self.p(y)
        self.im.alpha_composite(b, (x0, y0))
        self.zones.append(((x0, y0, x0 + b.width, y0 + b.height), key, value))
        return x0 / self.k

    def box(self, x0, y0, x1, y1, title=None, over=False):
        self.im.alpha_composite(plate(self.p(x1) - self.p(x0), self.p(y1) - self.p(y0), OFF if over else BORDER, self.p(8), top=HOVER if over else RAISED),
                                (self.p(x0), self.p(y0)))
        if title:
            self.text(x0 + 20, y0 + 28, title, "b", 21, GOLD)

    def line(self, x0, x1, y):
        rule(self.im, x0 * self.k, x1 * self.k, y * self.k, self.k)

    def divine(self, x, y, size=24):
        self.pic(icon("divine", self.p(size)), x, y - size / 2)
        return x + size

    def table(self, x0, y, x1, rows, lh=40, best=None, px=20, spread=70):
        """Rows of columns as in panel()."""
        wide = lambda c: 24 if c[0] == "icon" else 29 if c[0] == "num" else self.wide(c[0], "b", px)
        n = max((len(r) for r in rows), default=0)
        ws = [max(wide(r[i]) for r in rows if len(r) > i) for i in range(n)]
        while sum(ws) + 12 * (n - 1) > x1 - x0 and n:             # a long name gives way
            i = ws.index(max(ws))
            ws[i] -= 4
        num = bool(rows) and rows[0][0][0] == "num"                # the number stands close to its name
        pics = sum(c[0] == "icon" for c in rows[0]) if rows else 0
        gap = min(spread, (x1 - x0 - sum(ws) - 14 * num - 6 * pics) / max(1, n - 1 - num - pics))
        for j, r in enumerate(rows):
            if j == best:
                z = Image.new("L", self.im.size)
                ImageDraw.Draw(z).rounded_rectangle(tuple(self.p(v) for v in (x0 - 10, y - lh * .44, x1 + 10, y + lh * .44)), self.p(7), fill=44)
                self.im.paste(GREEN, (0, 0), z)
            x = x0
            for i, c in enumerate(r):
                if c[0] == "icon":
                    self.pic(icon(c[1], self.p(24)), x, y - 12)
                elif c[0] == "num":
                    badge(self.im, (x + 14) * self.k, y * self.k, c[1], self.p(16), c[2], RAISED)
                elif c[0]:
                    t = short(c[0], "b", self.p(px), (ws[i] + 1) * self.k)
                    self.text(x + ws[i] if c[2] == "r" else x, y, t, "b", px, c[1], right=c[2] == "r")
                near = i + 1 < len(r) and r[i + 1][0] == "icon"          # the picture of a currency stands by its number
                x += ws[i] + (6 if near else 14 if c[0] == "num" else gap)
            if j < len(rows) - 1 and j != best and j + 1 != best:
                self.line(x0, x1, y + lh / 2)
            y += lh
        return y

    def chart(self, x0, x1, low, tall, days):
        """days: [(name, number, text)], today is the last"""
        most, step = max([v for _, v, _ in days] + [.1]), (x1 - x0) / max(1, len(days))
        half = min(34, step * .36)
        for i, (name, v, text) in enumerate(days):
            now, cx = i == len(days) - 1, x0 + step * (i + .5)
            h = max(3, tall * max(0.0, v) / most)
            self.d.rounded_rectangle((self.p(cx - half), self.p(low - 26 - h), self.p(cx + half), self.p(low - 26)), self.p(4) if h > 9 else 0,
                                     fill=(GOLD_LINE if now else (107, 91, 63)) + (255,), corners=(True, True, False, False))
            for t, y, px in ((text, low - 40 - h, 17), (name, low - 8, 16)):
                kind = "b" if now else "r"
                self.text(cx - self.wide(t, kind, px) / 2, y, t, kind, px, CREAM if now else MUTED)

    def note(self, text):
        self.text(LEFT, WIN_H - 40, short(text, "r", self.p(18), 600 * self.k), "r", 18, MUTED)

    # ---------- pages ----------
    def session(self, big, facts, best, days, week, note, state, clock, tiles):
        """big: (text above, number or None, colour); facts: [(value, divine?, name)]; best: [(reward, value, day, picture)];
        tiles: [(page, text, keys)]"""
        x = self.text(RIGHT, 46, clock, "r", 18, MUTED, right=True) - 18
        w = self.wide(state[0], "b", 17) + 44
        self.box(x - w, 30, x, 62)
        self.d.ellipse(tuple(self.p(v) for v in (x - w + 14, 42, x - w + 22, 50)), fill=state[1] + (255,))
        self.text(x - w + 30, 46, state[0], "b", 17, state[1])
        self.pic(scenery(self.p(RIGHT) - self.p(LEFT), self.p(268) - self.p(80), self.p(8)), LEFT, 80)
        text, number, color = big
        if number is None:
            self.text(LEFT + 24, 150, text, "b", 23, CREAM)
        else:
            self.text(LEFT + 24, 108, text, "r", 19, MUTED)
            self.divine(self.text(LEFT + 24, 155, number, "b", 54, color) + 10, 155, 46)
        x = LEFT + 24
        for value, div, name in facts:
            e = self.text(x, 212, value, "b", 24, CREAM)
            if div:
                e = self.divine(e + 5, 212)
            x = max(e, self.text(x, 239, name, "r", 17, (182, 188, 198))) + 34
        mid, top, low = LEFT + 446, 284, 576
        for x0, x1, title, page in ((LEFT, mid - 8, "Najlepsze nagrody z ekspedycji", "ranking"), (mid + 8, RIGHT, "Ostatnie 7 dni", "days")):
            self.box(x0, top, x1, low, title)
            w = self.wide("więcej", "b", 17)
            over = self.area(x1 - w - 30, top + 10, x1 - 8, top + 46, "page", page + "+")
            self.text(x1 - 20, top + 28, "więcej", "b", 17, GOLD if over else MUTED, right=True)
        for i, (name, value, day, im) in enumerate(best[:4]):
            y = top + 78 + i * 57
            badge(self.im, (LEFT + 35) * self.k, y * self.k, str(i + 1), self.p(16), GREEN if i == 0 else GOLD_LINE, RAISED)
            self.divine(mid - 52, y)
            end = self.text(mid - 58, y, value, "b", 20, GREEN if i == 0 else CREAM, right=True)
            self.item(im, LEFT + 58, y, 32)
            x = self.text(LEFT + 100, y, short(name, "b", self.p(20), (end - LEFT - 110) * self.k), "b", 20, CREAM) + 9
            if x + self.wide(day, "r", 16) + 8 < end:
                self.text(x, y, day, "r", 16, MUTED)
            if i < min(4, len(best)) - 1:
                self.line(LEFT + 20, mid - 28, y + 28)
        if not best:
            self.text(LEFT + 20, top + 78, "Jeszcze nic w historii.", "r", 19, MUTED)
        self.divine(self.text(mid + 28 + self.wide("Ostatnie 7 dni", "b", 21) + 16, top + 28, week, "b", 21, CREAM) + 5, top + 28)
        self.chart(mid + 20, RIGHT - 12, low - 12, 150, days)
        w = (RIGHT - LEFT - 32) / 3
        for i, (page, text, keys) in enumerate(tiles):
            x = LEFT + i * (w + 16)
            over = self.area(x, 592, x + w, 656, "page", page + "+")
            self.box(x, 592, x + w, 656, over=over)
            self.pic(sign(page, self.p(22), GOLD), x + 20, 613)
            self.text(x + 56, 624, text, "b", 20, GOLD if over else CREAM)
            self.text(x + w - 18, 624, keys, "r", 16, MUTED, right=True)
        self.note(note)

    def rows(self, rows, note="", best=None, empty="", lh=40, top=80, title=None, spread=70):
        """One box with a table."""
        low = top + (54 if title else 18) + lh * max(1, len(rows)) + 14
        self.box(LEFT, top, RIGHT, low, title)
        y = top + (54 if title else 18) + lh / 2
        if rows:
            self.table(LEFT + 24, y, RIGHT - 24, rows, lh, best, spread=spread)
        else:
            self.text(LEFT + 24, y, empty, "r", 20, CREAM)
        self.note(note)
        return low

    def chip(self, text):
        """The shortcut of this page, in the corner."""
        w = self.wide(text, "b", 16) + 28
        self.box(RIGHT - w, 30, RIGHT, 62)
        self.text(RIGHT - w + 14, 46, text, "b", 16, MUTED)

    def item(self, im, x, y, size=34):
        """Picture of an item in the middle of its place; nothing when we do not have it (yet)."""
        if im:
            q = self.p(size) / max(im.size)
            im = im.resize((max(1, round(im.width * q)), max(1, round(im.height * q))), Image.LANCZOS)
            self.im.alpha_composite(im, (round((x + size / 2) * self.k - im.width / 2), round(y * self.k - im.height / 2)))

    def rewards(self, rows, note, empty, numbers=True):
        """rows: [(picture, reward, value, when)]; the values stand in one column on the right."""
        lh = 48 if numbers else 41
        self.box(LEFT, 80, RIGHT, 80 + 24 + lh * max(1, len(rows)))
        if not rows:
            self.text(LEFT + 24, 80 + 12 + lh / 2, empty, "r", 20, CREAM)
        for i, (im, name, value, when) in enumerate(rows):
            y, best = 80 + 12 + lh * (i + .5), numbers and i == 0
            x = LEFT + 22
            if numbers:
                badge(self.im, (x + 14) * self.k, y * self.k, str(i + 1), self.p(16), GREEN if best else GOLD_LINE, RAISED)
                x += 44
            self.item(im, x, y)
            self.divine(RIGHT - 46, y)
            end = self.text(RIGHT - 53, y, value, "b", 21, GREEN if best else CREAM, right=True)
            x = self.text(x + 48, y, short(name, "b", self.p(21), (end - x - 220) * self.k), "b", 21, CREAM) + 22
            self.text(x, y, when, "r", 17, MUTED)
            if i < len(rows) - 1:
                self.line(LEFT + 22, RIGHT - 22, y + lh / 2)
        self.note(note)

    def reset(self, text, ask):
        """ask: the second click does it."""
        self.button(RIGHT - 122, WIN_H - 62, "Tak, wyzeruj" if ask else text, "reset", None, ask, right=True)

    def bar(self, y, share, gain=0.0):
        """Progress of a level; gain: the green end."""
        x0, x1 = LEFT + 24, RIGHT - 24
        w = x1 - x0
        for a, b, c in ((0, 1, OFF), (0, share, GOLD_LINE), (max(0, share - gain), share, GREEN)):
            if b > a:
                self.d.rounded_rectangle((self.p(x0 + w * a), self.p(y), self.p(x0 + w * b), self.p(y + 14)), self.p(4), fill=c + (255,))

    def runes(self, names, cell, info, count):
        """cell(name, scale) draws one rune; info: (name, text, marked, good) of the one under the mouse, or None."""
        self.text(LEFT, 84, "Kliknij runy, które mam zaznaczać: złe na czerwono, dobre na zielono", "r", 19, MUTED)
        for i, n in enumerate(names):
            x, y = LEFT + 10 + i % RUNE_COLS * CELL_W, 108 + i // RUNE_COLS * CELL_H
            self.area(x, y, x + CELL_W, y + CELL_H, "rune", n)
            self.pic(cell(n), x, y)
        self.box(LEFT, 552, RIGHT, 604)
        if info:
            name, text, on, good = info
            x = self.text(LEFT + 18, 578, name, "b", 21, (GOOD if good else (255, 150, 130)) if on else GOLD) + 12
            self.text(x, 578, short(text, "r", self.p(20), (RIGHT - 18 - x) * self.k), "r", 20, CREAM)
        else:
            self.text(LEFT + 18, 578, "Najedź na runę, żeby zobaczyć, co daje potworom", "r", 20, MUTED)
        self.pic(menu_count(count[0], self.k, count[1]), LEFT, 618)
        self.button(RIGHT, 618, "Odznacz wszystkie", "rune_clear", None, right=True)

    def settings(self, groups, tab):
        """groups: [(title, [("on", key, name, info, value), ("pick", key, name, [(value, text)], value), ("key", action,
        name, keys, waiting?) or ("reset", key, text, remark, None)])], one at a time, their names above."""
        x = LEFT
        for i, (title, _) in enumerate(groups):
            w = self.wide(title, "b", 19) + 32
            over = self.area(x, 76, x + w, 114, "tab", i)
            if i == tab:
                self.im.alpha_composite(plate(self.p(w), self.p(38), BORDER, self.p(7), top=HOVER), (self.p(x), self.p(76)))
                self.d.rectangle((self.p(x + 10), self.p(111), self.p(x + w - 10), self.p(113)), fill=GOLD_LINE + (255,))
            self.text(x + 16, 95, title, "b", 19, CREAM if i == tab else GOLD if over else MUTED)
            x += w + 6
        X, R, items = LEFT + 24, RIGHT - 24, groups[tab][1]
        tall = {"on": 76, "pick": 92, "key": 49, "reset": 62}
        self.box(LEFT, 128, RIGHT, 128 + 22 + sum(tall[i[0]] for i in items))
        y = 128
        for n, (kind, key, name, info, value) in enumerate(items):
            if kind == "key":
                t, c = "naciśnij nowy skrót..." if value else info, y + 34
                w = max(150, self.wide(t, "b", 19) + 30)
                over = self.area(R - w, c - 19, R, c + 19, "key", key)
                self.im.alpha_composite(plate(self.p(w), self.p(38), GOLD_LINE if value else OFF if over else BORDER, self.p(7),
                                              top=(72, 54, 26) if value else HOVER if over else INK), (self.p(R - w), self.p(c - 19)))
                self.text(R - w / 2 - self.wide(t, "b", 19) / 2, c, t, "b", 19, GOLD if value or over else CREAM)
                self.text(X, c, name, "b", 20, CREAM)
            elif kind == "reset":
                self.button(R, y + 18, name, key, None, right=True)
                self.text(X, y + 39, info or "Kliknij skrót, żeby go zmienić.", "r", 18, GOLD if info else MUTED)
            elif kind == "on":
                over = self.area(X - 12, y + 12, R + 12, y + 84, key, not value)
                self.text(X, y + 36, name, "b", 22, CREAM)
                self.text(X, y + 61, info, "r", 18, CREAM if over else MUTED)
                self.pic(switch(value, self.k), R - 52, y + 34)
            else:
                self.text(X, y + 34, name, "b", 22, CREAM)
                q = X
                for v, text in info:
                    on, w = v == value, self.wide(text, "b", 20) + 30
                    over = self.area(q, y + 53, q + w, y + 89, key, v)
                    self.im.alpha_composite(plate(self.p(w), self.p(36), GOLD_LINE if on else OFF if over else BORDER, self.p(7),
                                                  top=(72, 54, 26) if on else HOVER if over else INK), (self.p(q), self.p(y + 53)))
                    self.text(q + 15, y + 71, text, "b", 20, GOLD if on else CREAM if over else MUTED)
                    q += w + 8
            y += tall[kind]
            if n < len(items) - 1 and kind in ("on", "pick"):
                self.line(X, R, y + 11)

    def done(self):
        return hard(self.im), self.zones
