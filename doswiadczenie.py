# Herbaciana Przygoda: pasek doświadczenia.
# Procent czytamy z paska na dole ekranu, poziom z dziennika gry (Client.txt). Z dziennika bierzemy tu tylko
# wiersze o awansie, śmierci i o tym, że ktoś dołączył do obszaru (po tym poznajemy, które postacie są cudze).
# Nazwę obszaru podaje licznik zarobku: z niej wiemy, kiedy kończy się mapa.

import difflib
import json
import math
import os
import re
import threading
import time

import numpy as np

from zarobek import resting

# all the experience needed for a level: TOTAL[94] is what a character has at the start of level 94
TOTAL = [0, 0, 525, 1760, 3781, 7184, 12186, 19324, 29377, 43181, 61693, 85990, 117506, 157384, 207736, 269997, 346462,
         439268, 551295, 685171, 843709, 1030734, 1249629, 1504995, 1800847, 2142652, 2535122, 2984677, 3496798, 4080655,
         4742836, 5490247, 6334393, 7283446, 8348398, 9541110, 10874351, 12361842, 14018289, 15859432, 17905634, 20171471,
         22679999, 25456123, 28517857, 31897771, 35621447, 39721017, 44225461, 49176560, 54607467, 60565335, 67094245,
         74247659, 82075627, 90631041, 99984974, 110197515, 121340161, 133497202, 146749362, 161191120, 176922628,
         194049893, 212684946, 232956711, 255001620, 278952403, 304972236, 333233648, 363906163, 397194041, 433312945,
         472476370, 514937180, 560961898, 610815862, 664824416, 723298169, 786612664, 855129128, 929261318, 1009443795,
         1096169525, 1189918242, 1291270350, 1400795257, 1519130326, 1646943474, 1784977296, 1934009687, 2094900291,
         2268549086, 2455921256, 2658074992, 2876116901, 3111280300, 3364828162, 3638186694, 3932818530, 4250334444]
BREAK = 3600            # seconds without the game after which a new session starts
WINDOW = 1200           # the pace: the last 20 minutes on maps (no hideout, no town, no AFK)
WARM = 120              # and at least that much of it
STILL = 150             # seconds without any experience that mean he stands: they are taken back (less when the pace is known)
FRESH = 600             # and after which the pace is counted from the beginning
PAUSE = 60              # seconds without experience that end the green part: the next one is another map
FLASH, HURT = 10, 30    # seconds: "Nowy poziom!", the red frame after a death
NOW, SOON = 300, 60     # the pace now: the last 5 minutes on maps, shown after a minute
QUIET = 180             # seconds without experience, also in a hideout, after which the pace now starts again
MAPS, FEW = 10, 3       # the average map: from so many last ones, and shown when there are at least so many
BOOM = 7                # seconds of the words about the map that has just ended


def need(level):
    """Experience between this level and the next one; None when there is none, or the level is not known."""
    return TOTAL[level + 1] - TOTAL[level] if level and 0 < level < 100 else None


def million(x):
    """41M, 1,3M, 850k"""
    if x >= 9.95e6:
        return f"{x / 1e6:.0f}M"
    if x >= 1e6:
        return f"{x / 1e6:.1f}M".replace(".", ",").replace(",0M", "M")
    return f"{x / 1e3:.0f}k" if x >= 1000 else f"{x:.0f}"


