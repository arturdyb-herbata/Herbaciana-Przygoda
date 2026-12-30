# Herbaciana Przygoda: Temple of Atziri (Temple Console).
# Reader: what lies on the board and which cards you have (only looks at a screenshot).
# Planner: where to put the cards to reach the goal. Nothing here clicks anything in the game.
#
# Board: 9 x 9 cells, u = 1..9 towards Atziri, v = -4..4 to the side. Entrance (0,0), Atziri (10,0).
# All pixel positions are for game height 1440; the board is centred, the cards stick to the left edge.

import os
import re
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ART = os.path.join(HERE, "grafika", "swiatynia")

N = 81
CELL = 69.3, 59.3                          # half of a cell: right, up
START = -347, 990                          # entrance: from the middle of the screen, from the top
CARD_X, CARD_MID, CARD_STEP = 378, 698, 144
BOSS = 8 * 9 + 4                           # the cell in front of Atziri
WINDOW = (560 - 1280, 650, 120, 100)       # a piece of the stone frame on the left: is the window open?
WINDOW2 = (1880 - 1280, 650, 120, 100)     # and on the right: a description can hide one of them, not both

NAMES = {"P": "Path", "G": "Guardhouse", "TB": "Transcendent Barracks", "LB": "Legion Barracks",
         "C": "Commander's Chamber", "A": "Depot", "B": "Bronzeworks", "D": "Dynamo", "S": "Spymaster's Study",
         "Y": "Prosthetic Research", "F": "Surgeon's Ward", "W": "Workshop", "L": "Chamber of Souls",
         "T": "Thaumaturge's Laboratory", "CR": "Crimson Hall", "Z": "Altar of Sacrifice", "V": "Sealed Vault",
         "X": "Architekt", "K": "klucz", "SR": "Sacrifice Room", "M1": "Estazunti", "M2": "poziomu (strzałka)", "M3": "z kłódką", "M4": "Puhuarte", "M5": "Hayoxi", "M6": "Zantipi", "O": "medalion", "?": "nieznany pokój"}
# the vaults of the Architect, by the number of the picture (names of the icons from the game files)
VAULTS = {0: "z tabletami", 1: "z Lineage Support", 2: "z walutą", 3: "z runami", 4: "z unikatem", 5: "z wyjmowaniem run",
          6: "Desert", 7: "Forest", 8: "Swamp", 9: "Mountain"}
# the cards of the Architect besides the key, the best first: for Lineage Support gems (Forest counts with the atlas
# passive Forest Mastery) or for currency
REWARDS = {"lineage": (1, 7, 2, 4, 8), "waluta": (2, 1, 4, 8, 7), "": ()}
WANT = "lineage"                           # set by the program from the settings
CARD = {1: ("Skarbiec z Lineage Support", "gem na pewno"), 7: ("Terraforming: Forest", "więcej Lineage*"), 2: ("Kishara's Vault", "skrzynie z walutą"),
        4: ("Skarbiec z unikatem", "drugi wybór"), 8: ("Terraforming: Swamp", "drugi wybór")}
POOR = (0, 3)                              # worth drawing again with Hayoxi's medallion, the worst first
OTHER = ("BOSS", "okno", "okno2", "okno3", "plus", "klodka")      # pictures that are not rooms or medallions
ROOMS = ("G", "TB", "LB", "C", "A", "B", "D", "S", "Y", "F", "W", "L", "T", "CR", "Z", "V")


def idx(u, v):
    return (u - 1) * 9 + v + 4


def uv(i):
    return i // 9 + 1, i % 9 - 4


def spot(u, v):
    """Centre of a cell: (from the middle of the screen, from the top)."""
    return START[0] + CELL[0] * (u + v), START[1] - CELL[1] * (u - v)


# sides of a cell: 0 towards Atziri, 1 back, 2 v-1 (up-left), 3 v+1 (down-right); k ^ 1 = the opposite side
STEP = ((1, 0), (-1, 0), (0, -1), (0, 1))
NB = [[idx(u + a, v + b) if 1 <= u + a <= 9 and -4 <= v + b <= 4 else -1 for a, b in STEP] for u, v in map(uv, range(N))]


# ---------- reading the screen ----------
def _gray(rgb):
    import cv2
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)


