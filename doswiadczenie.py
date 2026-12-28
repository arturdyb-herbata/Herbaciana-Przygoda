# Herbaciana Przygoda: pasek doświadczenia.
# Procent czytamy z paska na dole ekranu, poziom z dziennika gry (Client.txt). Z dziennika bierzemy tu tylko
# wiersze o awansie, śmierci i o tym, że ktoś dołączył do obszaru (po tym poznajemy, które postacie są cudze).

import json
import os
import re
import threading
import time

import numpy as np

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
STILL = 150             # seconds without any experience after which the time stops: he stands
FRESH = 600             # and after which the pace is counted from the beginning
PAUSE = 60              # seconds without experience that end the green part: the next one is another map
FLASH, HURT = 10, 30    # seconds: "Nowy poziom!", the red frame after a death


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

    def area(self, rect):
        k = (rect[3] - rect[1]) / 1440
        c, w, h = (rect[0] + rect[2]) / 2, round(self.HALF * k), round(self.HEIGHT * k)
        return {"left": round(c) - w, "top": rect[3] - h, "width": 2 * w, "height": h}

    def marks(self, light, step, mid):
        i = np.arange(-9, 10)
        on = light[np.round(mid + i * step).astype(int)]
        off = light[np.round(mid + (np.arange(-9, 9) + .5) * step).astype(int)]
        return on.mean() - off.mean(), (on > off.mean() + 3).mean()

    def read(self, img):
        """img: RGB strip from area(). 0.0 - 1.0, or None when the bar is not on the screen."""
        import cv2
        if img.shape[1] != self.width:
            self.step, self.mid, self.width = None, None, img.shape[1]
        a = cv2.resize(img, (2 * self.HALF, self.HEIGHT), interpolation=cv2.INTER_LINEAR).astype(np.float32)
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
        except Exception:
            pass
        self.saved, self.started = 0.0, False

    def new(self):
        self.played, self.gains = 0.0, []        # seconds of play; [(when, part of a level, experience)]
        self.begin = self.top = self.ref = None  # the bar when this map began, the highest before a death, now
        self.prev, self.run = None, 0.0          # where the map before began; what this one gave so far (part of a level)
        self.still, self.fed = 0.0, None         # seconds on a map since the last gain; when that gain was
        self.shown, self.seen = None, 0.0        # last look and its time
        self.pend, self.died, self.maybe = None, 0.0, []
        self.flash, self.took, self.hurt, self.odd = 0.0, None, 0.0, None

    def save(self):
        with self.lock:
            d = {"ver": 2, "me": self.me, "chars": self.chars, "alive": self.alive, "played": self.played, "gains": self.gains[-400:],
                 "begin": self.begin, "top": self.top, "prev": self.prev, "run": self.run}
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

    def fresh(self):
        """Is the gain that comes now the first one after a break? Then the green part starts here."""
        if self.fed is not None and self.alive - self.fed > self.pause():
            self.prev, self.begin, self.run = self.begin, self.ref, 0.0

    def gain(self, part, xp):
        self.gains.append((self.played, part, xp or 0))
        self.still, self.fed = 0.0, self.alive
        while self.gains and self.gains[0][0] < self.played - WINDOW:
            self.gains.pop(0)

    def step(self, now, dt, rest, p, events=()):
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
            if p is None:
                return
            self.seen = self.alive = now
            if self.fed is None:
                self.fed = now
            elif now - self.fed > FRESH and self.gains:        # long without a map: the old pace says nothing now
                self.gains, self.played = [], 0.0
            self.still = 0.0 if rest else self.still + dt
            if not rest and self.still <= STILL:
                self.played += dt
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
            over = self.fed is not None and now - self.fed > self.pause()
            new, old = max(0.0, self.ref - self.begin), max(0.0, self.begin - self.prev)
            return {"lvl": lvl, "p": self.ref, "gain": 0.0 if over else new, "past": new if over else old, "run": self.run, "over": over, "lost": max(0.0, self.top - self.ref),
                    "pace": pace if n else None, "part": part, "left": left, "need": n, "took": self.took,
                    "up": now - self.flash < FLASH, "hurt": now - self.hurt < HURT}
