"""Zarobek w sesji: różnica między stanem skrzyni na początku i teraz, po cenach z poe.ninja.

Program zna ilości tylko z zakładek, które otworzysz. Czas i pauzę bierze z dziennika gry
(logs/Client.txt): czyta z niego tylko nazwy lokacji, tryb AFK i kwestie handlarza po sprzedaży.
Rozmowy pomija, niczego z dziennika nie zapisuje i nigdzie nie wysyła.
"""
import datetime
import json
import os
import re
import threading
import time

DAY_START = 4         # the day ends at four in the morning: what is earned at night belongs to the evening before
BREAK = 3600          # a longer break without the game starts a new session
IDLE = 300            # seconds in a hideout or a town after which the time stops
STALE = 1800          # played seconds without a look into the stash
BIG = 0.5             # Divine: a bigger fall is a purchase or an offer, not a loss
SALE = 3.0            # Divine: cash that comes at once after a sale
SALE_SEC = 1800
CASH = ("Divine Orb", "Exalted Orb", "Chaos Orb")
EMPTY = 1.5           # seconds: a slot is empty only when it stays so; icons of a tab just opened come one by one
CALM = 2.5            # seconds without a change before the first picture of a tab is taken for its real content
NOTHING = 4           # the same for a tab that looks quite empty
LOADING = 20          # so long a tab may look half empty: after the start of the game its icons come in parts
LATE = 15             # and so long after opening it an icon may still be missing
ORDER_SEC = 7200      # an order on the exchange may take that long
AREA = re.compile(r'Client \d+\] Generating level \d+ area "([^"]+)"')
SOLD = re.compile(r"Client \d+\] (?:Ange: (?:Sold it!|I have a buyer!|Good news)|: Trade accepted\.)")
# the trader in the hideout can look like somebody else: Ange, or a skin from the shop of the game with its own words
_SWORD = r"The Swordmaster: "
_SKIN = r"[^:\]]*(?:Merchant|Syndicate|Shady|Wanderer|Trader)[^:\]]*: "
DEAL = re.compile(r"Client \d+\] (?:Ange: |: Trade accepted\.|" + _SWORD + r"(?!Have you come|Stay a while|Ah\. You return|I remain|Whether by fate|Come\. Let us)|" + _SKIN + ")")
ORDER = re.compile(r"Client \d+\] (?:Ange: (?:Alright, your order is registered|I'll fill that in|I'll post it right away)|" + _SWORD
                   + r"(?:I will see it done|So it shall be|Leave it with me|I shall do my utmost)|" + _SKIN + ")")
AFK = re.compile(r"Client \d+\] : AFK mode is now (ON|OFF)")


def day_of(now=None):
    """The day of play this moment belongs to."""
    return datetime.date.fromtimestamp((now or time.time()) - DAY_START * 3600)


def resting(area):
    a = area.lower()
    return a.startswith("hideout") or a == "playeratlashideout" or a.endswith("town")


def filled(counts):
    return sum(1 for n, q in counts.items() if q and n != "?")


def family(name):
    return re.sub(r"^(?:Lesser|Greater|Perfect) ", "", name)


class GameLog:
    """Follows Client.txt. Lines of the chat are never kept."""
    def __init__(self):
        self.path, self.pos = None, 0
        self.area, self.since, self.afk, self.sale, self.deal = None, 0.0, False, 0.0, 0.0
        self.order, self.visits = 0.0, []     # the last order on the exchange; [(time, area)]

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
                self.visits.append((self.since, self.area))
                continue
            m = AFK.search(line)
            if m:
                self.afk = m[1] == "ON"
            elif DEAL.search(line):
                self.deal = self.when(line)
                if SOLD.search(line):
                    self.sale = self.deal
                elif ORDER.search(line):
                    self.order = self.deal

    @staticmethod
    def when(line):
        try:
            return time.mktime(time.strptime(line[:19], "%Y/%m/%d %H:%M:%S"))
        except ValueError:
            return time.time()

    def idle(self, now):
        return self.afk or bool(self.area) and resting(self.area) and now - self.since > IDLE


