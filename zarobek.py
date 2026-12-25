"""Zarobek w sesji: różnica między stanem skrzyni na początku i teraz, po cenach z poe.ninja.

Program zna ilości tylko z zakładek, które otworzysz. Czas i pauzę bierze z dziennika gry
(logs/Client.txt): czyta z niego tylko nazwy lokacji, tryb AFK i kwestie handlarza po sprzedaży.
Rozmowy pomija, niczego z dziennika nie zapisuje i nigdzie nie wysyła.
"""
import json
import os
import re
import threading
import time

BREAK = 3600          # a longer break without the game starts a new session
IDLE = 300            # seconds in a hideout or a town after which the time stops
STALE = 1800          # played seconds without a look into the stash
BIG = 0.5             # Divine: a bigger fall is a purchase or an offer, not a loss
SALE = 3.0            # Divine: cash that comes at once after a sale
SALE_SEC = 1800
CASH = ("Divine Orb", "Exalted Orb")
AREA = re.compile(r'Client \d+\] Generating level \d+ area "([^"]+)"')
SOLD = re.compile(r"Client \d+\] (?:Ange: (?:Sold it!|I have a buyer!|Good news)|: Trade accepted\.)")
DEAL = re.compile(r"Client \d+\] (?:Ange: |: Trade accepted\.)")
AFK = re.compile(r"Client \d+\] : AFK mode is now (ON|OFF)")


def resting(area):
    a = area.lower()
    return a.startswith("hideout") or a == "playeratlashideout" or a.endswith("town")


class GameLog:
    """Follows Client.txt. Lines of the chat are never kept."""
    def __init__(self):
        self.path, self.pos = None, 0
        self.area, self.since, self.afk, self.sale, self.deal = None, 0.0, False, 0.0, 0.0

    def follow(self, path):
        if path == self.path or not path or not os.path.isfile(path):
            return
        self.path, self.pos = path, max(0, os.path.getsize(path) - 4_000_000)
        self.area, self.afk = None, False

    def read(self):
        if not self.path:
            return
        size = os.path.getsize(self.path)
        if size < self.pos:
            self.pos = 0                      # a new file
        if size == self.pos:
            return
        with open(self.path, "rb") as f:
            f.seek(self.pos)
            data = f.read()
        end = data.rfind(b"\n") + 1           # the last line may be still half written
        self.pos += end
        for line in data[:end].decode("utf-8", "replace").splitlines():
            m = AREA.search(line)
            if m:
                self.area, self.since, self.afk = m[1], self.when(line), False
                continue
            m = AFK.search(line)
            if m:
                self.afk = m[1] == "ON"
            elif DEAL.search(line):
                self.deal = self.when(line)
                if SOLD.search(line):
                    self.sale = self.deal

    @staticmethod
    def when(line):
        try:
            return time.mktime(time.strptime(line[:19], "%Y/%m/%d %H:%M:%S"))
        except ValueError:
            return time.time()

    def idle(self, now):
        return self.afk or bool(self.area) and resting(self.area) and now - self.since > IDLE