# ---------- the bar at the bottom of the screen ----------
class Bar:
    """Reads how full the bar is. It has 19 marks, one every 5%; they tell where it is and whether it can be seen."""
    HEIGHT, HALF = 34, 560                       # the strip to look at, in pixels of a screen 1440 high

    def __init__(self):
        self.step, self.mid, self.width = None, None, 0
        self.pad = False                         # the wide bar of the controller layout

    def area(self, rect):
        k = (rect[3] - rect[1]) / 1440
        c, w, h = (rect[0] + rect[2]) / 2, round(self.HALF * k), round(self.HEIGHT * k)
        return {"left": round(c) - w, "top": rect[3] - h, "width": 2 * w, "height": h}

    def marks(self, light, step, mid):
        i = np.arange(-9, 10)
        on = light[np.round(mid + i * step).astype(int)]
        off = light[np.round(mid + (np.arange(-9, 9) + .5) * step).astype(int)]
        return on.mean() - off.mean(), (on > off.mean() + 3).mean()

    def read_pad(self, a):
        """Played with a controller: 11 marks, 12 equal parts, and the bar is wider."""
        n, best = np.arange(-5, 6), None
        for dy in (0, -1, 1, -2, 2):
            light = a[13 + dy:17 + dy].mean((0, 2))
            for step in np.arange(75.5, 77.3, .25):
                for mid in range(self.HALF - 3, self.HALF + 9):
                    x = mid + n * step
                    on = np.max([light[np.round(x + d).astype(int)] for d in (-2, 0, 2)], 0)
                    off = light[np.round(mid + (np.arange(-6, 6) + .5) * step).astype(int)]
                    s = on.mean() - off.mean(), (on > off.mean() + 3).mean()
                    if best is None or s > best[0]:
                        best = s, step, mid, dy
        (score, share), step, mid, dy = best
        if score < 14 or share < .9:
            return None
        x0, x1 = round(mid - 6 * step), round(mid + 6 * step)
        row = a[20 + dy:24 + dy, x0:x1 + 1].mean(0)
        lit = (row[:, 0] - row[:, 2] > 32) & (row[:, 0] > 95) & (row[:, 0] > row[:, 1])
        end = 0
        for x in np.flatnonzero(lit):
            if x - end > 14:
                break
            end = x + 1
        if end > 12 and lit[:end].mean() < .75 or end < len(row) - 5 and (row[end + 3:].max(1) < 110).mean() < .75:
            return None                          # something lies over it
        p = end / len(row)
        return 1.0 if p > .995 else float(p)

    def read(self, img):
        """img: RGB strip from area(). 0.0 - 1.0, or None when the bar is not on the screen."""
        import cv2
        if img.shape[1] != self.width:
            self.step, self.mid, self.width = None, None, img.shape[1]
        a = cv2.resize(img, (2 * self.HALF, self.HEIGHT), interpolation=cv2.INTER_LINEAR).astype(np.float32)
        p = self.read_pad(a)
        self.pad = p is not None
        if self.pad:
            return p
        best = None
        for dy in (0, -1, 1, -2, 2):             # a window with a frame, a screen of another height
            light = a[13 + dy:17 + dy].mean((0, 2))
            for step in (np.arange(34, 56, .25) if self.step is None else (self.step,)):
                for mid in (range(self.HALF - 16, self.HALF + 17) if self.step is None else (self.mid - 1, self.mid, self.mid + 1)):
                    s = self.marks(light, step, mid)
                    if best is None or s[0] > best[0][0]:
                        best = s, step, mid, dy
            if self.step is not None and best[0][0] > 9 and best[0][1] > .8:
                break
        (score, share), step, mid, dy = best
        if score < 7 or share < .8:
            return None
        self.step, self.mid = step, mid if self.mid is None else self.mid
        half = 9.9 * step
        x0, x1 = round(mid - half), round(mid + half)
        row = a[20 + dy:24 + dy, max(0, x0):x1 + 1].mean(0)
        lit = (row[:, 0] - row[:, 2] > 32) & (row[:, 0] > 95) & (row[:, 0] > row[:, 1])
        dark = row.max(1) < 95
        xs = np.flatnonzero(lit)
        if not len(xs):
            return 0.0 if dark.mean() > .8 else None
        end, gap = 0, max(9, .22 * step)
        for x in xs:                             # a mark covers a few pixels of it
            if x - end > gap:
                break
            end = x + 1
        if end > 12 and lit[:end].mean() < .75 or end < len(row) - 5 and dark[end + 3:].mean() < .75:
            return None                          # something lies over it
        p = end / len(row)
        return 1.0 if p > .999 else float(p)


# ---------- the window of the character (C) ----------
TITLE = ("iVBORw0KGgoAAAANSUhEUgAAAFgAAAAPCAAAAABFdVenAAAE/klEQVQ4EQXBCVAVZQAA4P33Pt6yz7fQA0HIC02tUSadSk0nFMOmZ41G02gOoi"
         "E6mAd4khgEaRpqHoPjMSXNlKbicKgzeYE6ZmNFKDoMStxyPN+1b98e/159H7jkMKRDUxIhxUVZQxT9MRAldRUHFIG5/HTAsqaYiSA4bFs8JHjF"
         "C4NsWCQGCfDYLTBBm1FHvFBEoxQPHC0iajhk5agIdQK0qcla+x/3xWFhYvJMytOLGOLLcZpljw6jKulQZMQiGNPiJBIKfiAw1gsWw0ZI3BswYp"
         "SUPBKFbpNKeUrSMYvEACJ7Q1iCPmATOBjBY8d/2jEzBWveOvpoIqoDGydjLtpRCUvVRCEW5qELNWWMQ/0MFqZR2iJewtEhhUMp1Iholi1jGCog"
         "EdQW7T4BJOCG9YI0whiI6nUltUkOxwafHM2T0LTXLfm+xmeIuEwMds0HEU5vQgAiTOMQAE3aCfw3A4e6gwy1dKCvpE5ui7hjKAVhmt9QHQWf0m"
         "0CPClF4UIm6IWZuYWIQ+gEVbd4Y1O9VwfdHxd+QZM6+O1YA8ljxtDiOblHHh2fLfvjWHC75OfxCKKV+1dkDLdUrukb63lYV8zfXfTOGn3789ad"
         "HZ9vfqOM2z8x3ANCV1c8TLWYiJzA2ubOm3d4FOmZW7waMmh07a3dOV4SGVi4bGvPp5mVWEjHqdLawiIH399ZpUA3bMCnv9r2eO/5eIS016JVLD"
         "Dubzo0q33Vj+IoFQxVHAtCnTMISOugtOkGj4P+2ZvzdZK6e0psrRWxUPhDX2nE59tmqDjZU5xxsSGpd/nBDNO2TdqKUMNNh+tTXppx67UjjEL/"
         "m/dDljr95Gu6A0Lrzv0zBlIaQRjQLqtbwhC2UVNS6IxwO6ZPXVEzH6qh7A92Pjh5YFSMJ7FDes7SopyruxtTFZuI0TrimI376kWcUlcNzusbte"
         "vvgu8WXf6zklBoEDxcXjOfkiiEQSTXrjsNXqD0Z2/JR7Su3Hng5pvVmO5fglBdRQUWi4LAZ5PEZu7XG0U1M3UHsVlVJvFr5VddBmvmI6eC17Nb"
         "C9K1/lPTLCEIuh59NPesieIya9muPbevuADWl1WYB+kTA18xFysupCtDy7NKLn//zbs4wv1+6SjXnFc1OSezPIZGeQCgGW2uqk0xiOBG5IwK/H"
         "LOt/OONVULhgd0BnKfVvowhY0gpwsP3av1cEbf+xtWtsdt2D4NhPMydofU3Kxiq7a6YgGpbfhkoSPlk9XnDm7xMTrd0u2zwfXy+uQQlL62DpM9"
         "+lBxhW943/PjqSp4JodWDxasi5ho45UDR+5WT7Lct7ZkbYpdayh7y1Sqz38590XJ1LKEwJnGdQuaTu+bBZize9Yve1wFFqQ9CeRNsM3q83vnuA"
         "Pd2/p8SY/W3juxMjveLn9WOg481RX8l+vqWFIKLlwaQrl4Ka3VEAgGC7jGBfU2I25MSKUSPCbS7092S0DEkWCE9ihWh417GQKhpW7OHmMjg3qU"
         "lVyeQZX08HHmX8G3wQVX+2zIBvoRVkjgO3res6V7KRymGvpkwAShjVks6bC2Q2I80J2wrVJxrBZTXZLbdIgIpIBFcEOsKmCGAqFJ44CgBzyKhS"
         "WDE1hXopvkB6N48gz5gTCl91q8miLKEU3EBG5EZtJR0+Q9mok5mEFEZRu6CD3RpdjAAZ1JLjroinWEJ4T1eERKHwaYNr6FSooPWaDzf0F/jiuU"
         "GBvYAAAAAElFTkSuQmCC")