class Reader:
    ICON = 20                              # half of the compared part of an icon
    ICON_MIN = 0.62                        # how similar an icon must be

    def __init__(self):
        from PIL import Image
        import cv2
        self.icons, self.window, self.plus, self.vaults, self.lock = [], {}, None, [], None
        files = {}                         # name -> file; Windows or a browser can leave a copy: "G(1).png", "G - Kopia.png"
        for f in sorted(os.listdir(ART), key=lambda f: (len(f), f)):
            name, end = os.path.splitext(f)
            name = re.split(r"[ (]", name)[0]
            if end.lower() == ".png" and (name in NAMES or name in OTHER or name[:1] == "O" and name[1:].isdigit()):
                files.setdefault(name, f)      # the shortest name is the original
        for name, f in sorted(files.items()):
            a = np.asarray(Image.open(os.path.join(ART, f)).convert("RGB"))
            if name.startswith("okno"):
                self.window[name] = _gray(a)
                continue
            if name == "plus":             # the sign on the Architect when Estazunti's medallion lies on him
                self.plus = _gray(a)
                continue
            if name == "klodka":           # the small blue padlock on a cell that will not disappear
                self.lock = _gray(a)
                continue
            m = a.shape[0] // 2
            t = _gray(a)[m - self.ICON:m + self.ICON, m - self.ICON:m + self.ICON]
            mask = np.ones_like(t)
            mask[-14:, -12:] = 0           # the level (II, III) stands in this corner
            self.icons.append(("O" if name[0] == "O" and name[1:].isdigit() else name, t, mask))
            if self.icons[-1][0] == "O":
                self.vaults.append((int(name[1:]), t, mask))
        self.cv2 = cv2

    def is_open(self, rgb, which="okno"):
        """rgb: the WINDOW piece, 120 x 100."""
        g = _gray(rgb)
        if g.std() < 5:                    # one colour (a black loading screen): OpenCV would call it a perfect match
            return 0.0
        m = self.cv2.matchTemplate(self.window[which], g[4:-4, 4:-4], self.cv2.TM_CCOEFF_NORMED)
        return float(m.max())

    def _vault(self, g, x, y):
        """Which vault of the Architect lies there (number of its picture), or None when it is not certain."""
        r = self.ICON + 5
        x, y = int(round(x)), int(round(y))
        a = g[y - r:y + r, x - r:x + r]
        if a.shape != (2 * r, 2 * r):
            return None
        s = sorted(((float(np.nan_to_num(self.cv2.matchTemplate(a, t, self.cv2.TM_CCOEFF_NORMED, mask=m), nan=-1, posinf=-1).max()), n)
                    for n, t, m in self.vaults), reverse=True)
        return s[0][1] if s[0][0] > .7 and s[0][0] - s[1][0] > .08 else None

    @staticmethod
    def _alive(a, x, y):
        """A vault that the road reaches has a picture in colour, the others are grey."""
        x, y = int(round(x)), int(round(y))
        c = a[y - 22:y + 22, x - 22:x + 22].reshape(-1, 3).astype(int)
        c = c[c.max(1) > 90] if len(c) else c
        return len(c) > 100 and float((c.max(1) - c.min(1)).mean()) > 22

    def _name(self, g, x, y):
        """Most similar icon around (x, y): (name, score)."""
        r = self.ICON + 5
        x, y = int(round(x)), int(round(y))
        a = g[y - r:y + r, x - r:x + r]
        if a.shape != (2 * r, 2 * r):
            return "?", 0.0
        best = ("?", 0.0)
        for name, t, mask in self.icons:
            s = self.cv2.matchTemplate(a, t, self.cv2.TM_CCOEFF_NORMED, mask=mask)
            s = float(np.nanmax(np.where(np.isfinite(s), s, -1)))
            if s > best[1]:
                best = (name, s)
        return best if best[1] >= self.ICON_MIN else ("?", best[1])

    @staticmethod
    def _floor(a, x, y, lit=False):
        """Is there the brown floor at this point? lit: the cell has the green light of the game."""
        x, y = int(round(x)), int(round(y))
        p = a[y - 2:y + 3, x - 2:x + 3].reshape(-1, 3).mean(0) if y > 2 and x > 2 else (0, 0, 0)
        return len(p) == 3 and (18.5 if lit else 14) < sum(p) / 3 < 40 and p[0] - p[2] >= 4.5 and p[0] >= p[1] - 2.5 * lit

    @staticmethod
    def _gold(a, x, y):
        """The gold frame of a room (not the green light on free cells)."""
        x, y = int(round(x)), int(round(y))
        p = a[y - 1:y + 2, x - 1:x + 2].reshape(-1, 3).mean(0) if y > 2 and x > 2 else (0, 0, 0)
        return len(p) == 3 and p[0] - p[2] > 14 and p[0] > p[1] > p[2]

    @staticmethod
    def _ghost(a, x, y, blue=False):
        """A green outline: the light of the game or the preview of a card. The cell under the mouse has a blue one
        (green and blue almost equal), and what lies there lies there really."""
        n = 0
        for du, dv in STEP:
            px, py = int(round(x + CELL[0] * (du + dv) * .455)), int(round(y - CELL[1] * (du - dv) * .455))
            p = a[py - 2:py + 3, px - 2:px + 3].reshape(-1, 3).mean(0)
            n += p[1] > p[0] + 4 and p[1] > 30 and (p[1] - p[2] < 8) == blue
        return n >= 3

    def greens(self, a):
        """Cells the game lights up for the chosen card."""
        mid, out = a.shape[1] / 2, []
        for i in range(N):
            x, y = spot(*uv(i))
            n = 0
            for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                px, py = int(round(x + mid + sx * 29)), int(round(y + sy * 24))
                p = a[py - 3:py + 4, px - 3:px + 4].reshape(-1, 3).mean(0)
                n += p[1] > p[0] + 1 and p[1] - p[2] > 9
            if n >= 3:
                out.append(i)
        return out

    def hidden(self, a, b):
        """How many empty cells do not look like cells: a tooltip or another window lies over the board."""
        mid, n = a.shape[1] / 2, 0
        for i in range(N):
            if b.r[i]:
                continue
            x, y = spot(*uv(i))
            seen = 0
            for du, dv in STEP:                # every free cell has a thin blue or green outline
                sx, sy = x + mid + CELL[0] * (du + dv) * .43, y - CELL[1] * (du - dv) * .43
                p = a[int(sy) - 4:int(sy) + 5, int(sx) - 4:int(sx) + 5].astype(np.int16)
                seen += (p[..., 1] - p[..., 0]).max() >= 3
            n += seen < 3
        return n

    def chosen(self, a, y):
        """Is the card at height y the chosen one (it glows)?"""
        return self.glow(a[y - 60:y + 60, CARD_X - 92:CARD_X + 92])

    @staticmethod
    def glow(p):
        p = p.astype(np.int16)
        return ((p[..., 0] > 200) & (p[..., 1] > 150) & (p[..., 2] < 150)).sum() > 200

    @staticmethod
    def red(p):
        """Is the main button the red "Close Temple"? (the orange "Run Temple" has less blue than green)"""
        p = p.reshape(-1, 3).mean(0)
        return bool(p[0] > 30 and p[0] - p[1] > 22 and p[1] - p[2] < 8)

    @staticmethod
    def fire(a):
        """Is any room vanishing just now? (a bright red block; the red key and the lines of power are much smaller)"""
        mid = a.shape[1] // 2
        p = a[80:1200:2, mid - 640:mid + 640:2]
        return int(((p[..., 0] > 170) & (p[..., 1] < 70) & (p[..., 2] < 70)).sum()) > 60

    def _sides(self, a, x, y, t=(.30, .36), lit=False):
        """Open sides of a path whose centre is at (x, y)."""
        m = 0
        for k, (du, dv) in enumerate(STEP):
            dx, dy = CELL[0] * (du + dv), -CELL[1] * (du - dv)
            if all(self._lane(a, x, y, du, dv, q, lit) for q in t):
                m |= 1 << k
        return m

    def _lane(self, a, x, y, du, dv, q, lit=False):
        """Floor at q of the way to the next cell, in the middle or next to it: a red line of power from a
        Dynamo runs exactly through the middle."""
        x, y = x + CELL[0] * (du + dv) * q, y - CELL[1] * (du - dv) * q
        if self._floor(a, x, y, lit):
            return True
        r = a[int(y) - 3:int(y) + 4, int(x) - 3:int(x) + 4].reshape(-1, 3).astype(np.int16)
        if not len(r) or (r[:, 0] - r[:, 1]).max() < 18:
            return False                   # no red line here
        ex, ey = CELL[0] * (du + dv) * .09, CELL[1] * (du - dv) * .09
        return self._floor(a, x + ex, y + ey, lit) or self._floor(a, x - ex, y - ey, lit)

    def _power(self, a, x, y):
        """A path with the red lines of power: brown floor between the lines, no icon."""
        x, y = int(round(x)), int(round(y))
        r = a[y - 12:y + 12, x - 12:x + 12].astype(np.int16)
        red = (r[..., 0] - r[..., 1] > 14) & (r[..., 0] < 150)
        rest = r[~red].sum(1) / 3
        return 20 < red.sum() < 340 and len(rest) > 100 and rest.std() < 11 and 12 < rest.mean() < 40

    def _locked(self, g, x, y):
        """Does the small blue padlock (Juatalotli's medallion) lie on this cell?"""
        x, y = round(x) - 16, round(y) + 20
        p = g[y - 10:y + 11, x - 9:x + 10].astype(np.float32)
        if self.lock is None or p.shape != (21, 19):
            return False
        return float(self.cv2.matchTemplate(p, self.lock.astype(np.float32), self.cv2.TM_CCOEFF_NORMED).max()) > .75

    @staticmethod
    def _level(g, x, y):
        """The level of a room: the game writes II, III or IV under the icon, and nothing at level I."""
        x, y = round(x), round(y)
        best = 1
        for dy in (0, -2, 2, -4, 4):
            p = g[y + 14 + dy:y + 22 + dy, x + 7:x + 38]
            if p.shape != (8, 31):
                continue
            on = np.append(p.min(0) > 88, False)
            runs, start = [], None
            for i, o in enumerate(on):             # upright strokes, 1-3 pixels wide, 6-9 from each other
                if o and start is None:
                    start = i
                elif not o and start is not None:
                    runs.append((start, i - start))
                    start = None
            if 2 <= len(runs) <= 3 and all(w <= 3 for _, w in runs) and all(6 <= b[0] - a[0] <= 9 for a, b in zip(runs, runs[1:])):
                best = max(best, len(runs))
        return best

    def _plain(self, g, x, y):
        x, y = int(round(x)), int(round(y))
        return g[y - 12:y + 12, x - 12:x + 12].std() < 9

    def cards(self, a, g):
        """[(type, open sides, y)] from the top."""
        def framed(y):
            hit = 0
            for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                x0, y0 = CARD_X + sx * 38, y + sy * 33
                if y0 < 8 or y0 > a.shape[0] - 8:
                    return False
                p = a[y0 - 6:y0 + 7, x0 - 6:x0 + 7].astype(np.int16)
                hit += (p[..., 0] - p[..., 2]).max() > 40
            return hit == 4
        best = []
        for n in range(9, 0, -1):
            ys = [CARD_MID + CARD_STEP * (i - (n - 1) / 2) for i in range(n)]
            ys = [round(y) for y in ys if 70 < y < 1370]
            if ys and all(framed(y) for y in ys):
                best = ys
                break
        out = []
        for y in best:
            if self._plain(g, CARD_X, y):
                m = self._sides(a, CARD_X, y)
                out.append(("P" if m else "?", m, y))
                continue
            name = self._name(g, CARD_X, y)[0]
            out.append((name, 0, y))
        if not any(c in ("K", "O") for c, _, _ in out):      # a path partly under a text (Life, Shield)
            out = [("P", o, y) if c == "?" and (o := self._sides(a, CARD_X, y)) else (c, m, y) for c, m, y in out]
        return out

    def medals(self, a, g):
        """Medallions that add a room (panel on the right): [(type, x, y)]."""
        out = []
        for j in range(3):
            for x in (a.shape[1] - 225, a.shape[1] - 81):
                y = 732 + 144 * j
                name, score = self._name(g, x, y)
                if name in ROOMS + ("M1", "M2", "M3", "M4", "M5", "M6") and score > .66:
                    out.append((name, x, y))
        return out

    def held(self, g):
        """How many medallions there are (0-6). Header "(6/6)": the first digit is the same picture as the last."""
        import cv2
        W = g.shape[1]
        n = sum(float(g[y - 22:y + (10 if y == 1020 else 23), x - 22:x + 23].std()) > 5 for y in (732, 876, 1020) for x in (W - 225, W - 81))
        last, first = g[632:651, W - 73:W - 61], g[629:654, W - 98:W - 74]
        if last.std() < 8:
            return 0                       # the panel is closed
        full = cv2.matchTemplate(first.astype(np.float32), last.astype(np.float32), cv2.TM_CCOEFF_NORMED).max() > .8
        return 6 if full else min(n, 5)

    def look(self, rgb):
        """rgb: the whole game picture, 1440 high. Returns Board or None."""
        a, g = rgb, _gray(rgb)
        mid = a.shape[1] / 2
        b = Board()
        b.scores, b.width = {}, a.shape[1]
        b.cards = self.cards(a, g)
        b.kinds = [self._vault(g, CARD_X, y) if c in ("O", "?") else None for c, _, y in b.cards]
        b.pick = next((n for n, (_, _, y) in enumerate(b.cards) if self.chosen(a, y)), None)
        # The Sacrifice Room card and some medallions light up rooms that already lie on the board. One lit room
        # alone is only the preview of a card under the mouse.
        glow = [i for i in range(N) if self._ghost(a, spot(*uv(i))[0] + mid, spot(*uv(i))[1])]
        real = [i for i in glow if sum(self._floor(a, spot(*uv(i))[0] + mid + CELL[0] * (du + dv) * .3,
                                                   spot(*uv(i))[1] - CELL[1] * (du - dv) * .3, True) for du, dv in STEP) > 1]
        lit = set(real) if len(real) > 1 or b.pick is not None and b.cards[b.pick][0] == "SR" else set()
        for i in range(N):
            x, y = spot(*uv(i))
            x += mid
            if i in lit:
                m = self._sides(a, x, y, (.27, .30, .34), True)
                if self._plain(g, x, y) or self._power(a, x, y):
                    b.r[i], b.m[i] = "P", m
                else:
                    b.r[i], b.scores[i] = self._name(g, x, y)
                continue
            # occupied = brown floor or the gold frame on at least three sides (the icon may cover some)
            n = 0
            for du, dv in STEP:
                dx, dy = CELL[0] * (du + dv), -CELL[1] * (du - dv)
                n += any(self._lane(a, x, y, du, dv, q) for q in (.27, .3, .33)) or any(
                    self._gold(a, x + dx * q, y + dy * q) for q in (.36, .39, .42))
            plain = self._plain(g, x, y) or self._power(a, x, y)
            if n < 3 and not (plain and self._floor(a, x, y) and self._floor(a, x, y - 8)) and not (
                    n == 2 and not plain and self._name(g, x, y)[1] > .9):   # a lit room with a thin frame, a sure icon
                continue
            m = self._sides(a, x, y)
            if self._ghost(a, x, y):
                # only the preview of a card under the mouse. Whatever the colour: without a chosen card there is no
                # preview, and a room card never shows a path (nor a path card a room)
                own = b.cards[b.pick][0] if b.pick is not None else ""
                if own and (own == "P") == bool(plain and m) or own == "?":
                    continue
            if plain and m:
                b.r[i], b.m[i] = "P", m
            else:
                name, score = self._name(g, x, y)
                if name != "?" or score > .4:                # less: a description lies there, not a room
                    b.r[i], b.scores[i] = name, score
        # what is really joined: brown floor on the border between two cells; the blue outline of the cell under the
        # mouse runs along that border, so look on both sides of it
        over = {i for i in range(N) if b.r[i] and self._ghost(a, spot(*uv(i))[0] + mid, spot(*uv(i))[1], True)}
        for i in range(N):
            if b.r[i]:
                for k in (0, 3):
                    j = NB[i][k]
                    if j >= 0 and b.r[j]:
                        (x, y), (x2, y2) = spot(*uv(i)), spot(*uv(j))
                        if self._lane(a, x + mid, y, *STEP[k], .5, i in lit or j in lit) or (
                                (i in over or j in over) and all(self._lane(a, x + mid, y, *STEP[k], q) for q in (.36, .64))) or (
                                (i in lit or j in lit) and faces(b, i, k) and (b.r[i] == "P" or b.r[j] == "P")):
                            b.seen.add((i, j))
                            b.seen.add((j, i))
        b.fixed = [bool(r) for r in b.r]
        b.level = {i: self._level(g, spot(*uv(i))[0] + mid, spot(*uv(i))[1]) for i in range(N) if b.r[i] in ROOMS}
        b.locks = {i for i in range(N) if b.r[i] and self._locked(g, spot(*uv(i))[0] + mid, spot(*uv(i))[1])}
        for i in range(N):
            if b.r[i] == "BOSS":
                b.r[i] = "?"
        b.medals = self.medals(a, g)
        # red button "Close Temple": the temple is already open, there is nothing more to lay
        b.shut = self.red(a[1290:1350, g.shape[1] // 2 - 175:g.shape[1] // 2 - 125])
        if not b.shut:
            b.vaults = {i: self._vault(g, spot(*uv(i))[0] + mid, spot(*uv(i))[1]) for i in range(N) if b.r[i] == "O"}
            b.on = {i for i in b.vaults if self._alive(a, spot(*uv(i))[0] + mid, spot(*uv(i))[1])}
        b.held = self.held(g) if b.medals else 0
        # the map button right of the main button is there only inside a running temple
        strip = g[1304:1372, g.shape[1] // 2 + 300:g.shape[1] // 2 + 560].astype(np.uint8)
        b.active = "okno3" in self.window and strip.shape[0] == 68 and float(self.cv2.matchTemplate(
            strip, self.window["okno3"].astype(np.uint8), self.cv2.TM_CCOEFF_NORMED).max()) > .75
        b.head = g[629:654, g.shape[1] - 98:g.shape[1] - 74], g[632:651, g.shape[1] - 73:g.shape[1] - 61]
        b.slots = {(x, y) for y in (732, 876, 1020) for x in (g.shape[1] - 225, g.shape[1] - 81)
                   if float(g[y - 22:y + (10 if y == 1020 else 23), x - 22:x + 23].std()) > 5}
        if "X" in b.r and self.plus is not None:                     # does Estazunti's medallion already lie on the Architect?
            x, y = spot(*uv(b.r.index("X")))
            x, y = round(x + mid) - 15, round(y) + 20
            p = g[max(0, y - 13):y + 13, x - 13:x + 13].astype(np.float32)
            b.plus = p.shape == (26, 26) and float(self.cv2.matchTemplate(
                p, self.plus.astype(np.float32), self.cv2.TM_CCOEFF_NORMED).max()) > .7
        if any(c in ("K", "O") for c, _, _ in b.cards):      # the console of the Architect
            b.greens = [i for i in self.greens(a) if not b.r[i]] if b.pick is not None else []
        return b


class Board:
    def __init__(self):
        self.r = [""] * N                  # what lies on the cell
        self.m = [0] * N                   # open sides of a path
        self.fixed = [False] * N           # was there from the start (then "seen" decides what is joined)
        self.seen = set()
        self.cards, self.medals, self.held, self.width = [], [], 0, 2560
        self.plus, self.slots, self.head = False, set(), None
        self.active = False                # inside a running temple: medallions with rooms do not work there
        self.kinds = []                    # card: which vault it is
        self.vaults = {}                   # cell: which vault lies there
        self.on = set()                    # vaults that the road already reaches
        self.shut = False                  # red "Close Temple": no moves until the temple is closed
        self.level = {}                    # cell -> level of the room
        self.locks = set()                 # cells with the padlock: they survive the next closing of the temple
        self.no = set()                    # (cell, card, sides): places that the game did not light up
        self.dead = {}                     # broken paths (a bug of the game): no path joins them, rooms do. cell: sides
        self.pick, self.greens, self.scores = None, [], {}  # which card is chosen and the cells the game lights up for it

    def copy(self):
        b = Board.__new__(Board)
        b.r, b.m, b.fixed, b.seen, b.cards = self.r[:], self.m[:], self.fixed, self.seen, self.cards
        b.medals, b.held, b.pick, b.greens = self.medals, self.held, self.pick, self.greens
        b.shut, b.no, b.active, b.vaults, b.locks, b.kinds, b.level = self.shut, self.no, self.active, self.vaults, self.locks, self.kinds, self.level
        b.on, b.dead = self.on, self.dead
        b.scores, b.width, b.plus, b.slots, b.head = self.scores, self.width, self.plus, self.slots, self.head
        return b


# ---------- rules ----------
# Which rooms join each other (every room also joins paths, the Architect and the key).
_J = {"G": "C A S Y", "LB": "C A S", "TB": "C A Y", "C": "G TB LB", "S": "G LB", "A": "G LB TB B L", "B": "A W",
      "W": "B", "D": "T Z", "Y": "G TB F", "F": "Y", "L": "A T", "T": "L Z CR D", "CR": "T Z", "Z": "T CR D"}
JOIN = {}
for _a in ROOMS + ("P", "K", "X", "?"):
    if _a in ("P", "K", "X", "?"):
        JOIN[_a] = set(ROOMS) | {"P", "K", "X", "?"}
    else:
        JOIN[_a] = set(_J.get(_a, "").split()) | {"P", "K", "X", "?"}
for _a in list(JOIN):
    for _b in JOIN[_a]:
        JOIN[_b].add(_a)
GARRISON = ("G", "TB", "LB")
# a card may be put next to at least one of these
NEEDS = {"P": "P", "G": "P C A S Y", "TB": "P C A S Y", "LB": "P C A S", "C": "P G TB", "A": "P B L G TB LB", "B": "P W A",
         "D": "P", "S": "P G LB", "Y": "P F G TB", "F": "P Y", "W": "P B", "L": "P T A", "T": "P Z D L CR",
         "CR": "P Z T", "Z": "P D CR T", "V": "P"}
NEEDS = {k: set(v.split()) for k, v in NEEDS.items()}
FAR = 60
DARK = 1.2                                 # seconds without green light before we believe it


def is_open(b, i, k):
    return b.r[i] != "P" or b.m[i] >> k & 1


def faces(b, i, k):
    """Do the sides allow a joint? A room opens any side of a path (seen in the game); two paths, or a path
    and a goal, need open sides."""
    j = NB[i][k]
    if b.r[i] in ROOMS or b.r[j] in ROOMS:
        return True
    return is_open(b, i, k) and is_open(b, j, k ^ 1)


def joined(b, i, k):
    j = NB[i][k]
    if j < 0 or not b.r[i] or not b.r[j] or b.r[i] == "O" or b.r[j] == "O":
        return False
    if b.fixed[i] and b.fixed[j]:
        return (i, j) in b.seen
    return b.r[j] in JOIN[b.r[i]] and faces(b, i, k)


def reach(b):
    """Cells you can walk to from the entrance."""
    s, q = set(), []
    if b.r[4] and is_open(b, 4, 1):
        s.add(4)
        q.append(4)
    while q:
        i = q.pop()
        if b.r[i] in ("K", "X"):
            continue                       # nothing is reached through them
        for k in range(4):
            if joined(b, i, k):
                j = NB[i][k]
                if j not in s:
                    s.add(j)
                    q.append(j)
    return s


def _near(b, i, kinds, without):
    """How many neighbours of i (except one cell) are of these kinds."""
    return sum(1 for k in range(4) if (j := NB[i][k]) >= 0 and j != without and b.r[j] in kinds and faces(b, i, k))


def _commander(b, R, start, without):
    """Is there a Commander in this chain, reached through a garrison?"""
    seen, stack = set(), [(start, -1, False)]
    while stack:
        i, came, garr = stack.pop()
        if i == without or i in seen or not b.r[i] or i not in R:
            continue
        seen.add(i)
        garr = garr or b.r[i] in GARRISON
        if b.r[i] == "C":
            return garr
        nxt = [j for j in NB[i] if j >= 0 and j != without and j not in seen and b.r[j] and j in R and j != came]
        if len(nxt) < 2:
            stack += [(j, i, garr) for j in nxt]
    return False


def wall(b, j, k):
    """The closed side of a straight path: no path card joins it (dark in the game 70 times of 71), a room does."""
    return b.r[j] == "P" and b.m[j] in (3, 12) and not b.m[j] >> k & 1


def holds(b, R, t, sides):
    """Paths of the road that a path card with these open sides could join on cell t."""
    return [j for k, j in enumerate(NB[t]) if j in R and b.r[j] == "P" and sides >> k & 1 and not wall(b, j, k ^ 1)]


def fits(b, R, t, card, sides=0):
    """Would the game let you put this card on cell t?"""
    if b.r[t] or (t, card, sides) in b.no:
        return False
    at, touch = [], False
    for k in range(4):
        j = NB[t][k]
        if j < 0 or not b.r[j]:
            continue
        if card == "P" and b.r[j] not in ROOMS and not (sides >> k & 1 and (b.r[j] == "P" or is_open(b, j, k ^ 1))):
            continue
        if card == "P" and (j in b.dead or wall(b, j, k ^ 1)):
            continue
        at.append(j)
        touch = touch or j in R
    if not touch or card not in NEEDS:
        return False
    kinds = {b.r[j] for j in at}
    if not kinds & NEEDS[card]:
        return False
    if card == "D" and not any((j := NB[t][k]) >= 0 and b.r[j] == "P" and b.m[j] >> (k ^ 1) & 1 for k in range(4)):
        return False                       # a generator only at an open side of a path (green cells in the game)

    def first(kind):
        return next((j for j in at if b.r[j] == kind), None)

    def blocked(kind, same, *saves):
        """The A-B-A rule: B is the only support and already has an A."""
        return kind in kinds and not kinds & set(saves) and _near(b, first(kind), same, t) > 0
    if card in ("G", "TB"):
        return True                        # also at a Lab that already has a garrison (green in the game: 3 of 3)
    if card == "A":
        return kinds & {"P", "B", "L"} or not any(b.r[j] in GARRISON and _near(b, j, ("A", "Y"), t) for j in at)
    if card == "B":
        return not blocked("A", ("B",), "P", "W")
    if card == "S":
        if blocked("LB", ("S",), "G"):
            return False
        return not any(j in R and b.r[j] in ("P", "G", "LB") and _commander(b, R, j, t) for j in at)
    if card == "Y":
        # not at a garrison that touches a Depot (green cells in the game: 3 of 3 such places stay dark)
        return bool(kinds & {"P", "F"}) or not all(_near(b, j, ("Y", "A"), t) for j in at if b.r[j] in ("G", "TB"))
    if card == "W":
        return "P" in kinds or not any(b.r[j] == "B" and _near(b, j, ("W",), t) for j in at)
    if card == "L":
        return not blocked("A", ("L",), "P", "T")
    if card == "T":
        if "L" in kinds and _near(b, first("L"), ("T",), t) >= 2:
            return False
        return not blocked("CR", ("T",), "L")
    if card == "Z":
        return "Z" not in b.r
    return True


def put(b, t, card, sides=0):
    """New board with the card on cell t (a garrison changes next to a Spymaster or a Synthflesh Lab)."""
    c = b.copy()
    c.r[t], c.m[t] = card, sides
    if card == "P":                        # the game opens the closed side of the path next to it
        for k in range(4):
            j = NB[t][k]
            if j >= 0 and sides >> k & 1 and c.r[j] == "P":
                c.m[j] |= 1 << (k ^ 1)
    for i in [t] + [j for j in NB[t] if j >= 0]:
        if c.r[i] in GARRISON:
            near = {c.r[j] for j in NB[i] if j >= 0}
            c.r[i] = "LB" if "S" in near else "TB" if "Y" in near else "G" if not c.fixed[i] else c.r[i]
    return c


# ---------- planning ----------
def _spread(b, start):
    d = [FAR] * N
    q = list(start)
    for i in q:
        d[i] = 1
    for i in q:
        for j in NB[i]:
            if j >= 0 and not b.r[j] and d[j] == FAR:
                d[j] = d[i] + 1
                q.append(j)
    return d


def _door(b):
    """Empty cells where the road to Atziri ends: her door, or the cells next to a loose room that lies there."""
    return [BOSS] if not b.r[BOSS] else [j for j in NB[BOSS] if j >= 0 and not b.r[j]] if BOSS not in reach(b) else []


class Need:
    """How many empty cells still separate the road from the goals ("key" = a cell to touch, boss = BOSS)."""
    def __init__(self, b, key, boss, paths=False):
        """paths: count only from open sides of paths, where the road can really go on with any card."""
        self.R = R = reach(b)
        r, f = b.r, set()
        for j in R:
            if r[j] == "P" or not paths and r[j] not in ("K", "X"):
                for i in NB[j]:
                    if i >= 0 and not r[i]:
                        f.add(i)
        self.front = sorted(f)
        s = _spread(b, self.front)
        kd = key is None or key in R
        bd = not boss or (BOSS in R and is_open(b, BOSS, 0))
        dk = None if kd else _spread(b, [j for j in NB[key] if j >= 0 and not b.r[j]])
        # a room can already lie at Atziri's door without a road to it: then the road has to come next to it
        db = None if bd else _spread(b, _door(b))
        self.key = 0 if kd else min(map(int.__add__, s, dk)) - 1
        self.boss = 0 if bd else min(map(int.__add__, s, db)) - 1
        if kd or bd:
            self.all = self.key + self.boss
        else:
            # one road that splits on the way, or two separate ones from different places of the road
            self.all = min(min(s[i] + dk[i] + db[i] - 2 for i in range(N)), self.key + self.boss)
        self.all = min(self.all, 2 * FAR)


SHAPES = (3, 12, 5, 9, 6, 10, 7, 11, 13, 14, 15)
DECK = [(c, 0, 1.0) for c in ("G", "C", "A", "S", "B", "D", "W", "Y", "F", "L", "T", "CR")] + [("P", m, 7 / 11) for m in SHAPES]


_known = {}


def _luck(b, key, boss):
    """Chance that a random new card moves the road forward: decides between equally long roads."""
    # the same board comes back many times while the cards are tried in every order
    now = tuple(b.r), tuple(b.m), tuple(b.fixed), frozenset(b.seen), key, boss
    if now in _known:
        return _known[now]
    n0, tot = Need(b, key, boss), 0.0
    # where nothing loose lies beside the cell, every card that fits there moves the road by the same
    same = {i: None for i in n0.front if i != BOSS and all(j < 0 or not b.r[j] or j in n0.R for j in NB[i])}

    def helps(i, c, m):
        if not fits(b, n0.R, i, c, m):
            return False
        if same.get(i) is None:
            z = Need(put(b, i, c, m), key, boss).all < n0.all
            if i not in same:
                return z
            same[i] = z
        return same[i]
    for c, m, w in DECK:
        if any(helps(i, c, m) for i in n0.front):
            tot += w
    if len(_known) > 4000:
        _known.clear()
    _known[now] = tot
    return tot


def search(b, cards, key, boss, beam=14, free=99):
    """Best use of the cards. Returns (cells still missing, [(card number, cell)], board). Cards from number `free` on are
    medallions: used as few as possible."""
    n0 = Need(b, key, boss)
    best = (n0.all, [], b)
    luck = None
    level = [(n0.all, [], b, n0)]
    for _ in cards:
        nxt, seen = [], set()
        for cost, steps, s, n in level:
            used, tried = {c for c, _ in steps}, set()
            for c, (kind, m) in enumerate(cards):
                if c in used or (kind, m) in tried or kind not in NEEDS:
                    continue
                tried.add((kind, m))
                for i in n.front:
                    if not fits(s, n.R, i, kind, m):
                        continue
                    q = put(s, i, kind, m)
                    h = tuple(q.r), tuple(q.m)
                    if h in seen:
                        continue
                    seen.add(h)
                    z = Need(q, key, boss)
                    if z.all <= cost + 1:
                        nxt.append((z.all, steps + [(c, i)], q, z))
        if not nxt:
            break
        nxt.sort(key=lambda x: (x[0], sum(c >= free for c, _ in x[1]), sum(cards[c][0] != "P" for c, _ in x[1]),
                                abs(uv(x[1][-1][1])[1])))
        level = nxt[:beam]
        if level[0][0] < best[0]:
            best, luck = level[0][:3], None
            if best[0] == 0:
                break
        if best[0]:
            for x in level[:4]:
                if x[0] == best[0] and x[1] is not best[1]:
                    luck = _luck(best[2], key, boss) if luck is None else luck
                    z = _luck(x[2], key, boss)
                    if z > luck + 1e-9:
                        best, luck = x[:3], z
    return best


def chains(b, cards, used, goal, free, longest=5):
    """Rows of cards from the road to a goal (key cell number, or BOSS = Atziri's door).
    Returns [(medallions, length, steps, board)], the cheapest first."""
    R = reach(b)
    ends = set(_door(b)) if goal == BOSS else {j for j in NB[goal] if j >= 0 and not b.r[j]}
    if (goal == BOSS and BOSS in R) or (goal != BOSS and goal in R):
        return [(0, 0, [], b)]
    out = []
    away = [min((abs(uv(i)[0] - uv(e)[0]) + abs(uv(i)[1] - uv(e)[1]) for e in ends), default=FAR) for i in range(N)]

    def go(q, last, steps, use, left):
        R = reach(q)
        tried = set()
        for c, (kind, m) in enumerate(cards):
            if c in use or (kind, m, c >= free) in tried or kind not in NEEDS:
                continue
            tried.add((kind, m, c >= free))
            for t in (range(N) if last is None else NB[last]):
                if t < 0 or q.r[t] or away[t] >= left or not fits(q, R, t, kind, m):
                    continue
                z = put(q, t, kind, m)
                if last is not None and not any(NB[last][k] == t and joined(z, last, k) for k in range(4)):
                    continue
                st = steps + [(c, t)]
                if t in ends and (goal in reach(z)):
                    out.append((sum(x >= free for x, _ in st), len(st), st, z))
                elif left > 1:
                    go(z, t, st, use | {c}, left - 1)
    for n in range(1, longest + 1):
        go(b, None, [], set(used), n)
        if out and (n >= 3 or min(x[0] for x in out) == 0):
            break
    out.sort(key=lambda x: (x[0], x[1], sum(cards[c][0] != "P" for c, _ in x[2])))
    return out


def shortcut(b, cards, free, key, boss):
    """Everything reached now, with the fewest medallions: (steps, board) or None."""
    goals = ([BOSS] if boss else []) + ([key] if key is not None else [])
    best = None
    for first in goals:
        for a in chains(b, cards, (), first, free)[:12]:
            rest = [g for g in goals if g != first]
            for z in (chains(a[3], cards, {c for c, _ in a[2]}, rest[0], free)[:1] if rest else [(0, 0, [], a[3])]):
                v = a[0] + z[0], a[1] + z[1]
                if best is None or v < best[0]:
                    best = v, a[2] + z[2], z[3]
    return best and (best[1], best[2])


class Plan:
    """What to show: title, steps, what is left."""
    def __init__(self, title, steps, more, side, board, left, goal, done, note):
        self.title, self.steps, self.more, self.side, self.board, self.left = title, steps, more, side, board, left
        self.goal, self.done, self.note = goal, done, note
        self.near = set()                  # side cards after which a single card may join the key
        self.cut = self.keep = None        # Sacrifice Room: (card, cell to destroy), or the card to leave alone
        self.use = []                      # medallions for a room that already lies: [(card number, cell, why)]
        self.burn = []                     # weak medallions to use now, so that new ones fit: [(card number, cell)]
        self.roll = None                   # number of the medallion that draws the cards again
        self.crowd = False                 # it also makes room, because there are 6
        self.wait = False                  # the key lies, but this run will not reach Atziri: do not join it
        self.bad = []                      # cells where a vault of the Architect would stand in the way
        self.woods = None                  # Terraforming: Forest on the board: (cell, cells still missing; 0 = reached)
        self.trees = {}                    # every Forest on the board: "on" works already, "join" these cards join it, or cells still missing
        self.path = []                     # cards that lead to it
        self.join = 0                      # how many of them, from the first, join it now; the rest go after "more"
        self.hold = None                   # "wait": do not join the Forest yet; "touch": this road has to touch it
        self.best = None                   # (card, which vault): the best reward besides the key
        self.reward = None                 # number of the key card in the console of the Architect


def cells_pl(n):
    return "1 pola" if n == 1 else f"{n} pól"


AFTER = "Po walce weź kartę klucza z jego konsoli (świątynia 75+)."


def shape(m):
    """Which path card it is, when there are several."""
    n = bin(m).count("1")
    return "" if n < 2 else " (krzyż)" if n == 4 else " (T)" if n == 3 else " (prosta)" if m in (3, 12) else " (zakręt)"


def _plan(b):
    """The advice. A Forest that the road touches is used up when the temple closes, so it is worth joining only in
    the run that has the key and Atziri; until then the road stays away from it."""
    p = _plan_for(b)
    dark = [f for f in p.trees if f not in b.on] if p else []
    if not dark or p.done and p.goal and p.goal[0] == "K" and p.goal[1] in reach(p.main):
        return p
    # away from all of them; when that closes the way to the goal, from as many as possible: the goal goes first
    for apart in [dark] + [[f] for f in dark if len(dark) > 1] + [[]]:
        q = b.copy()
        hold = sorted({i for f in apart for i in NB[f] if i >= 0 and not q.r[i] and i != BOSS})
        for i in hold:
            q.r[i] = "O"
        z = _plan_for(q, hold)
        if not apart or z and not (p.done and not z.done or Need(q, None if p.goal is None or p.goal[0] == "K" else p.goal[1],
                                                                p.goal is None or p.goal[0] == "K").all >= FAR):
            break
    end = z.board.copy()
    for f in dark:
        end.r[f] = "K"
    z.hold = "touch" if set(dark) & reach(end) else "wait"
    return z


def _plan_for(b, hold=None):
    """The advice for this board and these cards, or None when there is nothing to say. hold: cells kept empty around
    a Forest that must not be joined yet."""
    cards = [(c, m) for c, m, _ in b.cards]
    key = b.r.index("K") if "K" in b.r else None
    arch = b.r.index("X") if "X" in b.r else None
    if not b.r[4]:
        return None
    if any(c in ("K", "O") for c, _ in cards):
        return reward(b, key)
    later, closed = None, []
    if key is not None:
        # the key opens Atziri only in the same run: both now, or leave the key alone and build towards Atziri
        cost, steps, end = search(b, cards, key, True)
        goal, want = ("K", key), (key, True)
        if cost == 0:
            title, note = "Klucz i Atziri w tym wejściu", None
        else:
            q = b.copy()
            q.r[key] = "O"
            for j in NB[key]:
                if j >= 0 and not q.r[j] and j != BOSS:
                    q.r[j] = "O"
            if Need(q, None, True).all >= FAR:
                q = b.copy()
                q.r[key] = "O"
            cost, steps, end = search(q, cards, None, True)
            want, later = (None, True), key
            closed = [i for i in range(N) if q.r[i] == "O" and not b.r[i]]
            title = "Budujemy drogę do Atziri"
            note = "Droga połączona z kluczem zużyje go na darmo." + (f" Do Atziri zabraknie {cells_pl(cost)}." if cost else "")
            q0 = q
            steps, end = better(q, cards, steps, end, want, later, closed)
    elif arch is not None:
        cost, steps, end = search(b, cards, arch, False)
        want = arch, False
        goal = ("X", arch)
        title = "Architekt w tym wejściu" if not cost else "Budujemy drogę do Architekta"
        note = f"Do Architekta zabraknie {cells_pl(cost)}." if cost else AFTER
    else:
        cost, steps, end = search(b, cards, None, True)
        want = None, True
        goal, title = None, "Atziri w tym wejściu" if not cost else "Budujemy drogę do Atziri"
        note = f"Do Atziri zabraknie {cells_pl(cost)}." if cost else None
    if goal and (cost or later is not None):   # a longer row of rooms, or medallions, may close the gap right now
        extra = cards + [(m, 0) for m, _, _ in b.medals]      # the ones without a room fit nowhere
        q = shortcut(b, extra, len(cards), goal[1], goal[0] == "K")
        if q:
            (steps, end), cost, want = q, 0, (goal[1], goal[0] == "K")
            title = "Klucz i Atziri w tym wejściu" if goal[0] == "K" else "Architekt w tym wejściu"
            n = sum(c >= len(cards) for c, _ in steps)
            note = None if not n else "Potrzebny 1 medalion z prawej." if n == 1 else f"Potrzebne medaliony z prawej: {n}."
            if goal[0] == "X":
                note = f"{note} {AFTER}" if note else AFTER
            later, closed = None, []
    steps, end = short(b if later is None else q0, cards, steps, end, want)
    used = {c for c, _ in steps}
    main = end
    # the Forest works only when the road reaches it: now if the spare cards are enough, else a piece of the way
    woods, path = None, []
    trees = {i: "on" if i in b.on else FAR for i, v in b.vaults.items() if v == 7} if WANT == "lineage" else {}
    if hold is None and FAR in trees.values():
        new, path, end = forests(end, cards, used, want, later, closed, [i for i, n in trees.items() if n == FAR])
        used |= {c for c, _ in path}
        trees.update({f: "join" for f in new})
    join = len(path)
    more, end = forward(end, cards, used, *want, later=later, closed=closed)
    used |= {c for c, _ in more}
    far = [i for i, n in trees.items() if n == FAR]
    if far:
        woods, st, end = forest(end, cards, used, want, later, closed, far, hold)
        path, used = path + st, used | {c for c, _ in st}
        trees[woods[0]] = woods[1]
    for word in ("on", "join"):            # one that works, or will work, matters more than one that is too far
        woods = next(((i, 0) for i, n in trees.items() if n == word), woods)
    # Puhuarte's medallion draws the cards again: first lay the road, then change the ones that would go to the side
    rest = [c for c, (kind, _) in enumerate(cards) if c not in used and kind in NEEDS]
    # with 6 medallions it is worth using for a single card, and even when the road is ready: it makes room
    crowd = b.held >= 6 and bool(rest)
    roll = next((len(cards) + j for j, m in enumerate(b.medals) if m[0] == "M4"), None) if crowd or cost and len(rest) > 1 else None
    side, end = aside(end, [] if roll is not None else cards, used, *want, done=cost == 0, later=later, closed=closed)
    used |= {c for c, _ in side}
    if later is not None and not cost:
        n = Need(opened(end, closed), later, True, True).all
        title = "Droga do Atziri gotowa"
        if 0 < n < FAR:
            note += f" Zabraknie do niego {cells_pl(n)}."
    p = Plan(title, steps, more, side, end, [i for i in range(len(cards)) if i not in used], goal, cost == 0, note)
    p.main, p.roll, p.crowd, p.woods, p.path, p.trees, p.join = main, roll, crowd, woods, path, trees, join
    # with these cards the key would be used up for nothing: say it loudly
    p.wait = key is not None and cost > 0 and key not in reach(end)
    if later is not None and not cost and side:
        q = main
        for c, i in side:
            z = put(q, i, *cards[c])
            if cards[c][0] in ROOMS and _luck(opened(z, closed, later), later, True) > _luck(opened(q, closed, later), later, True):
                p.near.add(i)
            q = z
    p.use = special(b, end, p)
    if roll is None:
        p.burn, p.board = spare(b, end, steps, want, p.done, later, closed, p.use)
    if cost and p.burn:                    # the medallion may have made the road longer
        q = Need(p.board, *want).all
        p.note = p.note.replace(cells_pl(cost), cells_pl(q)) if 0 < q < cost else p.note
    return p


# how much a medallion helps when the cards do not reach (percent of the runs it saves); the rest about 6
WORTH = {"A": 13.8, "G": 13.7, "T": 11.6, "Y": 9.7, "L": 9.4, "B": 8.8}


def short(b, cards, steps, end, want):
    """Without the cards that do not shorten the road: they go to the side, not to the main road."""
    if len(steps) < 2:
        return steps, end
    cost, luck = Need(end, *want).all, None
    for n in range(len(steps) - 1, -1, -1):
        rest, q = steps[:n] + steps[n + 1:], b
        for c, t in rest:
            if c >= len(cards) or not fits(q, reach(q), t, *cards[c]):
                break
            q = put(q, t, *cards[c])
        else:
            if Need(q, *want).all > cost:
                continue
            luck = _luck(end, *want) if luck is None and cost else luck
            if not cost or _luck(q, *want) >= luck - 1e-9:
                steps, end = rest, q
    return steps, end


def raised(b):
    """Surgeons that already have the arrow: a room takes it once (it does not stack). A Synthflesh Lab beside gives one
    level, so every level above that comes from the medallion."""
    return {i for i in range(N) if b.r[i] == "F" and b.level.get(i, 1) > 1 + any(j >= 0 and b.r[j] == "Y" for j in NB[i])}


def special(b, end, p):
    """Estazunti: on the Architect before the fight. The padlock: see padlocks()."""
    out, n = [], len(b.cards)
    find = lambda kind: next((n + j for j, m in enumerate(b.medals) if m[0] == kind), None)
    star, draw_ = find("M1"), find("M5")
    if draw_ is not None and not b.active:                    # "can only be used on an inactive temple"
        # the worst vault goes first, then the one closest to the entrance
        poor = [(POOR.index(v), uv(i)[0], i) for i, v in b.vaults.items() if v in POOR]
        if poor:
            i = min(poor)[2]
            out.append((draw_, i, f"na skarbiec {VAULTS[b.vaults[i]]}"))
    # Zantipi: one more random Waystone modifier (more danger, more reward). His choice, so only when a place is needed
    more = find("M6")
    if more is not None and b.held >= 6 and not b.active:
        out.append((more, None, "+1 mod: trudniej, więcej łupu"))
    to_arch = p.goal is not None and p.goal[0] == "X"
    if star is not None and p.done and to_arch and not b.plus:
        out.append((star, p.goal[1], "na pole Architekta, przed walką"))
    # Lordzik: a Flesh Surgeon has level II next to a Synthflesh Lab; the arrow makes it III, and then a limb can be
    # exchanged there for one with a bonus (it is lost at death)
    arrow, R, had = find("M2"), reach(end), raised(b)
    if arrow is not None and not b.active:
        t = max((i for i in R if b.r[i] == "F" and b.level.get(i) == 2 and i not in had | b.locks), key=lambda i: uv(i)[0], default=None)
        if t is not None:
            out.append((arrow, t, "na 3 poziom: kończyna z premią"))
    if not b.active and any(b.r[i] == "F" and b.level.get(i, 1) >= 3 for i in R):
        p.note = f"{p.note or ''}\nSurgeon ma 3 poziom: w środku wymienisz kończynę na lepszą (przepada po śmierci).".strip()
    elif not b.active and any(i in had for i in R):
        p.note = f"{p.note or ''}\nSurgeon ma już strzałkę: 3 poziom da mu Synthflesh Lab obok.".strip()
    out += padlocks(b, end, p, {i for _, i, _ in out} | had)
    return out


# rooms worth keeping when the road itself is safe, the best first
KEEP = ("T", "B", "A", "C", "Y", "G", "L", "S", "SR", "F", "W", "LB", "D", "P")


def padlocks(b, end, p, busy):
    """Juatalotli: the room does not vanish at the next closing. Only an end of the road, or a piece of a loop, can vanish.
    First the cell that the road to Atziri (or to the goal) needs, then the one that covers such a cell, then, with
    many medallions or two padlocks, simply the best room."""
    mine = [len(b.cards) + j for j, m in enumerate(b.medals) if m[0] == "M3"]
    if not mine:
        return []
    out, locked = [], set(b.locks) | busy
    wants = [(None, True)]                                     # the next run needs Atziri again
    if not p.done and p.goal is not None and p.goal[0] == "X":
        wants.append((p.goal[1], False))
    body = lambda q: {i for i in reach(q) if q.r[i] not in ("X", "K")}      # the Architect and the key go away anyway

    def ends(q):
        R = body(q)
        for t in sorted(R):
            if t != 4 and q.r[t] not in ("K", "X", "O", "?") and t not in locked:
                z = q.copy()
                z.r[t], z.m[t] = "", 0
                if len(body(z)) == len(R) - 1:
                    yield t, z
    base = [min(FAR, Need(end, *w).all) for w in wants]
    harm = lambda q: max(min(FAR, Need(q, *w).all) - n for w, n in zip(wants, base))
    now = {t: (harm(z), z) for t, z in ends(end)}
    then = None
    for n, c in enumerate(mine):
        free = {t: v for t, v in now.items() if t not in locked}
        if not free:
            break
        t = max(free, key=lambda t: (free[t][0], uv(t)[0], t))
        if free[t][0] > 0:
            why = "ochroni pole przed Atziri" if t == BOSS else "ochroni koniec drogi"
        else:
            if then is None:                                   # what if this one goes first and opens the way to the next?
                then = {i: max((harm(z) for j, z in ends(q) if j not in now), default=0) for i, (_, q) in now.items()}
            t = max(free, key=lambda t: (then[t], uv(t)[0], t))
            why = "osłania drogę, niech zostanie"
            if then[t] <= 0:
                if b.held < 5 and len(mine) - n < 2:
                    break
                good = [t for t in free if end.r[t] in KEEP]
                rank = lambda t: -1 if end.r[t] == "F" and b.level.get(t, 1) > 1 else KEEP.index(end.r[t])
                if not good:
                    break
                t, why = min(good, key=lambda t: (rank(t), -uv(t)[0], t)), "na najlepszy pokój, który może zniknąć"
        out.append((c, t, why))
        locked.add(t)
    return out


def _harmless(end, want, later, closed):
    """Does a board keep the main road and the way to the key as short as they are now?"""
    road = Need(end, *want).all
    key = Need(opened(end, closed), later, True, True).all if later is not None else 0
    return lambda q: Need(q, *want).all <= road and (later is None or Need(opened(q, closed), later, True, True).all <= key)


def forests(end, cards, used, want, later, closed, there):
    """Terraforming: Forest gives more Lineage Support gems, but only when the road reaches it. Joins as many of them
    as the spare cards allow, with the fewest cards: (cells joined, steps, board)."""
    harmless, free = _harmless(end, want, later, closed), len([c for c, (kind, _) in enumerate(cards) if c not in used and kind in NEEDS])
    best, tries = [(0, 0, 0), ([], [], end)], [80]

    def go(q, new, steps):
        value = len(new), -len(steps), -sum(cards[c][0] == "P" for c, _ in steps)
        if value > best[0]:
            best[:] = value, (new, steps, q)
        left = free - len(steps)
        for f in there:
            if f in new or tries[0] <= 0:
                continue
            x = q.copy()
            x.r[f] = "K"                   # a goal to touch: any room or an open path joins it
            if f in reach(x):              # the cards for another one did it
                go(q, new + [f], steps)
                return
            if Need(x, f, False).all > left:
                continue
            tries[0] -= 1
            ways, count = chains(x, cards, used | {c for c, _ in steps}, f, 99, min(5, left)), {}
            for _, _, st, z in sorted(ways, key=lambda w: sum(cards[c][0] == "P" for c, _ in w[2])):
                n = tuple(sorted(cards[c][0] == "P" for c, _ in st))
                if cards[st[-1][0]][0] in ("Z", "V") or count.get(n, 0) >= 6:
                    continue
                z = z.copy()
                z.r[f] = "O"
                if harmless(z):
                    count[n] = count.get(n, 0) + 1
                    go(z, new + [f], steps + st)
    go(end, [], [])
    return best[1]


def forest(end, cards, used, want, later, closed, there, hold=None):
    """A piece of the way to the closest Forest (there: the ones to look at), when the cards are not enough to join it:
    ((cell, cells still missing), steps, board). Never at the cost of the main road or of the way to the key.
    hold: only bring the road closer, never touch it."""
    harmless = _harmless(end, want, later, closed)
    spare_ = [c for c, (kind, _) in enumerate(cards) if c not in used and kind in NEEDS]
    best = None
    for f in there:
        q = opened(end, hold or ())
        q.r[f] = "K"
        n = Need(q, f, False).all
        if n >= FAR:
            best = best or ((f, FAR), [], end)
            continue
        cost, steps, z = n, [], q
        if spare_:
            c, st, x = search(q, [cards[i] for i in spare_], f, False)
            while hold is not None and st and not c:        # the last cards would join it: leave them out
                st, x = st[:-1], q
                for i, t in st:
                    x = put(x, t, *cards[spare_[i]])
                c = Need(x, f, False).all
            if 0 < c < n and harmless(x):
                cost, steps, z = c, [(spare_[i], t) for i, t in st], x
        if best is None or (cost, len(steps)) < (best[0][1], len(best[1])):
            z = z.copy()
            z.r[f] = "O"
            for i in hold or ():
                z.r[i] = z.r[i] or "O"
            best = (f, cost), steps, z
    return best


def spare(b, end, steps, want, done, later, closed, use):
    """With 6 medallions the next one cannot be picked up. Lay the weakest ones as extra rooms: leave one free place,
    and two when the run reaches its goal (then the road does not need them, and bosses drop new ones)."""
    n = len(b.cards)
    left = b.held - sum(c >= n for c, _ in steps) - len(use)
    if left <= (4 if done else 5):
        return [], end
    out, used = [], {c - n for c, _ in steps}
    kinds = [m[0] for m in b.medals]
    taken = {c - n for c, _, _ in use}
    arrow = next((j for j, m in enumerate(kinds) if m == "M2" and j not in taken), None)
    had = raised(b)
    waits = any(c[0] == "F" for c in b.cards) or any(b.r[i] == "F" and b.level.get(i, 1) < 3 and i not in had for i in range(N))
    if arrow is not None and (not waits or kinds.count("M2") - len(taken) > 1):       # one level more does not help the road: this one goes first
        R, busy = reach(end), {i for _, i, _ in use}
        t = next((i for top in (False, True) for kind in ("T", "B", "A", "C", "Y", "G", "L", "S", "F", "W") for i in sorted(R)
                  if end.r[i] == kind and b.r[i] and (b.level.get(i, 1) > 2) == top and i not in busy | b.locks | had), None)
        if t is not None:
            use.append((n + arrow, t, "na ten pokój, zwolni miejsce"))
            left -= 1
    if b.active:
        return out, end
    order = sorted((j for j, m in enumerate(kinds) if j not in used and m in NEEDS),
                   key=lambda j: WORTH.get(kinds[j], 6) - 4 * (kinds.count(kinds[j]) > 1))
    if not done and left > 5:              # best use: one that makes the road longer
        n0 = Need(end, *want).all
        for j in order:
            cost, st, q = search(end, [(kinds[j], 0)], *want)
            if st and cost < n0:
                out.append((n + j, st[0][1]))
                end, left = q, left - 1
                order.remove(j)
                break
    for j in order:
        if left <= (4 if done else 5):
            break
        put_, q = aside(end, [(kinds[j], 0)], set(), *want, done=done, later=later, closed=closed)
        if put_:
            out.append((n + j, put_[0][1]))
            end, left = q, left - 1
    return out, end


def _ways(b, goal, boss):
    """(cells still missing for a road of paths, how many places it can start from): the smaller the better."""
    n = Need(b, goal, boss, True)
    if not n.all:
        return 0, 0
    to = [j for j in NB[goal] if j >= 0 and not b.r[j]] if goal is not None else _door(b)
    d = _spread(b, to)
    low = min((d[i] for i in n.front), default=FAR)
    return n.all, -sum(d[i] == low for i in n.front)


def plan(b):
    """The advice, with the Sacrifice Room card (it destroys a room at the end of a chain) when there is one."""
    if b.shut:
        return None
    if b.active and any(m[0] in NEEDS for m in b.medals):
        b = b.copy()                       # "can only be used on an inactive temple"
        b.medals = [("?" if m[0] in NEEDS else m[0], *m[1:]) for m in b.medals]
    p = _plan(b)
    card = next((n for n, (c, _, _) in enumerate(b.cards) if c == "SR"), None)
    if p is None or card is None or p.reward is not None:
        return p
    p.left = [c for c in p.left if c != card]
    p.keep = card
    if p.done:
        return p
    goal = None if "K" in b.r else b.r.index("X") if "X" in b.r else None
    R, best = reach(b), (_ways(p.board, goal, goal is None), None)
    for t in sorted(R):
        if t == 4 or b.r[t] in ("K", "X", "O", "Z", "?"):       # the Altar of Sacrifice gives these cards: keep it
            continue
        q = b.copy()
        q.r[t], q.m[t], q.fixed = "", 0, [f and i != t for i, f in enumerate(b.fixed)]
        if len(reach(q)) != len(R) - 1:
            continue                       # only ends
        z = _plan(q)
        if z is None:
            continue
        v = (0, -9) if z.done else _ways(z.board, goal, goal is None)
        if v[0] < best[0][0] or best[1] and v < best[0]:
            z.left = [c for c in z.left if c != card]
            z.cut = card, t
            best = v, z
    return best[1] or p


def opened(b, closed, key=None):
    """The board without the marks that keep us away from the key (and with the key itself, when it is given)."""
    q = b.copy()
    if key is not None:
        q.r[key] = "K"
    for i in closed:
        if q.r[i] == "O":
            q.r[i] = ""
    return q


def better(b, cards, steps, end, want, later, closed):
    """The same cells, but the path cards in such an order that the road can go on to the key in the next run
    (a path with a closed side towards the key belongs elsewhere). Seen with krakers."""
    from itertools import permutations
    places = [n for n, (c, _) in enumerate(steps) if cards[c][0] == "P"]
    if not places or len(places) > 5:
        return steps, end
    cost = Need(end, *want).all
    best = Need(opened(end, closed), later, True, True).all, steps, end
    seen = set()
    for pick in permutations([c for c, (kind, _) in enumerate(cards) if kind == "P"], len(places)):
        shapes = tuple(cards[c][1] for c in pick)
        if shapes in seen:
            continue
        seen.add(shapes)
        new, q = list(steps), b
        for n, c in zip(places, pick):
            new[n] = c, steps[n][1]
        for c, t in new:
            if not fits(q, reach(q), t, *cards[c]):
                break
            q = put(q, t, *cards[c])
        else:
            if Need(q, *want).all == cost:
                z = Need(opened(q, closed), later, True, True).all
                if z < best[0]:
                    best = z, new, q
    return best[1], best[2]


def reward(b, key, place=None):
    """The console of the Architect: six special cards. The key goes first."""
    k = next((n for n, (c, _, _) in enumerate(b.cards) if c == "K"), None)
    steps, bad = [], []
    best = next(((n, v) for v in REWARDS.get(WANT, ()) for n, x in enumerate(b.kinds or ()) if x == v), None)
    if k is not None:
        title = "Najpierw klucz do Atziri"
        note = "Potem, jeśli gra pozwoli, jeden dowolny skarbiec." if best is None else "Drugą kartę połóż, jeśli gra pozwoli."
        if b.pick == k and b.greens:
            def score(t):
                q = b.copy()
                q.r[t] = "K"
                near = Need(q, t, True)
                return Need(q, t, True, True).all, near.all, near.key
            steps = [(k, min(b.greens, key=score))]
    elif key is not None:
        title, note = "Klucz już stoi", ("Połóż dowolny skarbiec" if best is None else "Połóż tę kartę") + " na zielonym polu."
        n0 = Need(b, key, True, True).all
        for t in range(N):                 # vaults lie at the edges
            if not b.r[t] and (uv(t)[0] == 9 or abs(uv(t)[1]) == 4):
                q = b.copy()
                q.r[t] = "O"
                if Need(q, key, True, True).all > n0:
                    bad.append(t)
        if bad:
            note += "\nNie na czerwonym: zasłoni drogę do Atziri."
    else:
        title, note = "Nagroda za Architekta", "Nie ma karty klucza: świątynia ma za niski poziom (75+)." + (" Weź skarbiec." if best is None else "")
    if best and best[1] == 7:
        note += "\n* gdy masz na atlasie Forest Mastery: Lineage Gems."
    p = Plan(title, steps, [], [], b, [], None, False, note)
    p.main, p.reward, p.bad, p.best = b, k, bad, best
    return p


def forward(b, cards, used, key, boss, later=None, closed=()):
    """Spare paths as a second road towards the goal and Atziri: more ways to continue in the next run."""
    out, left = [], [c for c, (kind, _) in enumerate(cards) if kind == "P" and c not in used]
    n0 = Need(b, key, boss).all
    while left:
        R = reach(b)
        to = [_spread(b, _door(b))]
        if key is not None:
            to.append(_spread(b, [j for j in NB[key] if j >= 0 and not b.r[j]]))
        if later is not None and BOSS in R:            # the road to Atziri is ready: now towards the key
            to = [_spread(b, [j for i in closed for j in NB[i] if j >= 0 and not b.r[j]])]
        best = None
        for c in left:
            m = cards[c][1]
            for t in range(N):
                here = sum(d[t] for d in to)
                if here >= FAR or not fits(b, R, t, "P", m):
                    continue
                ends = [sum(d[NB[t][k]] for d in to) for k in range(4) if NB[t][k] >= 0 and not b.r[NB[t][k]]]
                if not ends or min(ends) >= here:
                    continue
                q = put(b, t, "P", m)
                if Need(q, key, boss).all <= n0:
                    z = min(ends), bin(m).count("1"), c, t, q
                    if best is None or z[:4] < best[:4]:
                        best = z
        if not best:
            break
        out.append((best[2], best[3]))
        left.remove(best[2])
        b = best[4]
    return out, b


def shields(b, R, t, goal):
    """Would a room on t stand at the closed side of the foremost path end? Then that path is no longer an end
    (ends disappear after a run) and its open side stays free. Idea of lordzik."""
    def far(i):
        return abs(uv(i)[0] - goal[0]) + abs(uv(i)[1] - goal[1])
    ends = [i for i in R if b.r[i] == "P" and sum(joined(b, i, k) for k in range(4)) == 1]
    front = min((far(i) for i in ends), default=FAR)
    if sum(1 for j in NB[t] if j >= 0 and j in R) != 1:
        return False                       # a loop: its pieces can still disappear
    return any(j in ends and far(j) == front and not b.m[j] >> (k ^ 1) & 1 and far(t) > far(j)
               for k, j in enumerate(NB[t]) if j >= 0)


def cover(b, R, t, later, closed):
    """Would a room on t stand at the foremost path in front of Atziri without being in the way to the key?"""
    if sum(1 for j in NB[t] if j >= 0 and j in R) != 1 or not any(j == BOSS for j in NB[t]):
        return False
    if b.r[BOSS] != "P" or sum(joined(b, BOSS, k) for k in range(4)) != 1:
        return False
    q = opened(b, closed)
    n = Need(q, later, True, True).all
    q.r[t] = "V"
    return Need(q, later, True, True).all <= n


def aside(b, cards, used, key, boss, done=False, later=None, closed=()):
    """Spare cards as ends to the side: after a run ends disappear at random, better these than our road."""
    out, n0 = [], Need(b, key, boss)
    goal = uv(key) if key is not None else (10, 0)
    for c, (kind, m) in sorted(enumerate(cards), key=lambda x: x[1][0] == "F"):       # the Surgeon after the Synthflesh Lab
        if c in used or kind not in NEEDS:
            continue
        R, best = reach(b), None
        for t in range(N):
            if not fits(b, R, t, kind, m):
                continue
            q = put(b, t, kind, m)
            if Need(q, key, boss).all > n0.all:
                continue
            u, v = uv(t)
            far = abs(u - goal[0]) + abs(v - goal[1])
            good = sum(1 for k in range(4) if (j := NB[t][k]) >= 0 and b.r[j] in ROOMS and kind in ROOMS and joined(q, t, k))
            if (kind, "F" if kind == "Y" else "Y") in {(k, b.r[j]) for k in ("F", "Y") for j in NB[t] if j >= 0}:
                good += 3                  # they raise each other: level II, and III with the arrow
            if kind == "V":                # its chests depend on the rooms around it
                good = sum(1 for j in NB[t] if j >= 0 and b.r[j] in ROOMS)
            if later is not None and BOSS in R:
                q2 = opened(q, closed)
                if kind in ROOMS and cover(b, R, t, later, closed):
                    good += 4
                elif kind in ROOMS and _luck(opened(q, closed, later), later, True) > _luck(opened(b, closed, later), later, True):
                    good += 3              # the next card may already join the key: the user's board of 30 Dec, 13:22
                elif Need(q2, later, True, True).all > Need(opened(b, closed), later, True, True).all:
                    continue               # it would stand in the way to the key
            elif shields(b, R, t, goal) and not done:
                good += 2
            s = good * 4 + far + (kind == "P" and -.5)
            if best is None or s > best[0]:
                best = s, t, q
        if best:
            out.append((c, best[1]))
            b = best[2]
    return out, b


def steps_of(b, p):
    """Everything to lay, in order: [(card or medallion number, cell, what for, main road?, does the room already stand?)]."""
    out = []
    if p.cut:
        out.append((p.cut[0], p.cut[1], f"zniszcz {NAMES[b.r[p.cut[1]]]}", "cut", True))
    for group, main, text in ((p.steps, True, "główna droga"), (p.path[:p.join], True, "droga do Forest"), (p.more, True, "druga droga do przodu"),
                              (p.path[p.join:], True, "w stronę Forest, bez łączenia" if p.hold else "w stronę Forest"),
                              (p.side, False, "z boku, na osłonę"), (p.burn, False, "zwolni miejsce na nowy")):
        for c, i in group:
            what = text
            if group is p.steps and p.goal:
                if p.goal[0] == "K" and i == BOSS:
                    what = "wejście do Atziri"
                elif i in NB[p.goal[1]] and p.goal[1] in reach(p.main):
                    what = "dojście do klucza" if p.goal[0] == "K" else "dojście do Architekta"
            if group is p.side and i in p.near:
                what = "w stronę klucza, bez łączenia"
            if p.cut and i == p.cut[1]:
                what = "w to samo miejsce"
            out.append((c, i, what, main, False))
        if group is p.more and p.roll is not None:
            out.append((p.roll, None, "przelosuje resztę kart" + (", zwolni miejsce" if p.crowd else ""), True, True))
    return out + [(c, i, what, True, True) for c, i, what in p.use]


def draw(b, p, width, k, now=None):
    """Pictures of the advice: [(image, x, y)] for a game `width` px wide, k = its height / 1440.
    One step at a time stands out; now: number of the card that the player has just clicked."""
    import wyglad as w
    mid, out = width / 2, []

    def at(i):
        x, y = spot(*uv(i))
        return mid + x * k, y * k

    def place(im, x, y):
        out.append((im, x - im.width / 2, y - im.height / 2))
    # the road from the entrance to the goal (or to its end)
    def trail(board, e):
        """Way from the entrance to cell e."""
        came, q = {4: None}, [4]
        for i in q:
            for s in range(4):
                if joined(board, i, s) and NB[i][s] not in came and board.r[i] not in ("K", "X"):
                    came[NB[i][s]] = i
                    q.append(NB[i][s])
        if e not in came:
            return
        way, i = [], e
        while i is not None:
            way.append(at(i))
            i = came[i]
        way.append((mid + START[0] * k, START[1] * k))
        if e == BOSS and p.done:
            way.insert(0, (mid + spot(10, 0)[0] * k, spot(10, 0)[1] * k))
        out.append(w.road(way, k))
    todo = p.reward is not None or p.cut or p.steps or p.path or p.more or p.side or p.burn or p.use or p.roll is not None
    R = reach(p.main)
    if not todo:                           # everything lies: show the way to walk
        if p.done and p.goal and p.goal[1] in R:       # only a road that leads to the goal
            trail(p.main, p.goal[1])
        if p.done and (p.goal is None or p.goal[0] == "K"):
            trail(p.main, BOSS)
    if p.goal:
        name, color = ("Klucz", w.GOLD) if p.goal[0] == "K" else ("Architekt", w.GOLD)
        if p.wait:
            name, color = "Klucz: nie łącz", (240, 86, 66)
        x, y = at(p.goal[1])
        place(w.frame(k, 140, 120, color), x, y)
    busy = {i for _, i in p.steps + p.path + p.more + p.side + p.burn} | {i for i in range(N) if b.r[i]}

    def under(i):
        """Where the name goes: below the cell, or above it when a card lies below."""
        low, high = (any(NB[i][s] in busy for s in side) for side in ((1, 3), (0, 2)))
        return (-80 if low and not high else 80) * k
    if p.woods:
        for f, n in p.trees.items():
            stay = p.hold and n != "on"
            if not stay and f != p.woods[0] and n not in ("on", "join") and not (n < FAR and p.path):
                continue                   # too far, while another one works
            x, y = at(f)
            color, text = ((240, 86, 66), "Forest: jeszcze nie łącz") if stay else (
                w.GREEN, "!! Forest: podłącz !!" if n == "join" else "!! Forest: więcej Lineage !!")
            place(w.frame(k, 140, 120, color), x, y)
            place(w.label([("text", text, (255, 150, 130) if stay else w.GREEN)], color, k, h=36), x, y + under(f))
    for i in p.bad:
        place(w.frame(k, 126, 108, (240, 86, 66)), *at(i))
    rows, gold, grey, red = [], w.GOLD_LINE, w.SIDE, (240, 86, 66)
    if p.wait:
        rows.append([("num", "!", red), ("W tym runie nie zrobisz Atziri", (255, 150, 130), "l"), ("nie łącz klucza", (255, 150, 130), "l")])
    if p.reward is not None:
        place(w.number(k, "1", True), (CARD_X + 124) * k, b.cards[p.reward][2] * k)
        rows.append([("num", "1", gold), ("Royal Access Chamber", w.CREAM, "l"),
                     ("połóż na polu 1" if p.steps else "kliknij, pokażę pole", w.GOLD, "l")])
        for _, i in p.steps:
            place(w.tile(k, "1", True), *at(i))
        order = []
    else:
        order = steps_of(b, p)
    if p.best is not None:                 # what to take besides the key
        c, v = p.best
        n = "1" if p.reward is None else "2"
        place(w.number(k, n, p.reward is None), (CARD_X + 124) * k, b.cards[c][2] * k)
        if p.reward is None:
            place(w.frame(k, 166, 142, gold), CARD_X * k, b.cards[c][2] * k)
        rows.append([("num", n, gold if n == "1" else grey), (CARD[v][0], w.CREAM if n == "1" else w.MUTED, "l"),
                     (CARD[v][1], w.GOLD if n == "1" else w.MUTED, "l")])
    # the numbers stay the same whatever he clicks: only the arrow moves
    order = [(n, s) for n, s in enumerate(order, 1)]
    first = next((x for x in order if x[1][0] == now), order[0] if order else None)
    if first:
        order = [first] + [x for x in order if x is not first]
    for n, (c, i, what, main, lies) in reversed(order):          # the current one comes on top
        color, dim = red if main == "cut" else gold if main else grey, n != first[0]
        medal = c >= len(b.cards)
        if medal:
            kind, sx, sy = b.medals[c - len(b.cards)]
            sx, sy = width - (b.width - sx) * k, sy * k
        else:
            kind, sx, sy = b.cards[c][0], CARD_X * k, b.cards[c][2] * k
        tx, ty = at(i) if i is not None else (0, 0)
        if dim:
            if i is None:
                pass                       # this medallion has no cell
            elif lies:
                place(w.frame(k, 126, 108, w.mix((12, 15, 21), gold, .55)), tx, ty)
                place(w.number(k, str(n), bool(main), True), tx, ty - 36 * k)        # inside the cell: it shows this room
            else:
                place(w.tile(k, str(n), color if main == "cut" else bool(main), True), tx, ty)
            place(w.number(k, str(n), bool(main), True), *((sx - 58 * k, sy - 52 * k) if medal else (sx + 104 * k, sy)))
            continue
        if i is not None:
            out.append(w.pointer((sx - 62 * k, sy) if medal else (sx + 86 * k, sy), (tx, ty), k, color))
        if i is None:
            place(w.number(k, str(n), True), sx - 58 * k, sy - 52 * k)
        elif lies and main != "cut":
            place(w.frame(k, 140, 120, color), tx, ty)
        else:
            place(w.tile(k * 1.12, str(n), red if main == "cut" else bool(main)), tx, ty)
        place(w.frame(k, *((132, 113) if medal else (166, 142)), color), sx, sy)
        name_ = ("Medalion " if medal else "") + ("Sacrifice Room" if main == "cut" else NAMES[kind] + shape(b.cards[c][1] if kind == "P" else 0))
        rows.append([("num", str(n), color), (name_, w.CREAM, "l"), (what, (255, 150, 130) if main == "cut" else w.GOLD, "l")])
    if len(order) > 1:
        n, (c, i, what, main, _) = order[1]
        kind = (b.cards[c] if c < len(b.cards) else b.medals[c - len(b.cards)])[0]
        rows.append([("num", str(n), grey), ("potem " + ("medalion " if c >= len(b.cards) else "") + NAMES[kind], w.MUTED, "l"), (what, w.MUTED, "l")])
    if len(order) > 2:
        rows.append([("num", "+", grey), (f"i jeszcze {len(order) - 2}", w.MUTED, "l")])
    on, join = (sum(n == word for n in p.trees.values()) for word in ("on", "join"))
    if p.woods and p.hold:
        rows.insert(0, [("num", "!", red), ("Forest na planszy", (255, 150, 130), "l"), (
            "ta droga go połączy, innej nie ma" if p.hold == "touch" else "jeden działa, reszty nie łącz" if on else "jeszcze nie łącz", (255, 150, 130), "l")])
    elif p.woods:
        n = p.woods[1]
        rows.insert(0, [("num", "!!", w.GREEN), ("Forest na planszy", w.GREEN, "l"), (
            f"podłącz jeszcze {join}: więcej Lineage" if on and join else f"podłącz {join}: więcej Lineage" if join > 1 else
            "podłącz: więcej Lineage" if join else f"działa {on} z {len(p.trees)}: więcej Lineage" if on and len(p.trees) > 1 else
            "działa: więcej Lineage" if on else
            "brak drogi do niego" if n >= FAR else f"więcej Lineage, brakuje {cells_pl(n)}", w.GREEN, "l")])
    if p.keep is not None:
        rows.append([("num", "–", w.SIDE), ("Sacrifice Room", w.MUTED, "l"), ("nie używaj, nie skróci drogi", w.MUTED, "l")])
    note = p.note
    if b.medals and p.reward is None and not any(c >= len(b.cards) for c, _ in p.steps):
        tip = None if p.done else "Innych medalionów nie ruszaj." if p.roll is not None else "Resztę medalionów zostaw na później." if p.burn or p.use else "Medaliony zostaw na później."
        if b.held == 6:
            tip = "6 z 6 medalionów: następnego nie podniesiesz." + ("\n" + tip if tip else "")
        note = "\n".join(t for t in (note, tip) if t)
    if not b.active and any(m[0] == "M5" for m in b.medals) and not any(b.medals[c - len(b.cards)][0] == "M5" for c, _, _ in p.use):
        if b.vaults and all(v is not None for v in b.vaults.values()):
            note = "\n".join(t for t in (note, "Hayoxi: skarbce masz dobre, nie losuj.") if t)
    if p.woods:
        note = "\n".join(t for t in (note, "Forest podłącz dopiero w wejściu z kluczem i Atziri, inaczej się przepali." if p.hold else
                                     "Forest działa, gdy masz Forest Mastery: Lineage Gems.") if t)
    if p.goal:                             # the name goes to the side with no card on it
        x, y = at(p.goal[1])
        im = w.label([("text", name, (255, 150, 130) if p.wait else w.GOLD)], color if p.wait else w.GOLD, k, h=36)
        place(im, x, y + under(p.goal[1]))
    im = w.panel(p.title, rows, k, note)
    x = min(mid + 1262 * k - im.width, width - im.width - 18 * k)
    y = 330 * k
    if b.medals and x + im.width > width - 300 * k:          # the medallions stand below
        y = min(y, 612 * k - im.height)
    out.append((im, x, y))
    return out


class Watcher:
    """Decides when the screen has to be read again, keeps the board and saves it for later analysis."""
    KEEP = 60                              # so many pictures at most

    def __init__(self, folder):
        self.folder, self.reader = folder, Reader()
        self.dead = {}                     # broken paths, also after the console is closed
        self.drawn = []                    # (x, y, w, h) of our panel: do not look there
        self.open = False                  # is the console on the screen (also without any advice)
        self.forget()

    def forget(self):
        self.sig = self.wait = self.board = self.last = self.skip = None
        self.tries = 0
        self.twice = None                  # the board seen a moment ago
        self.quiet, self.waits = None, 0   # [board, how many times the same] while the temple falls apart
        self.away = False                  # the advice is hidden for now
        self.no, self.good, self.doubt = set(), set(), None    # what the green cells of the game told us
        self.dark = None                   # (what, green, since when): the card is chosen and nothing is green
        self.calm = 0                      # until when not to look for the missing light
        self.now = None                    # the card he has clicked
        self.learnt = set()                # (card, sides, green cells) already written to nauka.jsonl

    def _signature(self, cut):
        """Small pictures of all places where a card or a medallion can lie."""
        out = {}
        for j in range(-8, 9):
            y = CARD_MID + CARD_STEP // 2 * j
            if 80 < y < 1360:
                out["c", j] = cut(CARD_X - 20, y - 20, 40, 40), CARD_X, y
        for j in range(3):
            for x in (225, 81):
                # lowest row: with Rage the list "Mana, Spirit..." grows up to its lower half, so only the upper one counts
                out["m", j, x] = cut(-x - 20, 712 + 144 * j, 40, 24 if j == 2 else 40), -x, 732 + 144 * j
        return out

    def _alike(self, p, q):
        """The same picture? An icon under the mouse moves and shines a little."""
        import cv2
        p, q = p.astype(np.float32), q.astype(np.float32)
        if np.abs(p - q).mean() < 1.5:     # nothing has changed, whatever it is
            return True
        if p[4:-4, 4:-4].std() < 9 or q[4:-4, 4:-4].std() < 9:         # empty, or a path
            return p.std() < 14 and q.std() < 14 and abs(p.mean() - q.mean()) < 7
        return float(cv2.matchTemplate(q, p[4:-4, 4:-4], cv2.TM_CCOEFF_NORMED).max()) > .6

    def _same(self, a, b, width):
        """(are the cards the same, are the medallions the same). Laying a card moves all the others, so most of
        them must look different; a single different one is only the card under the mouse."""
        cards, medals = [], []
        for key, (p, x, y) in a.items():
            x = x if x > 0 else width + x
            if any(l - 22 < x < l + w + 22 and t - 22 < y < t + h + 22 for l, t, w, h in self.drawn):
                continue
            (cards if key[0] == "c" else medals).append(self._alike(p, b[key][0]))
        return not cards or sum(cards) > .5 * len(cards), all(medals)

    def step(self, grab, width):
        """grab(x, y, w, h) gives a piece of the screen. Returns "hide", "read" or None (nothing to do)."""
        if not any(self.reader.is_open(grab(width // 2 + x, y, w, h), n) >= .6
                   for n, (x, y, w, h) in (("okno", WINDOW), ("okno2", WINDOW2))):
            self.forget()
            self.open = False
            return "hide"
        self.open = True
        left, right = grab(CARD_X - 20, 0, 40, 1440), grab(width - 245, 700, 185, 340)

        def cut(x, y, w, h):
            return left[y:y + h] if x > 0 else right[y - 700:y - 700 + h, x + 245:x + 245 + w]
        now = self._signature(cut)
        same, medals = self._same(self.sig, now, width) if self.sig is not None else (False, True)
        if same and self.board is not None:        # he opened or closed the temple: the cards may look the same
            same = self.board.shut == self.reader.red(grab(width // 2 - 175, 1290, 50, 60))
        if same and self.last and self.last[1].reward is not None:   # did he choose the key card?
            y = self.last[0].cards[self.last[1].reward][2]
            on = self.reader.glow(grab(CARD_X - 92, y - 60, 184, 120))
            same = on == (self.last[0].pick == self.last[1].reward)
            if same and on and not self.last[1].steps:
                # the game lights the cells up a moment after the click: look at the board until they are there
                a, r = grab(0, 0, width, 1440), self.last[0].r
                same = not any(not r[i] for i in self.reader.greens(a))
        if same and not medals and self.last and self.last[1].reward is None:
            # a medallion was used, or a description lies over them: look once, then wait for something new
            if self.skip is not None and self._same(self.skip, now, width)[1]:
                medals = True
            elif self.wait is not None and self._same(self.wait, now, width)[1]:
                self.skip = now
                return "read"
            else:
                self.wait = now
                return None
        if same:
            self.wait = None
            if self.last and (self.doubt or not self.away) and self._check(grab, width):
                self.away = True           # our own drawing may cover the light: look at the clean board
                return "hide"
            if self.dark:                  # nothing is lit yet: keep the board clean until we are sure
                return None
            if not self.away and self.last:
                if self._learn(grab, width):
                    return "again"
                now = self._clicked(grab, width)
                # nothing chosen any more: back to step 1 (medallions: our own frame lies on the measured place)
                if now != self.now and (now is not None or self.now < len(self.last[0].cards)):
                    self.now = now
                    return "again"         # he took another card: the arrow goes from that one
            if self.away and self.last:    # the tooltip is gone and nothing changed: the same advice again
                self.away = False
                return "again"
            return None
        self.away = True
        if self.wait is not None and all(self._same(self.wait, now, width)):
            return "read"                  # the cards stopped moving
        self.wait = now
        return "hide" if self.sig is not None else None

    @staticmethod
    def _lit(grab, width, b, c, sure=False):
        """Is this card or medallion chosen in the game? sure: not only the mouse over a card."""
        if c < len(b.cards):               # beside our own gold frames: the lit plate left of the card
            a = grab(225, b.cards[c][2] - 40, 60, 80).astype(np.float32)
            # median, not mean: a name in two lines (Commander's Chamber) reaches here with its gold letters
            return float(np.median(a[..., 0] - a[..., 2])) > (2.5 if sure else 1.5)     # mouse 2, chosen 3, both 5
        m = b.medals[c - len(b.cards)]     # the chosen medallion has a gold background: its upper right corner
        a = grab(m[1] - b.width + width + 44, m[2] - 56, 10, 10).astype(np.float32)
        return a[..., 0].mean() - a[..., 2].mean() > 20

    def _clicked(self, grab, width):
        """Number of the chosen card or medallion that has its place in the advice and may lie there already now."""
        b, p = self.last
        if p is None or p.reward is not None:
            return None
        R = reach(b)
        for c, i, _, _, lies in steps_of(b, p):
            kind, m = b.cards[c][:2] if c < len(b.cards) else (b.medals[c - len(b.cards)][0], 0)
            if (lies or fits(b, R, i, kind, m)) and self._lit(grab, width, b, c):
                return c
        return None

    def _learn(self, grab, width):
        """He clicked any card or medallion: write down which cells the game lights up. Only for learning the rules."""
        b, p = self.last
        if p is None or p.reward is not None:
            return False
        allc = [c[:2] for c in b.cards] + [(m[0], 0) for m in b.medals]
        for c, (kind, m) in enumerate(allc):
            if not self._lit(grab, width, b, c):
                continue
            a = grab(width // 2 - 640, 130, 1280, 1140)
            green = [t for t in range(N) if self._green(a, t)]
            what = kind, m, tuple(green)
            if not green or what in self.learnt or len(self.learnt) > 40:
                return False
            self.learnt.add(what)
            fine = set()                   # a path we took for broken, and the game joins a card to it
            if kind == "P":
                held = [holds(b, reach(b), t, m) for t in green]
                fine = {h[0] for h in held if len(h) == 1} & set(self.dead)
            try:
                import json
                R = reach(b)
                data = {"czas": time.strftime("%Y-%m-%d %H:%M:%S"), "karta": kind, "boki": m,
                        "zielone_gra": [uv(t) for t in green], "zielone_program": [uv(t) for t in range(N) if fits(b, R, t, kind, m)],
                        "nasze_znaki": [uv(s[1]) for s in steps_of(b, p) if s[1] is not None],
                        "plansza": [[*uv(i), b.r[i], b.m[i]] for i in range(N) if b.r[i]]}
                name = os.path.join(self.folder, "nauka.jsonl")
                os.makedirs(self.folder, exist_ok=True)
                if not os.path.exists(name) or os.path.getsize(name) < 2_000_000:
                    with open(name, "a", encoding="utf-8") as f:
                        f.write(json.dumps(data) + "\n")
            except Exception as e:
                print("Nauka Temple:", e)
            if fine:
                self.dead = {j: v for j, v in self.dead.items() if j not in fine}
                b.dead = dict(self.dead)
                q = plan(b)
                self.last = (b, q) if q else self.last
            return bool(fine)
        return False

    def _check(self, grab, width):
        """You clicked a card or a medallion: does the game light up the place from our advice? When not, count the
        advice again without that place. Returns True when it has to be checked without our drawing."""
        b, p = self.last
        if p is None or p.reward is not None:
            return False
        plan_ = dict(p.steps + p.path + p.more + p.side + p.burn)
        allc, mid = b.cards + b.medals, width // 2
        R = reach(b)
        for c, i in plan_.items():
            kind, m = (allc[c][0], allc[c][1]) if c < len(b.cards) else (allc[c][0], 0)
            what = i, kind, m
            if what in self.good or not fits(b, R, i, kind, m):
                continue                   # already seen, or it needs another card first
            if not self._lit(grab, width, b, c):
                continue
            a = grab(mid - 640, 130, 1280, 1140)
            green = {t for t in range(N) if not b.r[t] and self._green(a, t)}
            ours = {t for t in range(N) if fits(b, R, t, kind, m)}
            if i in green:
                self.good.add(what)
                self.doubt = self.dark = None
            elif not green or len(green & ours) >= .6 * len(green):
                if len(green) < 2 and (time.monotonic() < self.calm or c >= len(b.cards) or not self._lit(grab, width, b, c, True)):
                    self.doubt = self.dark = None
                    return False
                if self.doubt != what:
                    self.doubt, self.dark = what, None
                    return True
                if len(green) < 2:         # little light: maybe it only comes, so look at it for a while
                    now = time.monotonic()
                    if self.dark is None or self.dark[:2] != (what, green):
                        self.dark = what, green, now
                        return False
                    if now - self.dark[2] < DARK:
                        return False
                    if self.reader.hidden(grab(0, 0, width, 1440), b) > 2:     # a description lies over the board
                        self.doubt = self.dark = None
                        self.calm = now + 3
                        return False
                self.doubt = self.dark = None
                self._refused(b, R, i, kind, m, green, ours)
                q = plan(b)
                self.last = (b, q) if q else self.last
            return False
        self.doubt = self.dark = None
        return False

    def _refused(self, b, R, i, kind, m, green, ours):
        """The game does not light up cell i. For a path: which path of the road is broken? The one that lights up
        nothing around it (seen in the game: a room that fell apart and became a path; only rooms join it)."""
        print("Temple: gra nie pozwala na", NAMES[kind], uv(i))
        if kind == "P":
            lit = {j for t in green for j in holds(b, R, t, m)}
            dead = [j for j in holds(b, R, i, m) if j not in lit]
            if dead and len(dead) == len(holds(b, R, i, m)):
                if not green:              # nothing is lit at all: every path that this card should join
                    dead = {j for t in ours for j in holds(b, R, t, m)}
                self.dead.update({j: b.m[j] for j in dead})
                b.dead = dict(self.dead)
                print("Temple: zepsute drogi", [uv(j) for j in dead])
                return
        self.no.add((i, kind, m))
        b.no = self.no

    @staticmethod
    def _green(a, t):
        """Green light at the corners of cell t; a: the board, cut 640 left of the middle and 130 from the top."""
        x, y = spot(*uv(t))
        n = 0
        for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
            px, py = int(round(x + 640 + sx * 29)), int(round(y - 130 + sy * 24))
            p = a[py - 3:py + 4, px - 3:px + 4].reshape(-1, 3).mean(0)
            n += p[1] > p[0] + 1 and p[1] - p[2] > 9
        return n >= 3

    @staticmethod
    def _moved(old, b):
        """The medallions after one is gone: the others move up, the right column first, then the left one."""
        W = old.width
        order = [(x, y) for x in (W - 81, W - 225) for y in (732, 876, 1020)]
        was, now = ({(x, y): m for m, x, y in q.medals} for q in (old, b))
        row = [was.get(p) for p in order if p in old.slots]
        best = max(range(len(row)), key=lambda n: sum((1 if m == now[p] else -1) for p, m in zip(order, row[:n] + row[n + 1:]) if p in now))
        return [(m, *p) for p, m in zip(order, row[:best] + row[best + 1:]) if m]

    @staticmethod
    def _fewer(old, b):
        """Header "(5/6)": another first digit and the same last one? A description over the panel changes both."""
        import cv2
        if old.head is None or b.head is None:
            return False
        first, last = (float(cv2.matchTemplate(p, q, cv2.TM_CCOEFF_NORMED).max()) if min(p.std(), q.std()) > 8 else 0
                       for p, q in zip(old.head, b.head))
        return first < .9 < last

    def read(self, rgb):
        """Clean picture of the game, 1440 high. Returns (board, plan) or None."""
        b = self.reader.look(rgb)
        bad = self.reader.hidden(rgb, b)
        old = self.board
        # after "Close Temple" the cards come first and the rooms vanish one by one, in red light: wait for the end
        burns = self.reader.fire(rgb)
        if burns or old is not None and old.shut and not b.shut:
            self.quiet = self.quiet or [None, 0]
        if old is not None and old.shut != b.shut:
            old = self.board = self.last = self.sig = None        # opened or closed: everything from the start
            self.tries = 0
        if self.quiet is not None:
            now = b.r[:], b.m[:]
            self.quiet = [now, self.quiet[1] + 1 if now == self.quiet[0] and not burns else 0]
            self.waits += 1
            if self.quiet[1] < 5 and self.waits < 60:
                return None
            self.quiet, self.waits = None, 0
        self.tries += 1
        if old is not None and self.last and self.last[1].reward is None and not any(c[0] in ("K", "O") for c in b.cards):
            # while the window is open the board changes only by the cards and medallions you use
            new = [i for i in range(N) if b.r[i] and not old.r[i] and b.r[i] != "?"]
            gone = [i for i in range(N) if old.r[i] and not b.r[i]]
            cards = len(old.cards) - len(b.cards)
            medals = len(old.medals) - len(b.medals)
            laid = not cards and not new and len(old.slots - b.slots) == 1 and self._fewer(old, b)
            burnt = sum(c[0] == "SR" for c in old.cards) - sum(c[0] == "SR" for c in b.cards)
            rolled = (not cards and not new and not gone and bad <= 2 and any(m[0] == "M4" for m in old.medals)
                      and not any(m[0] == "M4" for m in b.medals) and all(c[0] in NEEDS or c[0] == "SR" for c in b.cards)
                      and sorted(c[:2] for c in b.cards) != sorted(c[:2] for c in old.cards))    # Puhuarte's medallion
            if laid:
                q = old.copy()             # a medallion laid on a room that already stands
                q.medals, q.held, q.slots = self._moved(old, b), b.held, b.slots
                q.plus, q.head, q.locks, q.level = b.plus or old.plus, b.head, old.locks | b.locks, {**old.level, **b.level}
                b, bad = q, 0
            elif rolled:
                pass
            elif not cards and not new:
                self.away = False
                return self.last           # nothing was laid: the same advice, whatever lies over the board
            if laid or rolled:
                pass
            elif burnt == 1 and cards == 1:
                if bad > 2 or len(gone) != 1:
                    if self.tries < 6 or bad > 2:
                        return None
            elif new and len(new) in (cards, cards + max(0, medals)) and cards >= 0:
                now = b.r[:], b.m[:]       # sparks of a card just laid can hide a side of the road: look twice
                if now != self.twice and self.tries < 6:
                    self.twice = now
                    return None
                q = old.copy()             # what is hidden now was seen before
                q.fixed, q.seen = old.fixed, old.seen
                for i in new:
                    q.r[i], q.m[i] = b.r[i], b.m[i]
                for i in range(N):         # a road opens towards the card laid next to it; its sides never close
                    if q.r[i] == "P" == b.r[i]:
                        q.m[i] |= b.m[i]
                paths = [c[1] for c in old.cards if c[0] == "P"]
                for c in b.cards:
                    if c[0] == "P" and c[1] in paths:
                        paths.remove(c[1])
                here = [i for i in new if b.r[i] == "P"]
                if len(paths) == len(here) == 1:
                    q.m[here[0]] |= paths[0]               # this card we have seen well
                for i in range(N):         # a room can change next to a new one
                    if old.r[i] and b.r[i] in ROOMS:
                        q.r[i] = b.r[i]
                q.held, q.slots, q.plus, q.head = b.held, b.slots, b.plus or old.plus, b.head
                q.vaults, q.locks, q.level = b.vaults, old.locks | b.locks, {**old.level, **b.level}
                q.cards, q.medals, q.pick, q.greens, q.scores, q.width = b.cards, b.medals, b.pick, b.greens, b.scores, b.width
                b = q
            elif bad > 2 or self.tries < 6:
                return None
        elif bad > 2 and not b.shut and (old is not None or self.tries < 40):
            return None
        self.tries, self.drawn = 0, []
        self.sig = self._signature(lambda x, y, w, h: rgb[y:y + h, (x if x > 0 else rgb.shape[1] + x):][:, :w])
        if b.cards:                        # only where cards lie: our frames touch the places between them
            ys = [y for _, _, y in b.cards]
            self.sig = {q: v for q, v in self.sig.items() if q[0] == "m" or min(abs(v[2] - y) for y in ys) < 8}
        self.board, self.wait = b, None
        self.away = False
        if old is not None and self.last and (old.r, old.m, old.medals, old.pick, old.greens, [c[:2] for c in old.cards]) == (
                b.r, b.m, b.medals, b.pick, b.greens, [c[:2] for c in b.cards]):
            self.last = b, self.last[1]    # nothing changed: the same advice, not a new one
            return self.last
        b.no = self.no
        self.dead = {j: m for j, m in self.dead.items() if b.r[j] == "P" and not m & ~b.m[j]}
        b.dead = dict(self.dead)
        self.dark = None
        self.good, self.doubt, self.now = set(), None, None
        p = plan(b)
        self._save(rgb, b, p)
        self.last = (b, p) if p and (p.steps or p.path or p.woods or p.more or p.side or p.burn or p.use or p.roll is not None or b.cards) else None
        return self.last

    def _save(self, rgb, b, p):
        """Picture + what was read: for finding mistakes and learning the rules."""
        import json
        from PIL import Image
        try:
            os.makedirs(self.folder, exist_ok=True)
            name = os.path.join(self.folder, time.strftime("%Y%m%d-%H%M%S"))
            Image.fromarray(rgb).save(name + ".jpg", quality=80)
            R, pick = reach(b), next(((c, m) for c, m, y in b.cards if self.reader.chosen(rgb, y)), None)
            data = {"plansza": [[*uv(i), b.r[i], b.m[i], round(b.scores.get(i, 1), 2)] for i in range(N) if b.r[i]],
                    "karty": [[c, m] for c, m, _ in b.cards], "medaliony": [m for m, _, _ in b.medals],
                    "plan": p and [p.title, p.note, [[c, *uv(i)] for c, i in p.steps + p.path + p.more + p.side + p.burn], p.woods]}
            if pick:
                data["wybrana"] = pick
                data["zielone_gra"] = [uv(i) for i in self.reader.greens(rgb)]
                data["zielone_program"] = [uv(i) for i in range(N) if fits(b, R, i, *pick)]
            with open(name + ".json", "w", encoding="utf-8") as f:
                json.dump(data, f)
            old = sorted(f for f in os.listdir(self.folder) if f.endswith((".jpg", ".json")))[:-2 * self.KEEP]
            for f in old:
                os.remove(os.path.join(self.folder, f))
        except Exception as e:
            print("Zapis Temple:", e)