class Zarobek:
    KEEP = ("base", "now", "known", "out", "sold", "rises", "played", "read_at", "read_played", "alive")

    def __init__(self, path, price):
        """price(name) -> value of one item in Divine, or None when it is not known."""
        self.path, self.price = path, price
        self.lock = threading.RLock()
        self.last = None                      # the previous picture of the stash: (tab, counts, free known)
        self.idle, self.sale, self.deal = False, 0.0, 0.0     # deal: the last talk with the trader
        self.now, self.alive = {}, 0.0
        self.saved = 0.0
        self.new()
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
            for k in self.KEEP:
                setattr(self, k, d[k])
        except Exception:
            pass
        self.check_break(time.time())

    # ---------- session ----------
    def new(self, keep=False):
        """keep: count from what lies in the stash now (reset by hand)."""
        with self.lock:
            self.known = {**getattr(self, "known", {}), **{t: dict(c) for t, c in self.now.items()}}
            self.base = {t: dict(c) for t, c in self.now.items()} if keep else {}
            self.now = {t: dict(c) for t, c in self.base.items()}
            self.out, self.sold, self.rises = [], [], []       # [item, quantity, time]
            self.played = self.read_played = 0.0
            self.read_at = time.time() if self.base else 0.0
            self.last = None

    def reset(self):
        self.new(keep=True)
        self.save()

    def check_break(self, now):
        if self.alive and now - self.alive > BREAK:
            self.new()

    def tick(self, now, dt, idle, sale=0.0, deal=0.0):
        """Called every few seconds while the game runs."""
        with self.lock:
            self.check_break(now)
            self.alive, self.idle, self.sale, self.deal = now, idle, max(self.sale, sale), max(self.deal, deal)
            if self.base and not idle:
                self.played += dt
            if now - self.saved > 60:
                self.save()

    def save(self):
        with self.lock:
            self.saved = time.time()
            d = {k: getattr(self, k) for k in self.KEEP}
            try:
                with open(self.path + ".tmp", "w", encoding="utf-8") as f:
                    json.dump(d, f)
                os.replace(self.path + ".tmp", self.path)
            except Exception as e:
                print("Nie zapisałem zarobku:", e)

    # ---------- stash ----------
    def see(self, tab, counts, free_known, fixed, now=None):
        """counts: {name: quantity} of the slots seen now (0 = empty). free_known: all the free slots were read,
        so an item that is not there is really gone. fixed: names with their own slot.
        Counts only after two equal pictures. Returns True when something changed."""
        now = now or time.time()
        with self.lock:
            same = self.last == (tab, counts, free_known)
            self.last = (tab, dict(counts), free_known)
            if not same:
                return False
            first = tab not in self.base
            if first:
                old = self.known.get(tab) if self.played > IDLE else None
                self.base[tab] = dict(old if old is not None else counts)
                self.now[tab] = dict(self.base[tab])
            base, have = self.base[tab], self.now[tab]
            if first and not free_known:
                base["?"] = 1                 # some thing in a free slot has no name yet
            new = dict(counts)
            if free_known:
                for n in have:
                    if n not in new and n not in fixed:
                        new[n] = 0
            changed = first
            for n, q in new.items():
                if n not in have:             # the slot was hidden until now, or a new thing in a free slot
                    base[n] = have[n] = q if n in fixed or base.get("?") else 0
                d = q - have[n]
                if d:
                    changed = True
                    have[n] = q
                    self.move(n, d, now)
            if free_known:
                base.pop("?", None)
            self.read_at, self.read_played = now, self.played
            if changed:
                self.save()
            return changed

    def move(self, n, d, now):
        """Something came or went: loot, a sale, a purchase, or only moved to another place?"""
        one = self.price(n)
        if one is None:
            return
        self.rises = [r for r in self.rises if now - r[2] < 600]
        if d < 0:
            q = -d
            for pile in (self.rises, self.sold):      # taken back what was put in a moment ago
                for r in reversed(pile):
                    if q and r[0] == n and now - r[2] < 600:
                        t = min(q, r[1])
                        r[1] -= t
                        q -= t
                pile[:] = [r for r in pile if r[1] > 0]
            if q * one >= BIG:
                self.out.append([n, q, now])
            return
        for o in reversed(self.out):                  # the same thing is back
            if o[0] == n and (abs(o[1] - d) <= .05 * d or now - o[2] < 180 and d <= o[1]):
                o[1] -= d
                if o[1] <= .05 * d:
                    self.out.remove(o)
                return
        v = d * one
        for o in reversed(self.out if now - self.deal < SALE_SEC else []):     # exchanged: cash for goods, goods for cash
            w = o[1] * (self.price(o[0]) or 0)
            if o[0] != n and (o[0] in CASH or n in CASH) and v >= BIG and .6 * w <= v <= 1.2 * w:
                self.out.remove(o)
                return
        if n in CASH and v >= SALE and now - self.sale < SALE_SEC:
            self.sold.append([n, d, now])
        else:
            self.rises.append([n, d, now])

    # ---------- result ----------
    def result(self, now=None):
        now = now or time.time()
        with self.lock:
            cash = goods = 0.0
            for t, c in self.now.items():
                for n, q in c.items():
                    d = q - self.base[t].get(n, 0)
                    if d:
                        v = d * (self.price(n) or 0)
                        if n in CASH:
                            cash += v
                        else:
                            goods += v
            for pile, sign in ((self.out, 1), (self.sold, -1)):
                for n, q, _ in pile:
                    v = sign * q * (self.price(n) or 0)
                    if n in CASH:
                        cash += v
                    else:
                        goods += v
            sold = sum(q * (self.price(n) or 0) for n, q, _ in self.sold)
            stale = self.played - self.read_played > STALE
            hours = (self.played if stale else self.read_played) / 3600
            total = cash + goods
            return {"on": bool(self.base), "cash": cash, "goods": goods, "total": total, "sold": sold,
                    "rate": total / hours if hours >= 1 / 12 else None, "played": self.played,
                    "idle": self.idle, "stale": stale, "ago": now - self.read_at if self.read_at else None}


def game_log_path(hwnd):
    """The folder of the running game holds logs/Client.txt."""
    import ctypes
    import ctypes.wintypes as wt
    k, pid = ctypes.WinDLL("kernel32", use_last_error=True), wt.DWORD()
    ctypes.windll.user32.GetWindowThreadProcessId(wt.HWND(hwnd), ctypes.byref(pid))
    k.OpenProcess.restype = wt.HANDLE
    h = k.OpenProcess(0x1000, False, pid.value)       # only the right to ask for the name of its file
    if not h:
        return None
    try:
        buf, n = ctypes.create_unicode_buffer(1024), wt.DWORD(1024)
        if not k.QueryFullProcessImageNameW(wt.HANDLE(h), 0, buf, ctypes.byref(n)):
            return None
        return os.path.join(os.path.dirname(buf.value), "logs", "Client.txt")
    finally:
        k.CloseHandle(wt.HANDLE(h))