NUMBERS = ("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")      # 0-9, each 14 x 20


LVL = "iVBORw0KGgoAAAANSUhEUgAAAC0AAAAeCAAAAACdn8hFAAAEjklEQVQ4ER3B20+TZxgA8Od53+/wfi1s5dCWysnjls0lZsFlDl2lpS2H6mK8MMYlXuxiu9vV/oDdLrvaxZJlFzuYaZYdAgIBGSMgTMQ6GYoyRQoq07oMpVBK+x3e95n6+yESMs5AKgDQGQEwhBcIgUhKkKw22BC2by2WERCeQ2QcAQwEACIEAgBCQCQCB3ZG91XameH7DBABdV1DUAAEz3kELxAAYww0dK3OqAXLvVcZoCb1lr2BrYXsFpQdhQCkCDkgEQEgAOcKG5JRttI7zghNx/fhW2T/PbBsuh4BACnUNCSlFLyASNWJtL7SP4ES/a750dvgLZ+5bUhAAFDEdROllIoIEICQtsVj1oOBy1xiwObdsbrynbOLho0IAARo+Jl0XakACACQ1cXiFUt9GQFYVcLu9nBp8exdw0N4hoDrFpeu7RLCM8RYXSzpX/j1WqWOVSXoSoXLS99mTSURJQlL50XGHccFAp8Ax3G3pWJW9pc/qw2s3qJ0MlJa+iZruohS27m3lm/NPJaeIz2z6bX6f2ZW7UgyYS71XHnJwEARjiQixZvnVgyPkRQtx3arwuWJR7ysyoHD7Tuu/pz1QvEuI9ubMTUUNu9ONKxP9awK5SFS4HirD3I/zfpLquw7cKJxunfeC8W6zKWeqzpDLo10e8P6xf7/fJ7UwNHruqPknZkMlCSVwp/uHu6/54bjKbHUk9EBueTpZHN+bPBfQRKBmNNybBf7fSJfVrZo+YD3jBecmmRazPf9hQp1l6VTzRujF3ImEgFnTlPHQWNu7A6pJ/Wn3nzYe025Nckua3ZwjgCFracTjfnxoZwARIYcAwcSgbujtzQv/8rJyNTII0mheMK6MTCncaza4t3x+vzFoZwAYBrnZunV92sLk39IVxxo519N+yQE21LWjf6buoGNBac7GXk6OZSzSKKua2ap/vhuM3Mhb9fF92d/uFuh6OXYEet6301h4Z6yOhRtyE8MPhZAwDgX0re/I3J9JGvv667quVTkRIH2tH57eN5k2Az6/ne2r48PPhYAqEgI2Ap/vOvBlZGto10rXy8LIKpp79Syo/O6h0EwW99tXrs4lBNAKLGS05r1yRt040vt9OtjvQWTEdXEO82F4TldYRWJQ4eb1iaHchah4oYm1bp1orX+1he7Tq5/d49pHlBNvEMsDF43JFZ7Rltb49Op4ZxF+iarUmUpIXwqupwJ75k9t6mTZKom1uFb6JuxCKs8Ld7WuDZ6vgAA/n2hqYKmyDl9dGPTWJu8VCTOPAi1pczF/msCsVLqydi2zZnJVSFpR6f22arfBnqvU9g4O3LfJg1dFoqljOWBK4LQ7xqdyWBZlhxEMiIrnz8SrlQHO5tY6beRomKSONXEU77l89MmoeVCR3vQ0RTjSgG//f0T05EUjsesjR/HBPOQebI2mvDf78sIQiEpUicIgaECpPUHkjlKye2tDRujCxVKIXi8MljNNh8+YYAWkasAgAERAHKDk1Lk8WDIzhVNQERuQLFAwHUkrFCSo0JNYyhJkfQQCZCjkkwSNxg3NbDLHoEkhv8DwHlNm8lKU0cAAAAASUVORK5CYII="