class Zarobek:
    KEEP = ("base", "now", "known", "out", "sold", "rises", "played", "read_at", "read_played", "alive", "earn", "due", "booked", "credit")

    def __init__(self, path, price, days_path=None):
        """price(name) -> value of one item in Divine, or None when it is not known."""
        self.path, self.price = path, price
        self.lock = threading.RLock()
        self.last = None                      # the previous picture of the stash: (tab, counts, free known)
        self.gone, self.seen = {}, {}         # (tab, thing) -> since when it looks empty; tab -> the last look
        self.idle, self.sale, self.deal = False, 0.0, 0.0     # deal: the last talk with the trader
        self.now, self.base, self.alive = {}, {}, 0.0
        self.order, self.begun = 0.0, time.time()
        self.opened, self.first = {}, {}      # tab -> since when it is looked at; the first look: [counts, first quantities, calm since]
        self.looked, self.calm = {}, {}       # tab -> what the previous look, and this one, showed without a change
        self.trust = None                     # is "known" still true? Not when somebody played without the program
        self.saved, self.start, self.wait_empty = 0.0, 0.0, EMPTY
        self.earn, self.due = {}, {}          # money still in the shop; money taken from it, not yet in the stash
        self.earn_at, self.earn_last = 0.0, None
        self.days_path, self.days = days_path, {}      # day -> [earnings, sold, seconds of play]
        self.credit = 0.0                     # Divine: cash from the exchange for things not yet seen gone
        self.booked = [0.0, 0.0, 0.0]                 # what of this session is already in the days
        self.new()
        try:
            with open(days_path, encoding="utf-8") as f:
                self.days = {str(k): [float(x) for x in v[:3]] for k, v in json.load(f).items()}
        except Exception:
            pass
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
            for k in self.KEEP:
                if k in d:
                    setattr(self, k, d[k])
        except Exception:
            pass
        self.left = self.alive
        self.repair(path[:-5] + "_poprawka.json")
        self.repair_days()
        self.check_break(time.time())

    def repair(self, path):
        """A correction by hand, read once at the start: {"from", "to": times, "drop": things wrongly taken for bought
        or sold then, "add": [[item, quantity, time]], "base": {tab: {item: quantity}} for a tab that was read as empty}.
        The program saves its own file all the time, so nobody else can."""
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
            os.replace(path, path[:-5] + "_wczytana.json")
            for t, c in d.get("base", {}).items():
                if t in self.base and not any(self.base[t].values()):       # only when that mistake is still there
                    self.base[t].update(c)
            for pile in (self.out, self.rises):
                pile[:] = [o for o in pile if not (o[0] in d.get("drop", ()) and d["from"] <= o[2] <= d["to"])]
            self.out += [list(o) for o in d.get("add", ())]
            self.book()                        # the day too, even when this session is already over
        except Exception:
            pass

    def move_day(self, a, b, part=None):
        """Moves [earnings, sold, seconds] from one day to another; the whole day when part is not given."""
        have = self.days.get(a)
        if have and a != b:
            part = have[:] if part is None else part
            there = self.days.setdefault(b, [0.0, 0.0, 0.0])
            for i in range(3):
                there[i] += part[i]
                have[i] -= part[i]
            if max(map(abs, have)) < 1e-6:
                del self.days[a]

    def repair_days(self):
        """Days written after midnight by an older version, and a correction by hand, read once at the start:
        {"move": [[from day, to day, [earnings, sold, seconds] or null]]}."""
        before, today = json.dumps(self.days), day_of().isoformat()
        for d in [d for d in self.days if d > today]:
            self.move_day(d, today)
        if self.days_path:
            path = self.days_path[:-5] + "_poprawka.json"
            try:
                with open(path, encoding="utf-8") as f:
                    moves = json.load(f)["move"]
                os.replace(path, path[:-5] + "_wczytana.json")
                for a, b, part in moves:
                    self.move_day(a, b, part)
            except Exception:
                pass
        if json.dumps(self.days) != before:
            self.write(self.days_path, self.days)

    # ---------- session ----------
    def new(self, keep=False):
        """keep: count from what lies in the stash now (reset by hand)."""
        with self.lock:
            self.booked = [0.0, 0.0, 0.0]
            self.known = {**getattr(self, "known", {}), **{t: dict(c) for t, c in self.now.items()}}
            self.base = {t: dict(c) for t, c in self.now.items()} if keep else {}
            self.now = {t: dict(c) for t, c in self.base.items()}
            self.out, self.sold, self.rises = [], [], []       # [item, quantity, time]
            self.first, self.credit = {}, 0.0
            self.played = self.read_played = 0.0
            self.read_at = time.time() if self.base else 0.0
            self.last = None

    # ---------- day by day ----------
    def book(self, now=None):
        """What came since the last time goes to the day of today."""
        if not self.base or self.price("Divine Orb") is None:
            return
        r = self.result()
        new = [r["total"], r["sold"], self.read_played]
        if any(abs(a - b) > 1e-6 for a, b in zip(new, self.booked)):
            day = self.days.setdefault(day_of(now).isoformat(), [0.0, 0.0, 0.0])
            for i in range(3):
                day[i] += new[i] - self.booked[i]
            self.booked = new
            self.write(self.days_path, self.days)

    def clear_days(self):
        """Forget the days (a copy stays). This session begins from zero in them too."""
        with self.lock:
            self.book()
            if self.days_path and os.path.exists(self.days_path):
                os.replace(self.days_path, self.days_path[:-5] + time.strftime("_kopia_%Y%m%d-%H%M%S.json"))
            self.days = {}
            self.save()

    def summary(self, now=None):
        """([(date, earnings, sold, seconds)] from the newest, the last 7 days, everything)."""
        with self.lock:
            self.book(now)
            rows = [(datetime.date.fromisoformat(d), *v) for d, v in sorted(self.days.items(), reverse=True)]
        week = day_of(now) - datetime.timedelta(days=6)
        add = lambda part: tuple(sum(r[i] for r in part) for i in (1, 2, 3))
        return rows, add([r for r in rows if r[0] >= week]), add(rows)

    def reset(self):
        self.book()
        self.new(keep=True)
        self.save()

    def check_break(self, now):
        if self.alive and now - self.alive > BREAK:
            self.new()

    def gap(self, visits):
        """Once, after the log was read: was the game played between the last look and the start of the program? Then the
        stash remembered from before is old, and the difference is not what was earned now."""
        with self.lock:
            if self.trust is None:
                self.trust = bool(self.left) and not any(self.left + 120 < v[0] < self.begun - 240 for v in visits)

    def tick(self, now, dt, idle, sale=0.0, deal=0.0, order=0.0):
        """Called every few seconds while the game runs."""
        with self.lock:
            self.check_break(now)
            self.alive, self.idle, self.sale, self.deal = now, idle, max(self.sale, sale), max(self.deal, deal)
            self.order = max(self.order, order)
            if self.base and not idle:
                self.played += dt
            if now - self.saved > 60:
                self.save()

    def save(self):
        with self.lock:
            self.saved = time.time()
            self.book()
            self.write(self.path, {k: getattr(self, k) for k in self.KEEP})

    @staticmethod
    def write(path, data):
        if not path:
            return
        try:
            with open(path + ".tmp", "w", encoding="utf-8") as f:
                json.dump(data, f)
            os.replace(path + ".tmp", path)
        except Exception as e:
            print("Nie zapisałem zarobku:", e)

    # ---------- shop ----------
    def shop(self, money, now=None):
        """What lies in the tab Earnings: {name: quantity}. Counts only after two equal pictures."""
        now = now or time.time()
        with self.lock:
            same, self.earn_last = self.earn_last == money, dict(money)
            if not same:
                return
            self.earn_at = now
            if money != self.earn:
                for n, q in self.earn.items():
                    if q > money.get(n, 0):
                        self.due[n] = self.due.get(n, 0) + q - money.get(n, 0)
                self.earn = dict(money)
                self.save()

    def from_shop(self, n, d, now):
        """How much of this is the money taken from the shop a moment ago."""
        n, got = family(n), 0
        for pile in (self.due, self.earn if now - self.earn_at < 300 else {}):   # he may close it before we see it empty
            q = min(d - got, pile.get(n, 0))
            if q > 0:
                pile[n] -= q
                got += q
                if pile[n] <= 0:
                    del pile[n]
        return got

    # ---------- stash ----------
    def see(self, tab, counts, free_known, fixed, now=None):
        """counts: {name: quantity} of the slots seen now (0 = empty). free_known: all the free slots were read,
        so an item that is not there is really gone. fixed: names with their own slot.
        Counts only after two equal pictures. Returns True when something changed."""
        now = now or time.time()
        with self.lock:
            same = self.last == (tab, counts, free_known)
            self.last = (tab, dict(counts), free_known)
            before, self.seen[tab] = self.seen.get(tab, now), now
            if now - before > 3 or tab not in self.opened:
                self.opened[tab] = now
                self.first.pop(tab, None)
                self.looked[tab] = self.calm.pop(tab, None)
            if now - before > 3:              # not looked at in the meantime: it could go any time since then
                self.gone = {k: t for k, t in self.gone.items() if k[0] != tab}
                self.start = before
            if not same:
                return False
            first = tab not in self.base
            old = self.known.get(tab) or {}
            if first:
                start = self.settled(tab, counts, old, now)
                if start is None:
                    return False
                if old and self.trust is not False and self.played > IDLE:
                    start = old
                self.base[tab] = dict(start)
                self.now[tab] = dict(start)
            base, have = self.base[tab], self.now[tab]
            opened = now - self.opened[tab]
            if self.wait_empty and opened < 60:      # an icon that came later than the others, not loot
                for n, q in counts.items():
                    if q and n in have and not have[n] and not base.get(n) and (tab in self.first) and (opened < LATE or old.get(n)):
                        base[n] = have[n] = q
            if first and not free_known:
                base["?"] = 1                 # some thing in a free slot has no name yet
            new = dict(counts)
            if free_known:
                for n in have:
                    if n not in new and n not in fixed:
                        new[n] = 0
            changed = first
            wait = False
            patience = self.wait_empty
            if patience and filled(have) >= 8 and filled(new) < .6 * filled(have):
                patience = LOADING            # most of the tab gone at once: it is only being drawn
            for n, q in new.items():
                if q == 0 and have.get(n):    # really gone, or only not drawn yet?
                    wait |= now - self.gone.setdefault((tab, n), now) < patience
                else:
                    self.gone.pop((tab, n), None)
            if wait:                          # all the changes together, so that a payment meets what was given for it
                return False
            moves = []
            for n, q in new.items():
                if n not in have:             # the slot was hidden until now, or a new thing in a free slot
                    base[n] = have[n] = q if n in fixed or base.get("?") else 0
                d = q - have[n]
                if d:
                    changed = True
                    have[n] = q
                    moves.append((n, d))
            since, self.start = self.start or before, 0.0
            for n, d in sorted(moves, key=lambda m: m[1] > 0):      # first what went, then what came for it
                self.move(n, d, now, since)
            if free_known:
                base.pop("?", None)
            self.read_at, self.read_played = now, self.played
            if changed:
                self.save()
            return changed

    def settled(self, tab, counts, old, now):
        """The first look at a tab. None: its icons may be still coming. Otherwise what lay there at the beginning:
        for every thing the first quantity seen, so that loot put in at once counts."""
        if not self.wait_empty:
            return dict(counts)
        f = self.first.get(tab)
        if f is None:
            f = self.first[tab] = [dict(counts), {}, now]
        if f[0] != counts:
            f[0], f[2] = dict(counts), now
        for n, q in counts.items():
            if q:
                f[1].setdefault(n, q)
        have, was = filled(counts), filled(old)
        half = was >= 5 and have < .6 * was
        if now - f[2] >= .6 and not half and self.looked.get(tab) == counts:
            need = .6                         # the same as in the previous look
        elif half:
            need = LOADING
        else:
            need = NOTHING if not have else .6 if was >= 5 and have >= .9 * was else CALM
        if now - f[2] >= need:
            return {**counts, **f[1]}
        if now - f[2] >= .6:
            self.calm[tab] = dict(counts)
        return None

    def move(self, n, d, now, since=None):
        """Something came or went: loot, a sale, a purchase, or only moved to another place?"""
        one = self.price(n)
        if one is None:
            return
        if now - self.order > ORDER_SEC:
            self.credit = 0.0
        self.rises = [r for r in self.rises if now - r[2] < ORDER_SEC]
        if d < 0:
            q = -d
            sold = (since or now) <= self.order and now - self.order < ORDER_SEC      # it could go to the exchange
            for pile in (self.rises, self.sold):      # taken back what was put in a moment ago
                for r in reversed(pile):
                    if q and r[0] == n and now - r[2] < 600:
                        t = min(q, r[1])
                        r[1] -= t
                        q -= t
                        if sold and pile is self.rises:
                            self.credit -= t * one     # loot of a moment ago: its price is not in "out"
                pile[:] = [r for r in pile if r[1] > 0]
            if q * one >= BIG:
                if n not in CASH and self.credit > 0 and sold:
                    t = min(q * one, 1.15 * self.credit)       # this tab was not open since: here is what he sold for that cash
                    self.credit -= t / 1.15
                    q -= t / one
                    if q * one < BIG:
                        return
                if n not in CASH and (since or now) <= self.deal:      # sold from a tab opened only after the payment?
                    for r in self.rises:
                        if r[0] in CASH and r[2] >= self.deal and .6 * q * one <= r[1] * self.price(r[0]) <= 1.2 * q * one:
                            self.rises.remove(r)
                            return
                self.out.append([n, q, min(now, since or now)])      # it went between two looks
            return
        for o in reversed(self.out):                  # the same thing is back
            if o[0] == n and (abs(o[1] - d) <= .05 * d or now - o[2] < 180 and d <= o[1]):
                o[1] -= d
                if o[1] <= .05 * d:
                    self.out.remove(o)
                return
            if o[0] == n and now - o[2] < 30:         # back with something more
                self.out.remove(o)
                d -= o[1]
        v, paid = d * one, self.from_shop(n, d, now)
        lost = lambda: sum(o[1] * (self.price(o[0]) or 0) for o in self.out)
        w = lost()
        known = self.exchanged(n, d, now)
        if n in CASH and v >= BIG and not paid and now - self.order < SALE_SEC:
            self.credit += v - (w - lost())
        if known:
            return
        if self.remade(n, d, now):                # what went into it is gone for good: only the difference counts
            self.rises.append([n, d, now])
            return
        if paid:
            self.sold.append([n, paid, now])
            d -= paid
        elif n in CASH and v >= SALE and now - self.sale < SALE_SEC and self.earn_at < self.sale:
            self.sold.append([n, d, now])             # the shop was not seen since that sale: only a guess
            return
        if d > 0:
            self.rises.append([n, d, now])

    def remade(self, n, d, now):
        """One currency made from another: an order on the exchange, three things into one, splinters into a stone."""
        one = self.price(n)
        tab = next((t for t, c in self.now.items() if n in c), None)
        for o in reversed(self.out):
            w = o[1] * (self.price(o[0]) or 0)
            if o[0] == n or w <= 0:
                continue
            came = [r for r in self.rises if r[2] >= o[2] and r[0] != o[0]]
            if o[2] <= self.order and now - o[2] < ORDER_SEC:
                v = (d + sum(r[1] for r in came if r[0] == n)) * one
                if .8 * w <= v <= 1.1 * w:
                    self.out.remove(o)
                    return True
            if n in CASH or o[0] in CASH or o[0] not in self.now.get(tab, {}) or o[2] <= self.deal or now - o[2] > 900:
                continue                          # not from the same tab, or it went to the trader
            count = d + sum(r[1] for r in came if r[0] in self.now[tab])
            splinters = "Splinter" in o[0] and .5 * w <= d * one <= 2 * w
            if family(n) == family(o[0]) or o[1] >= 3 and abs(o[1] - 3 * count) <= 1 or splinters:
                self.out.remove(o)
                return True
        return False

    def exchanged(self, n, d, now):
        """Cash for goods or goods for cash: not a gain, the thing given away was counted before. One payment can be for
        several things at once, and it can come to the stash in several stacks one after another."""
        if now - self.deal >= SALE_SEC:
            return False
        cash, one = n in CASH, self.price(n)
        # first it leaves the stash, then he talks to the trader, then the payment comes: without the talk in between
        # it is loot laid next to something he has just taken out
        gone = [(o, o[1] * (self.price(o[0]) or 0)) for o in self.out
                if o[0] != n and (cash or o[0] in CASH and now - o[2] < 900) and o[2] <= self.deal]
        gone = [g for g in gone if g[1] > 0][-10:][::-1]
        came = [d] + [r[1] for r in reversed(self.rises) if r[0] == n and now - r[2] < 180]
        for k in range(1, min(len(came), 6) + 1):
            v = sum(came[:k]) * one
            if v < BIG:
                continue
            best = None                               # (how many things, how far from the price, which)
            for bits in range(1, 1 << len(gone)):
                part = [g for b, g in enumerate(gone) if bits >> b & 1]
                w = sum(g[1] for g in part)
                low, high = (.6, 1.2) if len(part) == 1 else (.8, 1.15)
                if low * w <= v <= high * w:
                    this = len(part) > 1, abs(v / w - .95), len(part)
                    if best is None or this < best[0]:
                        best = this, part
            if best:
                for o, _ in best[1]:
                    self.out.remove(o)
                return True
        # no such sum, but the trader has just taken these things and paid at least as much: the rest is a gain
        late = [g for g in gone if now - g[0][2] < 900]
        if cash and late and sum(g[1] for g in late) <= 1.15 * d * one:
            for o, _ in late:
                self.out.remove(o)
            return True
        return False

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
            spent = sum(q * (self.price(n) or 0) for n, q, _ in self.out if n in CASH)      # cash taken out for good
            stale = self.played - self.read_played > STALE
            hours = (self.played if stale else self.read_played) / 3600
            total = cash + goods
            return {"on": bool(self.base), "cash": cash, "goods": goods, "total": total, "sold": sold, "spent": spent,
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