class Card:
    """The window of the character has its name and level at the top; it opens on the left side of the screen."""

    def __init__(self):
        self.title, self.digits, self.last, self.done = None, None, None, False
        self.lvl, self.wait, self.pad_done = None, 0, False

    def area(self, rect):
        k = (rect[3] - rect[1]) / 1440
        return {"left": rect[0], "top": rect[1], "width": round(640 * k), "height": round(215 * k)}

    def is_open(self, img):
        """img: RGB from area(). Where the word "Character" is, in pixels of a screen 1440 high, or None."""
        import base64
        import cv2
        if self.title is None:
            self.title = cv2.imdecode(np.frombuffer(base64.b64decode(TITLE), np.uint8), 0)
        a = cv2.resize(cv2.cvtColor(img, cv2.COLOR_RGB2GRAY), (320, 108), interpolation=cv2.INTER_AREA)
        _, score, _, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(a[25:62, 160:285], self.title, cv2.TM_CCOEFF_NORMED))
        return (2 * (x + 160), 2 * (y + 25)) if score > .7 else None

    def number(self, img):
        """The level: the only white thing in its line, the letters are yellowish. We read the digits ourselves: Windows
        with Polish as its language spoils English words."""
        import base64
        import cv2
        if self.digits is None:
            a = cv2.imdecode(np.frombuffer(base64.b64decode(NUMBERS), np.uint8), 0)
            self.digits = [a[:, 14 * d:14 * d + 14].astype(np.float32) for d in range(10)]
        a = img.astype(np.int32)
        w = np.clip(a.min(2) - 2 * np.clip(a.max(2) - a.min(2) - 22, 0, None), 0, 255).astype(np.uint8)
        w = cv2.resize(w, (round(w.shape[1] * 30 / w.shape[0]), 30), interpolation=cv2.INTER_AREA if w.shape[0] > 30 else cv2.INTER_CUBIC)
        w = cv2.copyMakeBorder(w, 8, 8, 12, 12, cv2.BORDER_CONSTANT, value=15)
        on = np.append((w > 90).any(0), False)
        runs, start = [], None
        for i, o in enumerate(on):
            if o and start is None:
                start = i
            elif not o and start is not None:
                if 14 < i - start < 29:          # two digits that touch: cut where the least is white
                    c = start + 5 + int(w[:, start + 5:i - 5].astype(int).sum(0).argmin())
                    runs.append((start, c))
                    start = c
                runs.append((start, i))
                start = None
        text = ""
        for x0, x1 in runs:
            rows = np.flatnonzero((w[:, x0:x1] > 90).any(1))
            if rows[-1] - rows[0] < 9:           # dust
                continue
            m, y = (x0 + x1) // 2, rows[0]
            p = w[max(0, y - 5):y + 21, max(0, m - 10):m + 10].astype(np.float32)
            if not 4 <= x1 - x0 <= 16 or p.shape[0] < 20 or p.shape[1] < 14:
                return 0
            (second, _), (score, d) = sorted((float(cv2.matchTemplate(p, t, cv2.TM_CCOEFF_NORMED).max()), d)
                                             for d, t in enumerate(self.digits))[-2:]
            if score < .62 or score - second < .04:
                return 0
            text += str(d)
        return int(text) if 0 < len(text) <= 3 and 0 < int(text) <= 100 else 0

    def look_pad(self, img, ocr):
        """Played with a controller: the name and "Lvl 96" are in the corner. (name, level), or None when they are not there.
        A level must be read twice the same, from pictures of two sizes."""
        import base64
        import cv2
        from PIL import Image
        if self.lvl is None:
            self.lvl = cv2.imdecode(np.frombuffer(base64.b64decode(LVL), np.uint8), 0)
        k = img.shape[0] / 215
        a = cv2.resize(cv2.cvtColor(img, cv2.COLOR_RGB2GRAY), (640, 215), interpolation=cv2.INTER_AREA)[78:120, 114:174]
        if a.std() < 5 or cv2.minMaxLoc(cv2.matchTemplate(a, self.lvl, cv2.TM_CCOEFF_NORMED))[1] < .8:
            return None

        def text(x0, y0, x1, y1, high):
            im = Image.fromarray(img[round(y0 * k):round(y1 * k), round(x0 * k):round(x1 * k)])
            return " ".join(t for t, *_ in ocr(im.resize((round(im.width * high / im.height), high), Image.BICUBIC)))
        try:
            lvl = {(re.findall(r"\d+", text(100, 75, 260, 125, h)) or ["0"])[-1] for h in (100, 150)}
            lvl = int(lvl.pop()) if len(lvl) == 1 else 0
            return re.sub(r"\W+", "", text(113, 20, 560, 75, 165)), lvl if lvl <= 100 else 0
        except Exception as e:
            print("Okno postaci na padzie:", repr(e))
            return "", 0

    def look(self, img, ocr):
        """(name, level) once for every opening of the window, after two equal readings; otherwise None.
        The name is "" when Windows can not read it. ocr: a function that takes a picture and gives [(text, x, y, w, h)]."""
        at = self.is_open(img)
        if not at:
            if self.wait > 0:                    # it was read a moment ago, or could not be read: not every second again
                self.wait -= 1
                return None
            got = self.look_pad(img, ocr)
            if not got:
                self.last, self.done, self.pad_done = None, False, False
                return None
            self.wait = 5
            if not got[1] or self.pad_done:
                return None
            self.pad_done = True
            print(f"Okno postaci (pad): nick {got[0]!r}, poziom {got[1]}")
            return got[0] if len(got[0]) >= 3 else "", got[1]
        if self.done:
            return None
        from PIL import Image
        k = img.shape[0] / 215

        def part(x0, y0, x1, y1):                # a place counted from that word
            x0, y0, x1, y1 = (max(0, round((v + at[i % 2]) * k)) for i, v in enumerate((x0, y0, x1, y1)))
            return img[y0:y1, x0:x1]

        lvl = self.number(part(-262, 91, -10, 121))
        if not lvl or lvl != self.last:
            self.last = lvl or None
            return None
        self.done = True
        im = Image.fromarray(part(-27, 57, 202, 82))
        try:                                     # Windows does not read small ones
            name = " ".join(t for t, *_ in ocr(im.resize((round(im.width * 80 / im.height), 80), Image.BICUBIC)))
        except Exception as e:
            print("Nick w oknie postaci:", repr(e))
            name = ""
        name = re.sub(r"\W+", "", name)
        print(f"Okno postaci: nick {name!r}, poziom {lvl}")
        return name if len(name) >= 3 else "", lvl


def alike(a, b):
    """The same name? The window writes it in capitals, and a letter may be read wrong."""
    return difflib.SequenceMatcher(None, a.casefold(), b.casefold()).ratio()


# ---------- the log of the game ----------
EVENT = re.compile(rb"\] : ([^\r\n:]{1,40}?) (?:\([^()\r\n]{3,40}\) is now level (\d{1,3})|(has been slain)\.|(has joined the area)\.)")


class Log:
    def __init__(self):
        self.path, self.pos = None, 0

    def follow(self, path):
        if path and path != self.path and os.path.isfile(path):
            self.path, self.pos = path, 0

    def read(self):
        """New events: [(time, "level"|"slain"|"joined", name, level)]. The first time: everything there is."""
        if not self.path:
            return []
        size = os.path.getsize(self.path)
        if size < self.pos:
            self.pos = 0
        if size == self.pos:
            return []
        out = []
        with open(self.path, "rb") as f:
            f.seek(self.pos)
            while True:
                data = f.read(8_000_000)
                end = data.rfind(b"\n") + 1      # the last line may be still half written
                if not end:
                    break
                self.pos += end
                for m in EVENT.finditer(data, 0, end):
                    a = data.rfind(b"\n", 0, m.start()) + 1
                    try:
                        t = time.mktime(time.strptime(data[a:a + 19].decode("ascii"), "%Y/%m/%d %H:%M:%S"))
                    except ValueError:
                        continue
                    out.append((t, "level" if m[2] else "slain" if m[3] else "joined", m[1].decode("utf-8", "replace"), int(m[2] or 0)))
                f.seek(self.pos)
        return out


# ---------- counting ----------
class Xp:
    def __init__(self, path):
        self.path, self.lock = path, threading.RLock()
        self.chars = {}                          # name -> {"lvl", "p": the bar the last time, "took": seconds on this level, "at"}
        self.others, self.me = set(), None       # names of other players; the character played now
        self.alive = 0.0
        self.new()
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
            self.chars, self.me = d["chars"], d["me"]
            if time.time() - d["alive"] < BREAK and d.get("ver") == 2:
                self.alive, self.played, self.gains = d["alive"], d["played"], [tuple(g) for g in d["gains"]]
                self.begin, self.top, self.prev, self.run = d["begin"], d["top"], d.get("prev"), d.get("run", 0.0)
                self.maps, self.map, self.mark = d.get("maps") or [], d.get("map"), d.get("mark", 0.0)
                self.total = d.get("total", 0.0)
        except Exception:
            pass
        self.saved, self.started = 0.0, False

    def new(self):
        self.idle, self.mark = 0.0, 0.0          # counted seconds since the last gain; where the pace now begins
        self.total = 0.0                         # the whole session: parts of a level gained, less what a death took
        self.played, self.gains = 0.0, []        # seconds of play; [(when, part of a level, experience)]
        self.begin = self.top = self.ref = None  # the bar when this map began, the highest before a death, now
        self.prev, self.run = None, 0.0          # where the map before began; what this one gave so far (part of a level)
        self.still, self.fed = 0.0, None         # seconds on a map since the last gain; when that gain was
        self.shown, self.seen = None, 0.0        # last look and its time
        self.pend, self.died, self.maybe = None, 0.0, []
        self.flash, self.took, self.hurt, self.odd = 0.0, None, 0.0, None
        self.area, self.map, self.maps = None, None, []    # the map now, and the ones before: [part of a level, experience, seconds]
        self.renew = False                       # a new map: its first gain starts the green part
        self.done, self.boom = None, 0.0         # the map that has just ended: (part, seconds), and since when we say it

    def save(self):
        with self.lock:
            d = {"ver": 2, "me": self.me, "chars": self.chars, "alive": self.alive, "played": self.played, "gains": self.gains[-400:],
                 "begin": self.begin, "top": self.top, "prev": self.prev, "run": self.run,
                 "maps": self.maps, "map": self.map, "mark": self.mark, "total": self.total}
        try:
            with open(self.path + ".tmp", "w", encoding="utf-8") as f:
                json.dump(d, f, ensure_ascii=False)
            os.replace(self.path + ".tmp", self.path)
        except OSError:
            pass

    @property
    def level(self):
        return self.chars.get(self.me, {}).get("lvl")

    def mine(self):
        """Own characters, the last played first."""
        return sorted((n for n in self.chars if n not in self.others), key=lambda n: -self.chars[n]["at"])

    def history(self, events):
        """The whole log, at the start: levels, and which names belong to other players."""
        with self.lock:
            count = {}
            for t, kind, name, lvl in events:
                if kind == "joined":
                    self.others.add(name)
                    continue
                count[name] = count.get(name, 0) + 1
                c = self.chars.setdefault(name, {"lvl": None, "p": None, "took": None, "at": 0.0})
                if t >= c["at"]:
                    c["at"] = t
                    if kind == "level":
                        if c["lvl"] != lvl:
                            c["took"] = None
                        c["lvl"] = lvl
            for n in self.others:
                self.chars.pop(n, None)
            own = [n for n in self.mine() if count.get(n, 0) >= 3] or self.mine()
            if self.me not in self.chars or own and self.chars[own[0]]["at"] > max(self.alive, self.chars[self.me]["at"]):
                self.me = own[0] if own else None
            self.started = True

    def choose(self, name):
        with self.lock:
            if name in self.chars and name != self.me:
                self.me = name
                self.new()

    def seen_card(self, name, lvl):
        """The window of the character says who is played. True when that is something new."""
        with self.lock:
            own = self.mine()
            if name:
                best = max(own, key=lambda n: alike(n, name), default=None)
                near = alike(best, name) if best else 0
                # Tea2 at 20 is not Tea1 at 90; a name read badly still counts when the level is the same
                have = (self.chars[best]["lvl"] or 0) if best else 0
                known = near == 1 or near >= .8 and have <= lvl or near >= .5 and have == lvl
            else:                                          # only the level: who has it?
                best = next((n for n in [self.me] + own if n in self.chars and self.chars[n]["lvl"] == lvl), self.me)
                known = best is not None and (self.chars[best]["lvl"] or 0) <= lvl
                name = "Postać"
            who = best if known else name[:1].upper() + name[1:].lower()
            if known and (self.chars[who]["lvl"] or 0) >= lvl and who == self.me:
                return False                               # the log knows better: it saw every new level
            self.others.discard(who)
            c = self.chars.setdefault(who, {"lvl": None, "p": None, "took": None, "at": 0.0})
            if (c["lvl"] or 0) < lvl:
                c["lvl"], c["took"] = lvl, None
            if not known:
                c["card"] = True                           # the name may still have a wrong letter
            if self.me not in (None, who):
                self.new()
            self.me, c["at"] = who, time.time()
            n = need(c["lvl"]) or 0                        # what was gained before the level was known counts too
            self.gains = [(t, part, part * n) for t, part, _ in self.gains]
            self.maps = [[part, part * n, sec] for part, _, sec in self.maps]
            return True

    def rename(self, name):
        """The log writes the name as it is; the one read from the window goes away."""
        for n, c in list(self.chars.items()):
            if c.get("card") and name not in self.chars and (alike(n, name) >= .6 or n == "Postać" and self.me == n):
                self.chars[name] = self.chars.pop(n)
                self.chars[name].pop("card")
                if self.me == n:
                    self.me = name

    def switch(self, p):
        """The bar jumped for no reason: another character. We know it when its bar stood here the last time."""
        near = [n for n in self.mine() if n != self.me and self.chars[n]["p"] is not None and abs(self.chars[n]["p"] - p) < .006]
        self.me = near[0] if near else None
        self.new()
        self.ref = self.begin = self.top = self.prev = p

    def pause(self):
        """Seconds without experience that mean a break. Close to level 100 one pixel of the bar takes longer than that."""
        span = min(self.played, WINDOW)
        pace = sum(g[1] for g in self.gains) / span if span >= WARM else 0
        return min(240, max(PAUSE, 2.5 * .001 / pace)) if pace > 0 else PAUSE

    def stands(self):
        """Seconds without experience after which he only stands on the map."""
        return self.pause() if self.gains and self.played >= WARM else STILL

    def live(self):
        """The pace now: (part of a level, experience) an hour, or None. The first gain after a break only starts the clock."""
        since = max(self.mark, self.played - max(NOW, 5 * self.pause()))
        span = self.played - since
        if span < SOON:
            return None
        got = [g for g in self.gains if g[0] > since]
        return (sum(g[1] for g in got) / span * 3600, sum(g[2] for g in got) / span * 3600) if got else None

    def fresh(self):
        """Is the gain that comes now the first one after a break? Then the green part starts here."""
        if self.renew if self.map and self.map["open"] else self.fed is not None and self.alive - self.fed > self.pause():
            self.renew = False
            self.prev, self.begin, self.run = self.begin, self.ref, 0.0

    def gain(self, part, xp):
        self.gains.append((self.played, part, xp or 0))
        self.total += part
        self.still, self.idle, self.fed = 0.0, 0.0, self.alive
        if self.map and self.map["open"]:
            self.map["part"] += part
            self.map["xp"] += xp or 0
        while self.gains and self.gains[0][0] < self.played - WINDOW:
            self.gains.pop(0)

    def where(self, area):
        """The log says which area this is. A map lasts until a hideout, a town or the temple; what is inside it (an abyss)
        belongs to it, and coming back to the same map goes on with it."""
        if not area or area == self.area:
            return
        first, self.area, m = self.area is None, area, self.map
        if area.startswith("Map"):
            if m and m["name"] == area:
                if m["counted"] and self.maps:
                    self.maps.pop()
                m["open"], m["counted"] = True, False
                return
            self.leave()
            self.renew = not first
            self.map = {"name": area, "open": True, "counted": False, "whole": not first, "part": 0.0, "xp": 0, "sec": 0.0}
        elif resting(area) or area.startswith("Incursion"):
            self.leave()

    def leave(self):
        m = self.map
        if not m or not m["open"]:
            return
        m["open"] = False
        if m["part"] <= 0:
            return
        self.done, self.boom = (m["part"], m["sec"]), None         # said as soon as the bar is on the screen again
        if m["whole"]:                                             # one seen only from its middle would spoil the average
            self.maps = self.maps[1 - MAPS:] + [[m["part"], m["xp"], m["sec"]]]
            m["counted"] = True

    def step(self, now, dt, rest, p, events=(), area=None):
        """Once a second or so. rest: in a hideout, a town or AFK. p: the bar, or None when it can not be seen."""
        with self.lock:
            if self.alive and now - self.alive > BREAK:
                self.new()
            for t, kind, name, lvl in events:
                if kind == "joined":
                    self.others.add(name)
                    self.chars.pop(name, None)
                    if name == self.me:
                        self.me = None
                elif name not in self.others:
                    self.rename(name)
                    c = self.chars.setdefault(name, {"lvl": None, "p": None, "took": None, "at": 0.0})
                    if kind == "level":
                        c["lvl"] = lvl
                    if name != self.me:
                        self.maybe.append((now, kind, name))
                    elif kind == "level":
                        self.pend, c["at"] = now, now
                    else:
                        self.died, c["at"] = now, now
            self.maybe = [m for m in self.maybe if now - m[0] < 30]
            self.where(area)
            if p is None:
                return
            self.seen = self.alive = now
            if self.boom is None:
                self.boom = now
            if self.fed is None:
                self.fed = now
            elif now - self.fed > FRESH and self.gains:        # long without a map: the old pace says nothing now
                self.gains, self.played, self.idle, self.mark = [], 0.0, 0.0, 0.0
            if now - self.fed > max(QUIET, 1.5 * self.pause()):
                self.mark = self.played
            self.still = 0.0 if rest else self.still + dt
            on = self.map if self.map and self.map["open"] else {"sec": 0.0}
            if not rest and self.still > self.stands() and self.idle:      # he stood: these seconds do not count
                self.played, on["sec"], self.idle = self.played - self.idle, max(0.0, on["sec"] - self.idle), 0.0
                self.mark = min(self.mark, self.played)
            elif not rest and self.still <= self.stands():
                self.played += dt
                self.idle += dt
                on["sec"] += dt
                c = self.chars.get(self.me)
                if c and c["took"] is not None:
                    c["took"] += dt
            last, self.shown = self.shown, p
            if last is None or abs(last - p) > .002:       # two looks must agree
                return
            self._bar(now, p)
            c = self.chars.get(self.me)
            if c and self.ref is not None:
                c["p"], c["at"] = self.ref, now
        if now - self.saved > 30:
            self.saved = now
            self.save()

    def _bar(self, now, p):
        lvl = self.level
        if self.ref is None:                               # the first look
            self.ref = p
            if self.begin is None or self.begin > p or self.top is None or self.top < p:
                self.begin, self.top, self.prev, self.run = p, p, p, 0.0
            if self.prev is None or self.prev > self.begin:
                self.prev = self.begin
            return
        d = p - self.ref
        if self.pend is not None:                          # the log says: a new level
            if d > -.002 and now - self.pend < 8:
                return                                     # the bar does not show it yet
            self._level_up(now, p)
            return
        if d >= .0008:
            if d > .12 and (lvl or 0) >= 70:
                return self._odd(now, p)
            self.odd = None
            self.fresh()
            self.run += d
            self.gain(d, d * (need(lvl) or 0))
            self.ref = p
            self.top = max(self.top, p)
        elif d <= -.004:
            for t, kind, name in reversed(self.maybe):     # who has just died or gained a level? That is me
                self.me, self.maybe = name, []
                if kind == "level":
                    return self._level_up(now, p)
                self.died = now
                break
            if now - self.died < 180:
                self.total += d
                self.hurt, self.ref, self.odd, self.died = now, p, None, 0.0
                self.begin = min(self.begin, p)
                self.prev = min(self.prev, self.begin)
            else:
                self._odd(now, p)
        else:
            self.odd = None

    def _odd(self, now, p):
        """A jump without a word in the log; the log may be a moment late."""
        if self.odd is None or abs(self.odd[1] - p) > .01:
            self.odd = now, p
        elif now - self.odd[0] > 8:
            self.switch(p)

    def _level_up(self, now, p):
        c = self.chars[self.me]
        lvl = c["lvl"]
        self.fresh()
        self.run += 1 - self.ref + p
        self.gain(1 - self.ref + p, (1 - self.ref) * (need(lvl - 1) or 0) + p * (need(lvl) or 0))
        self.took, c["took"] = c["took"], 0.0
        self.pend, self.odd, self.flash = None, None, now
        self.ref = self.top = p
        self.begin = self.prev = 0.0

    def result(self, now=None):
        """What to show, or None when the bar is not on the screen."""
        now = now or time.time()
        with self.lock:
            if self.ref is None or now - self.seen > 4:
                return None
            span = min(self.played, WINDOW)
            lvl, n, left, pace, part = self.level, need(self.level), None, None, None
            if self.played >= WARM and self.gains:
                part = sum(g[1] for g in self.gains) / span * 3600          # levels an hour
                pace = sum(g[2] for g in self.gains) / span * 3600
                if n and pace:
                    left = n * (1 - self.ref) / pace * 3600
                elif not lvl and part:
                    left = (1 - self.ref) / part * 3600
            maps, live = None, self.live()
            if len(self.maps) >= FEW and lvl != 100:
                one = sum(g[1] for g in self.maps) / len(self.maps)
                if n and one:
                    maps = math.ceil(n * (1 - self.ref) / one)
                elif not lvl:
                    maps = math.ceil((1 - self.ref) * len(self.maps) / sum(g[0] for g in self.maps))
            over = not (self.map and self.map["open"]) and self.fed is not None and now - self.fed > self.pause()
            new, old = max(0.0, self.ref - self.begin), max(0.0, self.begin - self.prev)
            return {"now": live and (live[1] if n else None), "now_part": live and live[0], "lvl": lvl, "p": self.ref, "gain": 0.0 if over else new, "past": new if over else old, "run": self.run, "over": over, "lost": max(0.0, self.top - self.ref),
                    "pace": pace if n else None, "part": part, "left": left, "need": n, "took": self.took,
                    "maps": maps, "flash": self.done if self.boom and now - self.boom < BOOM else None, "up": now - self.flash < FLASH, "hurt": now - self.hurt < HURT}


# the red end of the counter of rituals ("1/4"), 1440 px high screen; it moves along the bar, so it is searched for
RITUAL = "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"


class Tribute:
    """Rituals on the map: the red counter near the bar tells that there are some, the number in the middle, which
    our own label covers, tells how much Tribute there is."""
    SIDE, SPOT = (50, 1290, 600, 120), (-150, 1345, 300, 68)      # from the middle of the screen: x, y, width, height

    def __init__(self):
        self.tail = self.value = self.last = None
        self.missed = 0

    @staticmethod
    def area(rect, box):
        k, mid = (rect[3] - rect[1]) / 1440, (rect[0] + rect[2]) / 2
        return {"left": round(mid + box[0] * k), "top": rect[1] + round(box[1] * k), "width": round(box[2] * k), "height": round(box[3] * k)}

    def there(self, img):
        """img: RGB from area(SIDE). Is the counter of rituals on the screen?"""
        import base64
        import cv2
        if self.tail is None:
            self.tail = cv2.cvtColor(cv2.imdecode(np.frombuffer(base64.b64decode(RITUAL), np.uint8), 1), cv2.COLOR_BGR2RGB)
        if img.shape[:2] != (self.SIDE[3], self.SIDE[2]):
            img = cv2.resize(img, (self.SIDE[2], self.SIDE[3]), interpolation=cv2.INTER_AREA if img.shape[0] > self.SIDE[3] else cv2.INTER_CUBIC)
        _, score, _, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(img, self.tail, cv2.TM_CCOEFF_NORMED))
        p = img[y:y + self.tail.shape[0], x:x + self.tail.shape[1]].astype(np.int16)
        return score > .6 and (p[..., 0] - p[..., 1:].max(axis=2)).mean() > 8

    def number(self, img, ocr):
        """img: RGB from area(SPOT) without our labels. The number written in the middle, or None."""
        from PIL import Image
        k = img.shape[0] / self.SPOT[3]
        a = np.asarray(img)[round(29 * k):round(64 * k), round(100 * k):round(200 * k)]      # between the golden ornaments
        a = np.pad(255 - a.min(axis=2), round(14 * k), constant_values=245)                  # gold has little blue: it fades
        for zoom in (3, 2, 4, 1.5):                           # Windows may lose the text at one size and see it at another
            pic = Image.fromarray(a).resize((round(a.shape[1] * zoom / k), round(a.shape[0] * zoom / k)), Image.BICUBIC).convert("RGB")
            t = "".join(text for text, *_ in sorted(ocr(pic), key=lambda q: q[1]))
            t = re.sub(r"[ .,'\u00a0\u202f]", "", t).replace("O", "0").replace("o", "0")
            if re.fullmatch(r"[0-9]{1,6}", t):
                return int(t)
        return None

    def see(self, n):
        """One look at the number. A little more than before is believed at once, anything else when seen twice."""
        if n is None:
            self.missed += 1
            if self.missed >= 3:
                self.value = self.last = None
            return self.value
        self.missed = 0
        if n == self.last or self.value is not None and self.value <= n <= self.value * 1.5 + 300:
            self.value = n
        self.last = n
        return self.value
