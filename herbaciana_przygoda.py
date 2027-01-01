# Herbaciana Przygoda (dawniej PoE2 Runeshape Overlay): nakładka z cenami do Path of Exile 2
# Gdy w grze otworzysz okno "Runeshape Combinations" (albo inne okno z listą nagród
# typu "1x Nazwa"), program sam je wykrywa, odczytuje tekst (OCR Windows), szuka cen
# na poe.ninja i obok każdej nagrody rysuje cenę z ikoną Exalta albo Divine:
# najlepsza w zielonej ramce, pozostałe w czerwonej. Po zamknięciu okna ceny znikają.
# Dodatki: trend ceny z ostatniej doby, cena za sztukę, alarm przy drogiej nagrodzie,
# licznik sesji, ranking dropów, ikona w zasobniku Windows i skrót do trade.
# Program NIE wysyła żadnych klawiszy ani kliknięć do gry. Tylko patrzy na ekran i rysuje.

import os
import sys

if sys.stdout is None or sys.stderr is None:      # started without the black window: messages go to program.log
    try:
        sys.stdout = sys.stderr = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "program.log"),
                                       "w", encoding="utf-8", buffering=1)
    except Exception:
        pass

import asyncio
import csv
import ctypes
import datetime
import difflib
import json
import platform
import queue
import re
import threading
import time
import tkinter as tk
import urllib.parse
import urllib.request
import webbrowser

import numpy as np
from PIL import Image

import aktualizacja
import doswiadczenie
import razem_z_gra
import skrzynia
import swiatynia
import wyglad
import zarobek

VERSION = "1.9.50"
PAGE = "https://arturdyb-herbata.github.io/Herbaciana-Przygoda/"
RELEASES = "https://api.github.com/repos/arturdyb-herbata/Herbaciana-Przygoda/releases/latest"

# ===== USTAWIENIA =====
LEAGUE = "Conquerors of Wraeclast"
# Skróty domyślne; własne ustawiasz w oknie ustawień, zakładka „Klawisze”
HOTKEY = "f7"              # pokaż / ukryj ceny ręcznie
TRADE_HOTKEY = "ctrl+f7"   # otwórz trade dla najlepszej nagrody z ostatniego okna
RUNES_HOTKEY = "shift+f7"  # menu: runy do omijania
SETTINGS_HOTKEY = "shift+f8"   # okno ustawień
MONEY_HOTKEY = "alt+["      # zarobek i licznik Expedition
DAYS_HOTKEY = "alt+]"      # zarobek dzień po dniu
SESSION_HOTKEY = "alt+\\"   # przegląd sesji w jednym oknie
STATS_HOTKEY = "alt+f7"    # pokaż ranking 5 najlepszych nagród
AUTO_DETECT = True         # sam wykrywaj okno nagród (False = tylko klawisz)
LEFT = 0.42                # nagrody otwierają się z lewej: tyle szerokości gry wystarczy sprawdzać
CHECK_EVERY_SEC = 0.5      # jak często sprawdzać, czy okno jest otwarte
HIDE_AFTER_SEC = 20        # przy ręcznym F7: ile sekund ceny zostają na ekranie
PRICE_REFRESH_MIN = 20     # co ile minut odświeżać ceny z poe.ninja (w tle)
# Fragment ekranu do odczytu (ułamki szerokości/wysokości): lewo, góra, prawo, dół.
SCAN_REGION = (0.03, 0.03, 0.80, 0.90)
# Od jakiej wartości (w Divine) pokazywać cenę w Divine zamiast w Exaltach.
DIV_THRESHOLD = 1.0
# Co ile minut pytać GitHub o nową wersję programu.
NEWS_MIN = 30
# Trend pokazuje się, gdy cena zmieniła się w ciągu doby o co najmniej tyle procent.
TREND_MIN_PCT = 3
# Poniższe wartości to tylko domyślne; zmieniasz je w oknie ustawień (Shift+F8)
# (zapisują się w settings.json).
DEFAULTS = {
    "enabled": True,        # overlay włączony
    "sell_factor": 0.85,    # cena sprzedażowa = 85% ceny z poe.ninja
    "low_volume_div": 0.3,  # gwiazdka (*), gdy obrót mniejszy niż tyle Divine
    "alert_div": 1.0,       # dźwięk, gdy najlepsza nagroda >= tyle Divine (0 = wyłączony)
    "show_hud": True,       # pasek zarobku na górze ekranu
    "bar_short": False,     # krótki pasek zarobku
    "xp": False,            # pasek doświadczenia: poziom, tempo i czas do następnego
    "volume": 0.1,          # głośność alarmu (0.1 - 1.0)
    "charms": True,         # licznik użyć charmów
    "stash": True,          # ceny w skrzyni
    "temple": True,         # podpowiedzi w Temple
    "temple_want": "lineage",  # nagroda Architekta: lineage / waluta / "" (bez podpowiedzi)
    "hud_place": "center",  # pasek zarobku: left / center / right
    "hide_covered": True,   # chowaj nakładkę, gdy inne okno zasłania grę
    "news": True,           # powiadom o nowej wersji
    "with_game": False,     # włączaj i wyłączaj program razem z grą
    "ver": 2,               # wersja ustawień (nie zmieniaj)
    "avoid": ["Bloodletting"],  # runy do omijania (menu Shift+F7)
    "keys": {},             # własne skróty: {"settings": "alt+."}
    "today_reset": "",      # od kiedy liczyć "Dziś" (ustawia reset licznika)
}
# ======================

EXCHANGE_TYPES = [
    "Currency", "Fragments", "Abyss", "UncutGems", "LineageSupportGems", "Essences",
    "SoulCores", "Idols", "Runes", "Ritual", "Expedition", "Breach",
    "Verisium", "Forgemarks", "Delirium",
]
UA = {"User-Agent": "Herbaciana-Przygoda-PoE2/" + VERSION}
HERE = os.path.dirname(os.path.abspath(__file__))
SETTINGS_FILE = os.path.join(HERE, "settings.json")
HISTORY_FILE = os.path.join(HERE, "historia.csv")
PRICES_FILE = os.path.join(HERE, "ceny.json")
MONEY_FILE = os.path.join(HERE, "zarobek.json")
DAYS_FILE = os.path.join(HERE, "zarobek_dni.json")
XP_FILE = os.path.join(HERE, "doswiadczenie.json")


def save_json(path, data):
    """Written next to the file and swapped in, so a crash never leaves half a file."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


GREEN = "#3ddc6a"
RED = "#ff4d4d"
GREY = "#9a9a9a"
GOLD = "#e8c779"
UP = "#4fc3f7"     # trend w górę
DOWN = "#ffa040"   # trend w dół
DANGER = "#ff2a2a" # groźna runa
BOX = "#120e0b"


# ---------- settings ----------
class Settings:
    def __init__(self):
        self.d = dict(DEFAULTS)
        try:
            with open(SETTINGS_FILE, encoding="utf-8") as f:
                old = json.load(f)
            if old.get("ver", 1) < 2 and old.get("volume") == 1.0:
                old["volume"] = DEFAULTS["volume"]     # 100% was only the old default
            old["ver"] = DEFAULTS["ver"]
            self.d.update({k: v for k, v in old.items() if k in DEFAULTS})
        except Exception:
            pass

    def __getitem__(self, k):
        return self.d[k]

    def set(self, k, v):
        self.d[k] = v
        try:
            save_json(SETTINGS_FILE, self.d)
        except Exception as e:
            print("Nie zapisałem ustawień:", e)


SET = Settings()


# ---------- prices ----------
def day_change(sparkline):
    """poe.ninja sparkline: cumulative % change over 7 days. Returns last-day % change."""
    try:
        d = [x for x in (sparkline or {}).get("data", []) if x is not None]
        if len(d) < 2:
            return None
        a, b = 1 + d[-2] / 100, 1 + d[-1] / 100
        if a <= 0:
            return None
        return (b / a - 1) * 100
    except Exception:
        return None


GRADES = ("lesser", "greater", "perfect", "ancient")


def same_grade(a, b):
    def grade(t):
        return re.findall(r"\b\d+\b", t), [bool(difflib.get_close_matches(g, t.split(), 1, 0.8)) for g in GRADES]
    return grade(a) == grade(b)


# ten shards make one orb, so a shard is never worth more than a tenth of it
SHARDS = {"regal shard": "regal orb", "transmutation shard": "orb of transmutation",
          "chance shard": "orb of chance", "artificer's shard": "artificer's orb"}


class Prices:
    def __init__(self):
        self.items = {}        # lower name -> value in divine
        self.names = {}        # lower name -> display name
        self.vol = {}          # lower name -> traded volume in divine
        self.trend = {}        # lower name -> % change in last day
        self.ids = {}          # lower name -> exchange id (for trade link)
        self.pics = {}         # display name -> picture address (free slots in the stash)
        self.art = {}          # lower name -> picture address, gems too (lists of rewards)
        self.ex_rate = 0.0     # exalted per divine
        self.chaos_rate = 0.0  # chaos per divine
        self.parts = {}        # category -> what poe.ninja sent last
        self.lock = threading.Lock()

    def _get(self, url):
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.loads(r.read().decode("utf-8"))

    def refresh(self):
        """Download all categories at once; a category that fails keeps its last prices."""
        from concurrent.futures import ThreadPoolExecutor
        lg = urllib.parse.quote_plus(LEAGUE)

        def one(t):
            try:
                j = self._get(f"https://poe.ninja/poe2/api/economy/exchange/current/overview?league={lg}&type={t}")
            except Exception:
                return t, None
            id2name = {i["id"]: i["name"] for i in j.get("items", [])}
            rows = [[id2name[x["id"]], float(x["primaryValue"]), float(x.get("volumePrimaryValue") or 0),
                     day_change(x.get("sparkline")), x["id"]]
                    for x in j.get("lines", []) if x.get("id") in id2name and x.get("primaryValue") is not None]
            art = {i["name"]: i["image"] for i in j.get("items", []) if i.get("image")}
            pics = {} if t in ("UncutGems", "LineageSupportGems") else art
            return t, {"rows": rows, "pics": pics, "art": {} if pics else art, "rates": (j.get("core") or {}).get("rates") or {}}
        with ThreadPoolExecutor(5) as pool:
            got = {t: d for t, d in pool.map(one, EXCHANGE_TYPES) if d and d["rows"]}
        if got:
            self.parts.update(got)
            self._use(self.parts)
            try:
                save_json(PRICES_FILE, {"league": LEAGUE, "time": time.time(), "parts": self.parts})
            except Exception as e:
                print("Nie zapisałem cen:", e)
        return len(got)

    def load(self):
        """Prices from the last time, so the program works at once (and without the internet)."""
        try:
            with open(PRICES_FILE, encoding="utf-8") as f:
                d = json.load(f)
            if d["league"] == LEAGUE:
                self.parts = d["parts"]
                self._use(self.parts)
                return time.time() - d["time"]
        except Exception:
            pass
        return None

    def _use(self, parts):
        items, names, vol, trend, ids, pics, art = {}, {}, {}, {}, {}, {}, {}
        rate = crate = 0.0
        for d in list(parts.values()):
            rate = float(d["rates"].get("exalted") or rate)
            crate = float(d["rates"].get("chaos") or crate)
            pics.update(d["pics"])
            art.update({n.lower(): u for n, u in {**d["pics"], **d.get("art", {})}.items()})
            for n, v, volume, change, i in d["rows"]:
                k = n.lower()
                items[k], names[k], vol[k], trend[k], ids[k] = v, n, volume, change, i
        for shard, orb in SHARDS.items():      # almost nobody trades shards, so one odd offer makes the price
            if shard in items and orb in items and items[shard] > items[orb] / 10:
                items[shard], trend[shard] = items[orb] / 10, None
        for name, r in (("Divine Orb", 1.0), ("Exalted Orb", rate), ("Chaos Orb", crate)):
            if r:
                items.setdefault(name.lower(), 1.0 / r)
                names.setdefault(name.lower(), name)
        with self.lock:
            if items:
                self.items, self.names, self.vol, self.trend, self.ids, self.pics, self.art = items, names, vol, trend, ids, pics, art
            self.ex_rate = rate or self.ex_rate
            self.chaos_rate = crate or self.chaos_rate

    def full(self, name):
        """Full poe.ninja price of one item in exalted (exact name only), or None."""
        with self.lock:
            v = self.items.get((name or "").lower())
            return v * self.ex_rate if v is not None and self.ex_rate else None

    def div(self, name):
        """The same in divine."""
        with self.lock:
            return self.items.get((name or "").lower())

    def ensure_fresh(self):
        if not self.items:
            self.refresh()

    def start_background(self, ready=None):
        def loop():
            while True:
                n = 0
                try:
                    n = self.refresh()
                    print(time.strftime("%H:%M"), f"ceny odświeżone, kategorie: {n} z {len(EXCHANGE_TYPES)}")
                    if n and ready:
                        ready()
                except Exception as e:
                    print("Odświeżanie cen nie powiodło się:", e)
                time.sleep(PRICE_REFRESH_MIN * 60 if n else 60)      # no internet: try again soon
        threading.Thread(target=loop, daemon=True).start()

    def lookup(self, name):
        """Returns dict(name, ex, low, trend, id) with sell value in exalted, or None."""
        key = name.lower().strip()
        with self.lock:
            if not self.items or not self.ex_rate:
                return None
            for k in (key, re.sub(r"\s*\(level \d+\)\s*$", "", key)):
                if k not in self.items:
                    # a misread letter is fine, another level or tier (Lesser / Greater / Perfect) is another item
                    m = [x for x in difflib.get_close_matches(k, self.items.keys(), n=8, cutoff=0.86)
                         if same_grade(k, x)]
                    if not m:
                        continue
                    k = m[0]
                base = k in ("divine orb", "exalted orb", "chaos orb")
                return {
                    "name": self.names[k],
                    # Divine, Exalted and Chaos are money already: nothing to sell, so full value
                    "ex": self.items[k] * self.ex_rate * (1.0 if base else SET["sell_factor"]),
                    "low": (k in self.vol and self.vol[k] < SET["low_volume_div"] and not base),
                    "trend": None if base else self.trend.get(k),
                    "id": self.ids.get(k),
                }
        return None


# ---------- parsing reward lines ----------
QTY_RE = re.compile(r"^\W*([0-9lIi|!Oo]{1,2})\s*[xX×*]\s*([A-Za-z].+?)[\s|.,:;'\"]*$")
# same, but anywhere in the line (OCR sometimes reads the rune icons as junk in front)
QTY_ANY_RE = re.compile(r"(?<![\dA-Za-z])([\dIlO]{1,2})\s?[xX×]\s+([A-Z][A-Za-z'\- ]+?(?:\(Level \d+\))?)[\s|.,:;'\"]*$")
GEM_RE = re.compile(r"(Skill\s*Level\s*\d+\s*[:;]|Support\s*[:;]|Skill\s*[:;])\s*([A-Za-z].+?)[\s|.,]*$", re.I)
# fallback when the icon right next to the text eats the start ("kill Level 20: ...", "#ill Leve1 2O: ...")
GEM_LOOSE_RE = re.compile(r"(?:ill|kill|l)?\s*Lev\w{0,3}\s*[\dOoIl]{1,2}\s*[:;.,]?\s+([A-Z][A-Za-z' \-]{3,}?)[\s|.,]*$")
UNIQUE_RE = re.compile(r"^\W*(Rare\s+)?[UL][nri]{1,2}[il1|!í]?[qgp]u[eo]\s+([A-Za-z][A-Za-z ]{2,})\W*$", re.I)
SPECIAL = ("verisium pile", "unique jewellery", "unique jewelry")


def parse_reward(text):
    """Returns (qty, name, kind) or None. kind: 'item' | 'gem' | 'special'."""
    t = text.replace("’", "'").replace("`", "'").strip()
    m = QTY_RE.match(t)
    if m:
        q = m.group(1).translate(str.maketrans("lIi|!Oo", "1111100"))
        return (int(q) if q.isdigit() and int(q) > 0 else 1), m.group(2).strip(), "item"
    m = QTY_ANY_RE.search(t)
    if m:
        q = m.group(1).translate(str.maketrans("IlO", "110"))
        if q.isdigit() and int(q) > 0:
            return int(q), m.group(2).strip(), "item"
    m = GEM_RE.search(t)
    if m:
        return 1, m.group(2).strip(), "gem"
    m = GEM_LOOSE_RE.search(t)
    if m and "(" not in t:
        return 1, m.group(1).strip(), "gem"
    low = t.lower().strip(" |.,")
    m = UNIQUE_RE.search(t)
    if m:                                      # "Unique Helmet", "Rare Unique Item": the game does not say which one
        return 1, ("Rare " if m.group(1) else "") + "Unique " + m.group(2).strip().title(), "special"
    for sp in SPECIAL:
        if low.endswith(sp):
            return 1, sp.title(), "special"
    return None


def fmt_stash(v):
    return f"{v:.0f}" if v >= 10 else f"{v:.1f}" if v >= 1 else f"{v:.2f}"


def fmt(v):
    return f"{v:.0f}" if v >= 10 else f"{v:.1f}"


def evaluate(lines, prices):
    """lines: list of (text, x, y, w, h). Returns list of dicts with price and color."""
    rows = []
    for text, x, y, w, h in lines:
        p = parse_reward(text)
        if not p:
            continue
        qty, name, kind = p
        info = prices.lookup(name) if kind == "item" else None
        rows.append({"text": text, "x": x, "y": y, "w": w, "h": h, "qty": qty, "kind": kind,
                     "name": info["name"] if info else name,
                     "ex": info["ex"] * qty if info else None,
                     "low": bool(info and info["low"]),
                     "trend": info["trend"] if info else None,
                     "id": info["id"] if info else None})
    if len(rows) >= 2:
        rights = sorted(r["x"] + r["w"] for r in rows)
        right = rights[len(rights) // 2]
        hs = sorted(r["h"] for r in rows)
        hmed = hs[len(hs) // 2]
        used = {(r["x"], r["y"]) for r in rows}
        for text, x, y, w, h in lines:
            if (x, y) in used or abs(x + w - right) > max(12, hmed) or not (0.7 * hmed < h < 1.5 * hmed):
                continue
            name = text.replace("’", "'").strip(" |.,:;")
            if re.search(r"[:;]", name):
                gem = re.split(r"[:;]", name)[-1].strip()
                if len(gem) >= 4:
                    rows.append({"text": text, "x": x, "y": y, "w": w, "h": h, "qty": 1, "kind": "gem",
                                 "name": gem, "ex": None, "low": False, "trend": None, "id": None})
                continue
            if not re.match(r"^[A-Z][A-Za-z' \-]+(\(Level \d+\))?$", name) or len(name) < 5:
                continue
            info = prices.lookup(name)
            rows.append({"text": text, "x": x, "y": y, "w": w, "h": h, "qty": 1, "kind": "item",
                         "name": info["name"] if info else name,
                         "ex": info["ex"] if info else None,
                         "low": bool(info and info["low"]),
                         "trend": info["trend"] if info else None,
                         "id": info["id"] if info else None})
    known = [r["ex"] for r in rows if r["ex"] is not None]
    best = max(known) if known else None
    for r in rows:
        r["best"] = False
        if r["ex"] is None:
            r["color"], r["label"] = GREY, ("gem ?" if r["kind"] == "gem" else "?")
            continue
        r["best"] = best is not None and abs(r["ex"] - best) < 1e-9
        r["color"] = GREEN if r["best"] else RED
        ex = r["ex"]
        if prices.ex_rate and ex >= prices.ex_rate * DIV_THRESHOLD:
            div = ex / prices.ex_rate
            r["label"], r["icon"] = "~" + fmt(div), "divine"
            unit = div / r["qty"]
        else:
            r["label"], r["icon"] = "~" + fmt(ex), "exalt"
            unit = ex / r["qty"]
        if r["low"]:
            r["label"] += "*"
        r["unit"] = f"({r['qty']}×{fmt(unit)})" if r["qty"] > 1 else ""
        t = r["trend"]
        r["trend_txt"] = ""
        if t is not None and abs(t) >= TREND_MIN_PCT:
            r["trend_txt"] = f"{'▲' if t > 0 else '▼'}{abs(t):.0f}%"
    return rows


# ---------- history (licznik sesji i ranking) ----------
class History:
    def __init__(self):
        self.session_count = 0
        self.session_div = 0.0
        self.waiting = []          # rows not yet in the file

    def add(self, row, ex_rate):
        if not row or row.get("ex") is None or not ex_rate:
            return
        div = row["ex"] / ex_rate
        self.session_count += 1
        self.session_div += div
        now = datetime.datetime.now()
        self.waiting.append([now.strftime("%Y-%m-%d"), now.strftime("%H:%M:%S"), row["name"], row["qty"],
                             f"{row['ex']:.1f}".replace(".", ","), f"{div:.3f}".replace(".", ",")])
        self.flush()

    def flush(self):
        """Excel locks the file while it is open there: the rows wait and go in later."""
        if not self.waiting:
            return
        new = not os.path.exists(HISTORY_FILE)
        try:
            with open(HISTORY_FILE, "a", newline="", encoding="utf-8-sig" if new else "utf-8") as f:
                w = csv.writer(f, delimiter=";")
                if new:
                    w.writerow(["data", "godzina", "nagroda", "ilosc", "exalted", "divine"])
                w.writerows(self.waiting)
            self.waiting = []
        except Exception as e:
            print("Historia poczeka (plik otwarty w Excelu?):", e)

    def _rows(self):
        """Rows as [date, time, name, quantity, exalted, divine as a number]; broken ones are skipped."""
        try:
            with open(HISTORY_FILE, encoding="utf-8-sig") as f:
                r = list(csv.reader(f, delimiter=";"))[1:]
        except Exception:
            r = []
        out = []
        for x in r + self.waiting:
            try:
                out.append([*map(str, x[:5]), float(str(x[5]).replace(",", ".").replace("\xa0", "").strip())])
            except (IndexError, ValueError):
                pass
        return out

    def today(self):
        d, h = zarobek.day_of(), f"{zarobek.DAY_START:02}:00:00"      # the day lasts until four in the morning
        since = max(SET["today_reset"], f"{d} {h}")
        end = f"{d + datetime.timedelta(days=1)} {h}"
        rows = [x for x in self._rows() if since <= f"{x[0]} {x[1]}" < end]
        return len(rows), sum(x[5] for x in rows)

    def reset_session(self):
        self.session_count, self.session_div = 0, 0.0

    def reset_today(self):
        self.reset_session()
        SET.set("today_reset", datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

    def clear_all(self):
        self.reset_today()
        self.waiting = []
        if os.path.exists(HISTORY_FILE):
            stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
            os.replace(HISTORY_FILE, os.path.join(HERE, f"historia_kopia_{stamp}.csv"))

    def last(self, n):
        """The newest first."""
        return sorted(self._rows(), key=lambda x: (x[0], x[1]), reverse=True)[:n]

    def top(self, n=5):
        rows = self._rows()
        rows.sort(key=lambda x: x[5], reverse=True)
        return rows[:n]


# ---------- currency icons (28x28 PNG, base64) ----------


# ---------- screen + OCR (Windows) ----------
def bar_rows(img, share=1.0):
    """Cheap check: how many rows of the (downscaled) image are mostly the light
    parchment colour of reward bars. The open reward window gives many such rows."""
    small = img.resize((round(240 * share), max(1, int(240 * share * img.height / img.width))), Image.NEAREST)
    a = np.asarray(small, dtype=np.int16)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    m = (r > 155) & (r >= g) & (g >= b) & ((r - b) > 14) & ((r - b) < 65) & ((r - g) < 30)
    rows = m.mean(axis=1) > 0.25 / share   # share: this picture is only the left part of the game
    return int(rows.sum())

def bar_boxes(img):
    """The reward bars one by one: [(left, top, right, bottom)] in the picture of the scan region."""
    k = img.height / 1252                      # 1252: height of the scan region at game height 1440
    a = np.asarray(img.convert("RGB"), dtype=np.int16)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    m = (r > 150) & (r >= g) & (g >= b) & ((r - b) > 10) & ((r - b) < 70)
    wide = round(340 * k)
    if m.shape[1] <= wide:
        return []
    c = np.pad(np.cumsum(m, axis=1, dtype=np.int32), ((0, 0), (1, 0)))
    part = c[:, wide:] - c[:, :-wide]          # how much parchment there is in every piece of that width
    on = np.append(part.max(axis=1) > 0.6 * wide, False)
    out, top = [], None
    for y, o in enumerate(on):
        if o and top is None:
            top = y
        elif not o and top is not None:
            if 34 * k < y - top < 130 * k:
                x = int(part[top:y].sum(axis=0).argmax())
                cols = np.flatnonzero(m[top:y].mean(axis=0) > 0.4)
                cols = cols[(cols >= x) & (cols < x + wide + 420 * k)]
                gaps = np.flatnonzero(np.diff(cols) > 14 * k)
                right = int(cols[gaps[0]] if len(gaps) and cols[gaps[0]] > x + wide * .9 else cols[-1])
                out.append((x, top, right + 1, y))
            top = None
    if len(out) > 1:                           # one window: the same right edge
        mid = sorted(q[2] for q in out)[len(out) // 2]
        out = [(q[0], q[1], mid, q[3]) for q in out if abs(q[2] - mid) < 40 * k]
    return out


def bars_moved(old, new, k):
    """How far the reward window went between two pictures: (dx, dy) of its bars, or None when they cannot be
    compared. A bar may be missing (a description lies over it): the shift that fits the most bars counts."""
    best = None
    for a in old:
        for b in new:
            dy = b[1] - a[1]
            pairs = [(p, q) for p in old for q in new if abs(q[1] - p[1] - dy) <= 3 * k and abs(q[3] - p[3] - dy) <= 5 * k]
            if best is None or (len(pairs), -abs(dy)) > best[0]:
                best = (len(pairs), -abs(dy)), pairs
    if best is None or len(best[1]) < max(2, .6 * min(len(old), len(new))):
        return None
    mid = lambda v: sorted(v)[len(v) // 2]
    return mid([q[2] - p[2] for p, q in best[1]]), mid([q[1] - p[1] for p, q in best[1]])


def bars_fit(old, new, k):
    """Where a point of the old picture is in the new one: (size, right, down), new = old * size + shift, or None.
    The window grows while it opens, so its bars may also stand at other distances than before."""
    if old and len(old) == len(new):
        a, b = [(q[1] + q[3]) / 2 for q in old], [(q[1] + q[3]) / 2 for q in new]
        size = (b[-1] - b[0]) / (a[-1] - a[0]) if len(a) > 1 else 1.0
        down = b[0] - a[0] * size
        if .8 < size < 1.25 and all(abs(x * size + down - y) <= 3 * k for x, y in zip(a, b)) \
                and all(abs((p[3] - p[1]) * size - (q[3] - q[1])) <= 6 * k for p, q in zip(old, new)):
            return size, new[0][2] - old[0][2] * size, down
    gone = bars_moved(old, new, k)
    return (1.0, *gone) if gone else None


def standing(img, ox, oy):
    """(img, ox, oy, bars): the window may still be sliding in, so wait a moment until its bars stand."""
    at = bar_boxes(img)
    for _ in range(6):
        time.sleep(.08)
        img, ox, oy = capture_primary()
        was, at = at, bar_boxes(img)
        if at == was:
            break
    return img, ox, oy, at


def bar_text(img, box):
    """The name in one bar, dark on white, without its underline: (picture, x, y, w, h) or None.
    Windows reads underlined words ("Unique") as rubbish and spoils the lines around them too."""
    k = img.height / 1252
    x1, y0, y1 = box[2] - round(5 * k), box[1] + round(5 * k), box[3] - round(5 * k)
    x0 = max(0, x1 - round(560 * k))
    a = np.asarray(img.crop((x0, y0, x1, y1)).convert("L"), dtype=np.float32)
    paper = float(np.median(a[:, a.shape[1] // 2:]))
    dark = a < paper * 0.62
    need = 28 * k                              # a line this long is no letter
    for y in range(dark.shape[0] // 2, dark.shape[0]):
        edge = np.flatnonzero(np.diff(np.pad(dark[y].astype(np.int8), 1)))
        for s, e in zip(edge[::2], edge[1::2]):
            if e - s > need:
                lo, hi = max(0, y - 1), min(a.shape[0], y + 2)
                a[lo:hi, s:e] = paper
    dark = a < paper * 0.62
    cols = np.flatnonzero(dark.sum(axis=0) > 0)
    if len(cols) < 10:
        return None
    gaps = np.flatnonzero(np.diff(cols) > 26 * k)          # left of the name: a wide gap, then the runes
    left = int(cols[gaps[-1] + 1]) if len(gaps) else int(cols[0])
    rows = np.flatnonzero(dark[:, left:].sum(axis=1) > 0)
    if cols[-1] - left < 40 * k or len(rows) < 8 * k:
        return None
    pad = round(6 * k)
    cut = a[max(0, rows[0] - 2):rows[-1] + 3, max(0, left - 3):cols[-1] + 4]
    cut = np.clip((cut - paper * 0.25) / (paper * 0.7) * 255, 0, 255)
    cut = np.pad(cut, 4 * pad, constant_values=255).astype(np.uint8)
    pic = Image.fromarray(cut)
    zoom = max(1.0, 1.5 / k)
    pic = pic.resize((round(pic.width * zoom), round(pic.height * zoom)), Image.BICUBIC).convert("RGB")
    return pic, x0 + left, y0 + int(rows[0]), int(cols[-1]) - left + 1, int(rows[-1] - rows[0]) + 1


def read_rewards(img, ox, oy, prices):
    """(lines, rows) of the reward window. When the whole picture gives less than there are bars,
    the bars that are missing are read one by one."""
    lines = [(t, x + ox, y + oy, w, h) for t, x, y, w, h in ocr_lines(img)]
    rows = evaluate(lines, prices)
    boxes = bar_boxes(img)
    if len(boxes) < 2 or len(rows) >= len(boxes):
        return lines, rows
    try:
        for x0, y0, x1, y1 in boxes:
            inside = [l for l in lines if y0 <= l[2] + l[4] / 2 - oy <= y1 and l[1] - ox < x1]
            if any(y0 <= r["y"] + r["h"] / 2 - oy <= y1 and (r["ex"] is not None or r["kind"] != "item") for r in rows):
                continue
            got = bar_text(img, (x0, y0, x1, y1))
            if not got:
                continue
            pic, x, y, w, h = got
            text = " ".join(t for t, *_ in ocr_lines(pic)).strip()
            if text:
                lines = [l for l in lines if l not in inside] + [(text, x + ox, y + oy, w, h)]
        rows = evaluate(lines, prices)
    except Exception as e:
        print("Nagrody, wiersz po wierszu:", repr(e))
    return lines, rows


def virtual_screen():
    """(x, y, w, h) of the whole desktop (all monitors)."""
    try:
        u = ctypes.windll.user32
        return u.GetSystemMetrics(76), u.GetSystemMetrics(77), u.GetSystemMetrics(78), u.GetSystemMetrics(79)
    except Exception:
        return 0, 0, 1920, 1080


VX, VY, VW, VH = 0, 0, 1920, 1080      # set in main()


def game_rect():
    """Screen rectangle (l, t, r, b) of the Path of Exile 2 window, or None."""
    f = find_game()
    return f[1] if f else None


def game_window():
    """Handle of the real game window, not of a browser with the same title."""
    f = find_game()
    return f[2] if f and f[0] else None


def find_game():
    """(is it the real game, (l, t, r, b), handle) or None."""
    try:
        import ctypes.wintypes as wt
        u = ctypes.windll.user32
        found = []

        @ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
        def cb(hwnd, _):
            if not u.IsWindowVisible(hwnd) or u.IsIconic(hwnd):
                return True
            buf = ctypes.create_unicode_buffer(256)
            u.GetWindowTextW(hwnd, buf, 256)
            cls = ctypes.create_unicode_buffer(256)
            u.GetClassNameW(hwnd, cls, 256)
            if buf.value.strip() in ("Path of Exile 2", "Path of Exile") or cls.value == "POEWindowClass":
                r = wt.RECT()
                u.GetWindowRect(hwnd, ctypes.byref(r))
                c, at = wt.RECT(), wt.POINT(0, 0)        # in a window: the picture alone, without its frame and title
                if u.GetClientRect(hwnd, ctypes.byref(c)) and u.ClientToScreen(hwnd, ctypes.byref(at)) and c.right > 400:
                    r.left, r.top, r.right, r.bottom = at.x, at.y, at.x + c.right, at.y + c.bottom
                if r.right - r.left > 400 and r.bottom - r.top > 300:
                    found.append((cls.value == "POEWindowClass", (r.left, r.top, r.right, r.bottom), hwnd))
            return True

        u.EnumWindows(cb, 0)
        found.sort(key=lambda f: not f[0])         # the real game window before e.g. a browser with the same title
        return found[0] if found else None
    except Exception:
        return None


def game_covered():
    """Is a normal window (browser, folder...) in front of the game and over most of it?"""
    try:
        import ctypes.wintypes as wt
        u = ctypes.windll.user32
        g = game_rect()
        u.GetForegroundWindow.restype = wt.HWND
        h = u.GetForegroundWindow()
        if not g or not h:
            return False
        pid = wt.DWORD()
        u.GetWindowThreadProcessId(wt.HWND(h), ctypes.byref(pid))
        if pid.value == os.getpid():
            return False
        cls, title = ctypes.create_unicode_buffer(256), ctypes.create_unicode_buffer(256)
        u.GetClassNameW(wt.HWND(h), cls, 256)
        u.GetWindowTextW(wt.HWND(h), title, 256)
        if cls.value in ("POEWindowClass", "Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd") or \
                title.value.strip() in ("Path of Exile 2", "Path of Exile"):
            return False
        if u.GetWindowLongW(wt.HWND(h), -20) & 0x80000:       # transparent windows: other overlays
            return False
        r = wt.RECT()
        u.GetWindowRect(wt.HWND(h), ctypes.byref(r))
        w, t = min(r.right, g[2]) - max(r.left, g[0]), min(r.bottom, g[3]) - max(r.top, g[1])
        return w > 0 and t > 0 and w * t > 0.5 * (g[2] - g[0]) * (g[3] - g[1])
    except Exception:
        return False                                          # when unsure, stay visible


def capture_primary(share=1.0):
    """Screenshot of the scan region of the game window (falls back to the primary monitor).
    Returns (image, left, top) with left/top in overlay-canvas coordinates."""
    import mss
    from PIL import Image
    with (getattr(mss, "MSS", None) or mss.mss)() as sct:
        g = game_rect()
        if g:
            mon = {"left": g[0], "top": g[1], "width": g[2] - g[0], "height": g[3] - g[1]}
        else:
            mon = sct.monitors[1]
        l, t, r, b = SCAN_REGION
        box = {"left": mon["left"] + int(mon["width"] * l), "top": mon["top"] + int(mon["height"] * t),
               "width": int(mon["width"] * (r - l) * share), "height": int(mon["height"] * (b - t))}
        shot = sct.grab(box)
        img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
        return img, box["left"] - VX, box["top"] - VY


async def _ocr_async(img):
    from winsdk.windows.media.ocr import OcrEngine
    from winsdk.windows.graphics.imaging import SoftwareBitmap, BitmapPixelFormat, BitmapAlphaMode
    from winsdk.windows.storage.streams import DataWriter

    engine = OcrEngine.try_create_from_user_profile_languages()
    if engine is None:
        raise RuntimeError("Brak języka OCR w Windows (Ustawienia > Czas i język > Język).")
    # grayscale + contrast + 1.5x upscale: much better reading of dark text on parchment
    from PIL import ImageOps
    up = 1.5
    g = ImageOps.autocontrast(img.convert("L"), cutoff=1)
    g = g.resize((int(g.width * up), int(g.height * up)), Image.BICUBIC)
    rgba = g.convert("RGBA")
    # Windows OCR has a max image dimension; scale down if needed
    scale = up
    maxdim = OcrEngine.max_image_dimension
    if max(rgba.size) > maxdim:
        scale = up * maxdim / max(rgba.size)
        rgba = rgba.resize((int(rgba.width * scale), int(rgba.height * scale)))
    writer = DataWriter()
    writer.write_bytes(rgba.tobytes())
    buf = writer.detach_buffer()
    bmp = SoftwareBitmap.create_copy_from_buffer(buf, BitmapPixelFormat.RGBA8, rgba.width, rgba.height,
                                                 BitmapAlphaMode.PREMULTIPLIED)
    result = await engine.recognize_async(bmp)
    out = []
    for line in result.lines:
        words = list(line.words)
        if not words:
            continue
        xs = [w.bounding_rect.x for w in words]
        ys = [w.bounding_rect.y for w in words]
        x2 = [w.bounding_rect.x + w.bounding_rect.width for w in words]
        y2 = [w.bounding_rect.y + w.bounding_rect.height for w in words]
        x, y = min(xs) / scale, min(ys) / scale
        out.append((line.text, x, y, max(x2) / scale - x, max(y2) / scale - y))
    return out


def ocr_lines(img):
    return asyncio.run(_ocr_async(img))


# ---------- runes (monster buffs shown as icons left of a reward) ----------
# You choose which runes to avoid in the menu (Shift+F7 or the tray icon). Every rune icon next to
# a reward is compared by shape with all 33 runes and gets the name of the most similar one.
# name: (short effect for the warning, full description)
RUNES = {
    "Fire": ("dmg od ognia", "Dodatkowe obrażenia od ognia"),
    "Cold": ("dmg od zimna", "Dodatkowe obrażenia od zimna"),
    "Lightning": ("dmg od błyskawic", "Dodatkowe obrażenia od błyskawic"),
    "Volcanic": ("ogień i podpalenia", "Dodatkowe obrażenia od ognia, każde trafienie może podpalić, płonąca ziemia"),
    "Electrocuting": ("porażenia", "Dodatkowe obrażenia od błyskawic, porażenie (electrocute), naelektryzowana ziemia"),
    "Prismatic": ("wszystkie ailmenty", "Każde trafienie może porazić, schłodzić lub podpalić; większe odporności na żywioły"),
    "Tempest": ("nie da się shock/chill", "Nie można ich porazić ani schłodzić, a ich trafienia mocniej rażą i chłodzą"),
    "Toxic": ("trucizna", "Szansa na truciznę przy trafieniu i toksyczne kule po śmierci"),
    "Bloodletting": ("brak leechu", "Nie można z nich leechować życia, same leechują; Corrupted Blood przy trafieniu"),
    "Stone": ("pancerz, odporne na stun", "Pancerz, wyższy próg ogłuszenia, więżą w kamiennym więzieniu"),
    "Adaptive": ("adaptacja", "Uodparniają się na otrzymywane obrażenia (adaptacja)"),
    "Arcane": ("energy shield", "Dodatkowy energy shield, ogłuszająca nova po jego zbiciu"),
    "Protective": ("tarcze", "Co jakiś czas dostają tarcze (Verisium proximity shield)"),
    "Vision": ("odbija klątwy", "Odbijają klątwy, szansa na odbicie shocka i chilla"),
    "Cyclonic": ("exposure, wither", "Trafienia mogą nakładać exposure, armour break i wither"),
    "Momentum": ("szybkie potwory", "Szybszy ruch, nie można ich spowolnić poniżej bazy"),
    "Rage": ("wpadają w szał", "Co jakiś czas wpadają w szał"),
    "Rebirth": ("wskrzeszenie", "Szansa na odrodzenie po śmierci"),
    "Celestial": ("wybuchy po śmierci", "Szansa na wybuch ognia, zimna lub błyskawic po śmierci"),
    "Tidal": ("fale", "Remnant przywołuje fale"),
    "Moon": ("promienie księżyca", "Remnant przywołuje promienie księżyca"),
    "Sky": ("tornada", "Remnant przywołuje tornada żywiołów"),
    "Earth": ("kolce z ziemi", "Remnant przywołuje kolce z ziemi"),
    "Ward": ("runic ward", "Chronione przez runic ward"),
    "Opulent": ("więcej rzadkości", "BONUS: większa rzadkość potworów"),
    "Wisdom": ("więcej expa", "BONUS: więcej doświadczenia"),
    "Life": ("wspólne życie", "Potwory dzielą się życiem"),
    "Bond": ("mocniejsze rare", "Więcej rzadkich potworów z większą liczbą modów, po śmierci mogą przekazać mod"),
    "Soul": ("złączone dusze", "Zjednoczenie dusz (Union of Souls)"),
    "Death": ("łączą się w silniejsze", "Zabite potwory mogą połączyć się w silniejsze"),
    "Oath": ("wzywa sojuszników", "Potwór wzywa sojuszników"),
    "Time": ("wracają jako rzadsze", "Zabite potwory mogą odrodzić się z wyższą rzadkością"),
    "Power": ("wzmocnione", "Wzmocnione potwory (Empowered)"),
}
RUNE_LAYER = {"Opulent": 1, "Wisdom": 2}              # gold and white line in the game; the rest is dark
RUNE_GOOD = ("Opulent", "Wisdom")                      # these help you: marked in green, not as a warning
RUNE_RARE = ("Life", "Bond", "Soul", "Death", "Oath", "Time", "Power")
RUNE_TILE = 48             # size of a rune icon at game height 1440
RUNE_MATCH = 0.57          # how similar a rune must be (0-1); right ones score 0.6-0.93, other things below 0.5
RUNE_PNG = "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"            # line shapes, 33 x (59x59), in the order of RUNES

_rune_tpl = {}


def rune_shapes():
    import base64
    import io
    a = np.asarray(Image.open(io.BytesIO(base64.b64decode(RUNE_PNG))).convert("L"))
    return {n: a[:, i * 59:(i + 1) * 59] for i, n in enumerate(RUNES)}


def rune_templates(size):
    """[(name, layer, template)], margin; the tile's frame is cut off."""
    if size not in _rune_tpl:
        import cv2
        k = round(size * 0.1)
        _rune_tpl[size] = ([(n, RUNE_LAYER.get(n, 0), cv2.resize(s, (size, size), interpolation=cv2.INTER_AREA)
                             [k:size - k, k:size - k].astype(np.float32)) for n, s in rune_shapes().items()], k)
    return _rune_tpl[size]


def _strokes(rgb, size):
    """Pictures of the lines alone: dark ones, gold ones, white ones. Background removed."""
    import cv2
    def lines(a, blur):
        return np.clip(a - cv2.GaussianBlur(a, (0, 0), size * blur), 0, 90)
    dark = 255 - cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
    hi = np.maximum(np.maximum(rgb[..., 0], rgb[..., 1]), rgb[..., 2]).astype(np.float32)
    lo = np.minimum(np.minimum(rgb[..., 0], rgb[..., 1]), rgb[..., 2]).astype(np.float32)
    return lines(dark, 0.19), lines(hi - lo, 0.1), lines(rgb[..., 2].astype(np.float32), 0.08)


def _rune_scores(rgb, size):
    """Best score and rune index for every position."""
    import cv2
    tpls, k = rune_templates(size)
    layers = _strokes(rgb, size)
    best = who = None
    for i, (_, layer, t) in enumerate(tpls):
        r = cv2.matchTemplate(layers[layer], t, cv2.TM_CCOEFF_NORMED)
        if best is None:
            best, who = r, np.zeros(r.shape, np.int16)
        else:
            m = r > best
            best[m], who[m] = r[m], i
    return best, who, k


def find_runes(rgb, tile):
    """Every rune icon in a picture (RGB array) whose icons are `tile` px. Returns [(name, x, y, score)]."""
    import cv2
    small = 24                                        # quick search on a small picture...
    f = small / tile
    g = cv2.resize(rgb, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
    if min(g.shape[:2]) < small:
        return []
    best, _, k = _rune_scores(g, small)
    f48 = RUNE_TILE / tile
    full = rgb if tile == RUNE_TILE else cv2.resize(
        rgb, None, fx=f48, fy=f48, interpolation=cv2.INTER_AREA if f48 < 1 else cv2.INTER_CUBIC)
    out, pad = [], 14
    full = cv2.copyMakeBorder(full, pad, pad, pad, pad, cv2.BORDER_REPLICATE)
    names = list(RUNES)
    for _ in range(300):
        _, v, _, (x, y) = cv2.minMaxLoc(best)
        if v < 0.35:
            break
        d = int(small * 0.6)
        best[max(0, y - d):y + d + 1, max(0, x - d):x + d + 1] = -1
        # ...then name each find at full size
        cx, cy = (x - k) * 2 + pad, (y - k) * 2 + pad
        x0, y0 = max(0, cx - 8), max(0, cy - 8)
        crop = full[y0:cy + RUNE_TILE + 8, x0:cx + RUNE_TILE + 8]
        if min(crop.shape[:2]) < RUNE_TILE:
            continue
        if np.median(crop[8:-8, 8:-8]) < 75:          # icons lie on light parchment, not on the dark frame
            continue
        b2, w2, k2 = _rune_scores(crop, RUNE_TILE)
        _, v2, _, (a, b) = cv2.minMaxLoc(b2)
        # the two light runes score lower, but nothing else comes close to them
        if v2 < (0.48 if names[w2[b, a]] in RUNE_LAYER else RUNE_MATCH):
            continue
        out.append((names[w2[b, a]], (x0 + a - k2 - pad) / f48, (y0 + b - k2 - pad) / f48, v2))
    out.sort(key=lambda r: -r[3])
    kept = []
    for r in out:                                     # two finds cannot overlap
        if all(abs(r[1] - q[1]) > 0.85 * tile or abs(r[2] - q[2]) > 0.85 * tile for q in kept):
            kept.append(r)
    return kept


def detect_runes(img, ox, oy, rows):
    """Adds r['runes'] = [(name, x, y, size on screen)] to every reward row.
    Returns all runes found, in the same form."""
    if not rows:
        return []
    try:
        import cv2  # noqa: F401
        g = game_rect()
        # img is SCAN_REGION of the game window, so its height tells the game height
        height = (g[3] - g[1]) if g else img.height / (SCAN_REGION[3] - SCAN_REGION[1])
        tile = RUNE_TILE * height / 1440
        right = text_right(rows) - ox
        left = max(0, int(right - 17 * tile))
        top = max(0, int(min(r["y"] for r in rows) - oy - 4.5 * tile))
        bot = min(img.height, int(max(r["y"] + r["h"] for r in rows) - oy + 4 * tile))
        rgb = np.asarray(img.crop((left, top, int(right), bot)).convert("RGB"), dtype=np.uint8)
        found = find_runes(rgb, tile)
        if len(found) < 2:                            # unusual interface size: look for the right one
            tries = [find_runes(rgb, tile * k) for k in (0.75, 0.8, 0.85, 0.9, 0.95, 1.05, 1.1, 1.18, 1.26, 1.34)]
            best = max(range(len(tries)), key=lambda i: sum(f[3] for f in tries[i]))
            if len(tries[best]) > len(found):
                found = tries[best]
                tile *= (0.75, 0.8, 0.85, 0.9, 0.95, 1.05, 1.1, 1.18, 1.26, 1.34)[best]
        runes = [(name, x + left + ox, y + top + oy, tile) for name, x, y, _ in sorted(found, key=lambda f: f[1])]
        assign_runes(rows, runes)
        return runes
    except Exception as e:
        print("Runy:", e)
        return []


def text_right(rows):
    """Right edge of the reward names (the middle one, so one badly read line does not matter)."""
    e = sorted(r["x"] + r["w"] for r in rows)
    return e[len(e) // 2]


def assign_runes(rows, runes):
    """Give every rune to its reward. Returns the runes that have no reward."""
    for r in rows:
        r["runes"] = []
    alone = []
    for q in runes:
        cy, tile = q[2] + q[3] / 2, q[3]
        # icons are on the text line, or (long rows) one line above it
        near = [(d, i) for i, r in enumerate(rows)
                if -0.4 * tile <= (d := r["y"] + r["h"] / 2 - cy) <= 1.2 * tile]
        if near:
            rows[min(near)[1]]["runes"].append(q)
        else:
            alone.append(q)
    for r in rows:                         # highest line of the window, even one that could not be read
        r["top"] = min([p["y"] for p in rows] + [q[2] + 0.3 * q[3] for q in alone])
    return alone


def reread_missing(img, ox, oy, lines, rows, runes, prices):
    """An item description next to the window can spoil a line. Rune icons show that a reward is
    there, so read just that line again, without what is to the right of the window.
    Returns the new rows, or None when nothing was missing."""
    if not rows or not runes:
        return None
    tile, right = runes[0][3], text_right(rows)
    spoiled = [r for r in rows if r["ex"] is None and r["x"] + r["w"] > right + tile]
    good = [r for r in rows if not any(r is q for q in spoiled)]
    alone = assign_runes(good, runes) if good else []
    levels = []
    for q in sorted(alone, key=lambda q: q[2]):
        if not levels or q[2] - levels[-1][0] > tile / 2:
            levels.append([q[2], q[1]])
        levels[-1][1] = max(levels[-1][1], q[1])
    new = []
    for y, x in levels:
        # the name is right of the icons, or (long rows) one line lower
        for x0, y0 in ((x + 1.05 * tile, y - 0.1 * tile), (right - 11 * tile, y + 0.98 * tile)):
            box = [int(x0 - ox), int(y0 - oy), int(right + 0.15 * tile - ox), int(y0 + 1.15 * tile - oy)]
            box = [max(0, box[0]), max(0, box[1]), min(img.width, box[2]), min(img.height, box[3])]
            if box[2] - box[0] < 2 * tile or box[3] - box[1] < 0.9 * tile:
                continue
            mid = y0 + 0.57 * tile
            if any(abs(r["y"] + r["h"] / 2 - mid) < 0.6 * tile for r in good):
                continue                              # that line belongs to the next reward, already read
            got = [(t, bx + box[0] + ox, by + box[1] + oy, w, h) for t, bx, by, w, h in ocr_lines(img.crop(box))]
            got = [g for g in got if parse_reward(g[0])]
            if got:
                new += got[:1]
                break
    if not new:
        return None
    bad = {(r["x"], r["y"]) for r in spoiled}
    rows = evaluate([l for l in lines if (l[1], l[2]) not in bad] + new, prices)
    assign_runes(rows, runes)
    return rows


def bad_runes(row):
    """The runes of this reward that you chose to avoid."""
    return [r for r in row.get("runes", []) if r[0] in SET["avoid"] and r[0] not in RUNE_GOOD]


def good_runes(row):
    """The good runes of this reward that you marked."""
    return [r for r in row.get("runes", []) if r[0] in SET["avoid"] and r[0] in RUNE_GOOD]


class SettingsMenu:
    """The one window: names of the pages on the left stay, the right side changes. Every click is saved at once."""
    rect = (0, 0, 0, 0)
    late, tab = None, 0
    wait, said, quiet = None, "", 0            # the action whose new shortcut we wait for; the last remark; Esc means nothing until then
    NAV = [("session", "Przegląd sesji"), ("STATYSTYKI",), ("money", "Skąd zarobek"), ("days", "Zarobek po dniach"),
           ("ranking", "Ranking"), ("history", "Ostatnie wybory"), ("xp", "Doświadczenie"), ("charms", "Charmy"),
           ("PROGRAM",), ("runes", "Runy do omijania"), ("settings", "Ustawienia"), ("page", "Strona programu")]
    TITLES = {"money": "Zarobek w tej sesji", "days": "Zarobek dzień po dniu", "ranking": "Najlepsze nagrody z ekspedycji",
              "history": "Ostatnie wybory z ekspedycji", "charms": "Użycia charmów"}

    def __init__(self, ov, k=1.0, page="settings"):
        self.ov, self.k, self.page = ov, max(.62, min(2.2, k)), page
        w = self.win = tk.Toplevel(ov.root)
        w.title("Herbaciana Przygoda")
        w.overrideredirect(True)
        w.configure(bg="black")
        w.attributes("-topmost", True)
        try:
            w.attributes("-transparentcolor", "black")     # rounded corners
        except tk.TclError:
            pass
        w.bind("<Escape>", lambda e: self.escape())
        self.hot, self.drag, self.cells = None, None, {}
        im = self.make()
        self.size = im.size
        c = self.c = tk.Canvas(w, width=im.width, height=im.height, bg="black", highlightthickness=0, cursor="hand2")
        c.pack()
        self.shown = self.pic(im)
        self.item = c.create_image(0, 0, image=self.shown, anchor="nw")
        c.bind("<Motion>", lambda e: self.over(e.x, e.y))
        c.bind("<Leave>", lambda e: self.over(-1, -1))
        c.bind("<Button-1>", self.press)
        c.bind("<B1-Motion>", self.move)
        c.bind("<ButtonRelease-1>", lambda e: setattr(self, "drag", None))

    def pic(self, im):
        return photo(im, self.win)

    # ---------- what stands on the pages ----------
    def make(self):
        page, ov = self.page, self.ov
        w = wyglad.Window(self.k, f"wersja {VERSION}", self.NAV, page, self.TITLES.get(page) or next(n[1] for n in self.NAV if n[0] == page),
                          self.hot, ov.update_button())
        if page == "settings":
            w.settings(self.groups(), self.tab)
        elif page == "runes":
            n = self.hot[1] if self.hot and self.hot[0] == "rune" else None
            good = sum(r in RUNE_GOOD for r in SET["avoid"])
            w.runes(list(RUNES), self.cell, (n, RUNES[n][1], n in SET["avoid"], n in RUNE_GOOD) if n else None, (len(SET["avoid"]) - good, good))
        elif page == "session":
            w.session(**self.noted(ov.session_data()))
        elif page in ("ranking", "history"):
            rows, note, empty = ov.ranking_page() if page == "ranking" else ov.history_page()
            w.rewards(rows, note, empty, page == "ranking")
        elif page == "xp":
            share, gain, rows, empty = ov.xp_rows()
            w.rows(rows, empty=empty, top=118 if rows else 80, spread=999)
            if rows:
                w.bar(88, share, gain)
        else:
            rows, note, best, empty = {"money": ov.money_rows, "days": ov.days_rows, "charms": ov.charm_rows}[page]()
            w.rows(rows, self.noted({"note": note or ""})["note"], best, empty, spread=999 if page == "money" else 70)
        if page in self.RESETS:
            w.reset(self.RESETS[page][0], self.asks())
        if page != "session" and any(i == page for i, _, _ in SHORTCUTS):
            w.chip(key_name(key_of(page)))
        im, self.zones = w.done()
        return im

    RESETS = {"session": ("Reset licznika", "Zarobek, Expedition i doświadczenie tej sesji od zera. Dni i ranking zostaną."),
              "charms": ("Wyzeruj charmy", "Licznik wszystkich charmów zacznie się od zera.")}
    RESETS["money"] = RESETS["session"]
    asked, done = 0, ""                        # when he clicked the reset for the first time; what has just been done

    def asks(self):
        return time.time() - self.asked < 6

    def noted(self, data):
        if self.asks():
            data["note"] = self.RESETS[self.page][1]
        elif self.done:
            data["note"] = self.done
        return data

    def reset(self):
        """Two clicks: the first one only asks."""
        if not self.asks():
            self.asked, self.done = time.time(), ""
            self.win.after(6100, self.paint)
        else:
            self.asked, self.done = 0, "Wyzerowane. Liczę od nowa."
            if self.page == "charms":
                self.ov.charms.reset()
            else:
                self.ov.reset_session()
        self.paint()

    def cell(self, n):
        key = (n, n in SET["avoid"], self.hot == ("rune", n))
        if key not in self.cells:
            kind = "gold" if n == "Opulent" else "white" if n == "Wisdom" else "rare" if n in RUNE_RARE else "dark"
            self.cells[key] = wyglad.menu_cell(n, Image.fromarray(rune_shapes()[n]), kind, self.k, key[1], key[2], list(RUNES).index(n), n in RUNE_GOOD)
        return self.cells[key]

    def groups(self):
        on = lambda key, name, info: ("on", key, name, info, SET[key])
        pick = lambda key, name, ops: ("pick", key, name, ops, SET[key])
        return [
            ("Na ekranie", [
                on("enabled", "Nakładka", "wszystko naraz"),
                on("stash", "Ceny w skrzyni", "zakładki specjalne, także w folderach"),
                on("temple", "Podpowiedzi w Temple", "gdzie położyć kartę i medalion"),
                on("charms", "Licznik charmów", "ile razy każdy się użył"),
                on("show_hud", "Pasek zarobku", "na górze ekranu"),
                on("xp", "Pasek doświadczenia", "poziom, tempo i czas do następnego")]),
            ("Ceny", [
                pick("sell_factor", "Cena sprzedażowa", [(v, f"{v * 100:.0f}%") for v in (.7, .8, .85, .9, 1.0)]),
                pick("temple_want", "Nagroda Architekta w Temple", [("lineage", "Lineage"), ("waluta", "waluta"), ("", "bez podpowiedzi")]),
                pick("low_volume_div", "Gwiazdka, gdy obrót poniżej", [(v, f"{v:g} Div") for v in (.1, .3, 1.0, 3.0)])]),
            ("Zachowanie", [
                on("hide_covered", "Chowaj pod innymi oknami", "gdy na przykład przeglądarka zasłoni grę"),
                on("news", "Powiadamiaj o nowej wersji", f"sprawdza co {NEWS_MIN} minut"),
                on("with_game", "Włączaj razem z grą", "i wyłączaj, gdy zamkniesz Path of Exile 2")]),
            ("Paski i alarm", [
                pick("bar_short", "Paski zarobku i doświadczenia", [(False, "pełny"), (True, "krótki")]),
                pick("hud_place", "Miejsce paska zarobku", [("left", "z lewej"), ("center", "na środku"), ("right", "z prawej")]),
                pick("alert_div", "Alarm, gdy nagroda warta co najmniej", [(v, f"{v:g} Div" if v else "wyłączony") for v in (0, .5, 1.0, 2.0, 5.0)]),
                pick("volume", "Głośność alarmu", [(v, f"{v * 100:.0f}%") for v in (.1, .25, .5, .75, 1.0)])]),
            ("Klawisze", [("key", i, name, key_name(key_of(i)), i == self.wait) for i, name, _ in SHORTCUTS]
             + [("reset", "keys_reset", "Przywróć domyślne", self.said, None)]),
        ]

    def go(self, page):
        """Another page in the same window."""
        if self.wait:
            self.catch()
        self.page, self.said, self.asked, self.done = page, "", 0, ""
        self.paint()

    def catch(self, what=None):
        """Wait for the new shortcut of this action; None: stop waiting."""
        keys, self.wait, self.said = self.ov.keys, what, ""
        if keys:
            keys.capture = None
            if what:
                keys.catch(lambda got: self.ov.q.put(("key", (self, what, got))))
        elif what:
            self.wait, self.said = None, "Tu się tego nie da zmienić. Uruchom program od nowa."

    def caught(self, what, keys):
        self.wait, self.quiet = None, time.time() + .5
        self.said = (key_problem(what, keys) or "") if keys else ""
        if keys and not self.said:
            SET.set("keys", {**(SET["keys"] if isinstance(SET["keys"], dict) else {}), what: keys})
            self.said = f"Zapisane: {key_name(keys)}."
            self.ov.bind_keys()
        if self.win:
            self.paint()

    def escape(self):
        if not self.wait and time.time() > self.quiet:         # Esc while waiting only gives up the new shortcut
            self.close()

    def close(self):
        if self.wait:
            self.catch()
        w, self.win = self.win, None
        if w:
            w.destroy()

    def paint(self, *_):
        self.late = None
        if not self.win:
            return
        self.shown = self.pic(self.make())
        self.c.itemconfig(self.item, image=self.shown)

    def zone(self, x, y):
        return next((z for z in self.zones if z[0][0] <= x <= z[0][2] and z[0][1] <= y <= z[0][3]), None)

    def over(self, x, y):
        z = self.zone(x, y)
        hot = z[1:] if z else None
        if hot != self.hot:
            self.hot = hot
            if not self.late:                  # a quick move over many options is one drawing, not ten
                self.late = self.win.after(15, self.paint)

    def press(self, e):
        z = self.zone(e.x, e.y)
        if not z:
            self.drag = (e.x, e.y)
            return
        _, key, val = z
        ov = self.ov
        if key != "reset":
            self.asked = 0
        if key == "close":
            self.close()
        elif key == "page":
            if val == "page":
                webbrowser.open(PAGE)
            else:
                self.go(val.rstrip("+"))
        elif key == "rune":
            self.set_runes([x for x in SET["avoid"] if x != val] if val in SET["avoid"] else SET["avoid"] + [val])
        elif key == "reset":
            self.reset()
        elif key == "rune_clear":
            self.set_runes([])
        elif key == "key":
            self.win.focus_force()                 # the game must not get this key
            self.catch(None if self.wait == val else val)
            self.paint()
        elif key == "keys_reset":
            self.catch()
            SET.set("keys", {})
            self.said = "Wszystkie skróty są znów domyślne."
            ov.bind_keys()
            self.paint()
        elif key == "tab":
            self.catch()
            self.tab = val
            self.paint()
        elif key == "update":
            ov.update()
            self.paint()
        elif key == "with_game" and not razem_z_gra.turn(val):
            ov.q.put(("msg6", "Windows nie pozwolił tego zmienić. Nic nie zmieniłem."))
        else:
            SET.set(key, val)
            if key == "volume":
                play_alarm()
            if key == "enabled" and not val:
                ov.q.put(("hide", None))
            ov.q.put(("hud", None))
            self.paint()

    def set_runes(self, names):
        SET.set("avoid", [n for n in RUNES if n in names])
        self.paint()
        self.ov.redraw()

    def move(self, e):
        if self.drag and self.win:
            self.win.geometry(f"+{e.x_root - self.drag[0]}+{e.y_root - self.drag[1]}")

    def contains(self, x, y):
        """Is this screen point over the window? (so a click here is not taken for a reward)"""
        r = self.rect
        return r[0] <= x <= r[2] and r[1] <= y <= r[3]

    def place(self, cx, cy):
        w = self.win
        w.geometry(f"{self.size[0]}x{self.size[1]}+{int(cx - self.size[0] / 2)}+{int(cy - self.size[1] / 2)}")
        w.update_idletasks()
        w.bind("<Configure>", lambda e: self.moved())
        self.moved()
        w.lift()
        if self.page in ("settings", "runes"):         # with the numbers the game keeps the keyboard until he clicks here
            w.focus_force()
        w.after(5000, self.again)

    def again(self):
        """The numbers change while he looks."""
        if self.win:
            if self.page not in ("settings", "runes"):
                self.paint()
            self.win.after(5000, self.again)

    def moved(self):
        w = self.win
        if w:
            x, y = w.winfo_rootx(), w.winfo_rooty()
            self.rect = (x, y, x + self.size[0], y + self.size[1])


# ---------- keys ----------
# the same places on a Polish (programmer) and an American keyboard
MARKS = {"[": 0xDB, "]": 0xDD, "\\": 0xDC, ";": 0xBA, "'": 0xDE, ",": 0xBC, ".": 0xBE, "/": 0xBF, "-": 0xBD, "=": 0xBB, "`": 0xC0}
MODS = {"shift": 0x10, "ctrl": 0x11, "alt": 0x12}


def key_codes(name):
    """"shift+f7" -> ({"shift"}, 0x76); None when it is something unusual."""
    *mods, key = [t.strip() for t in name.lower().split("+")]
    if any(m not in MODS for m in mods):
        return None
    if re.fullmatch(r"f([1-9]|1\d|2[0-4])", key):
        return set(mods), 0x6F + int(key[1:])
    if key in MARKS:
        return set(mods), MARKS[key]
    if re.fullmatch(r"[a-z0-9]", key):
        return set(mods), ord(key.upper())
    return None


SHORTCUTS = [("settings", "Ustawienia", SETTINGS_HOTKEY), ("session", "Przegląd sesji", SESSION_HOTKEY),
             ("money", "Skąd zarobek i licznik Expedition", MONEY_HOTKEY), ("days", "Zarobek po dniach", DAYS_HOTKEY),
             ("ranking", "Ranking nagród", STATS_HOTKEY), ("runes", "Runy do omijania", RUNES_HOTKEY),
             ("prices", "Pokaż lub ukryj ceny", HOTKEY), ("trade", "Trade dla najlepszej nagrody", TRADE_HOTKEY)]
KEY_NAMES = {**{0x6F + i: f"f{i}" for i in range(1, 25)}, **{ord(c): c.lower() for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"},
             **{v: k for k, v in MARKS.items()}}
ESC = 0x1B


def key_of(what):
    """The shortcut of this action: the own one, or the default when there is none or it makes no sense."""
    own = SET["keys"].get(what) if isinstance(SET["keys"], dict) else None
    if isinstance(own, str) and key_codes(own):
        return own
    return next(d for i, _, d in SHORTCUTS if i == what)


def key_name(keys):
    """"alt+." -> "Alt + ." """
    return " + ".join(k.capitalize() for k in keys.split("+"))


def key_problem(what, keys):
    """Why this can not be the shortcut of that action, or None."""
    mods, code = key_codes(keys)
    plain = not 0x70 <= code <= 0x87
    if keys == "alt+f4":
        return "Alt + F4 zamyka okna w Windows. Wybierz inny."
    if plain and not mods & {"ctrl", "alt"}:
        return "Dodaj Ctrl albo Alt, żeby nie włączał się przy grze i pisaniu."
    if plain and {"ctrl", "alt"} <= mods:
        return "Ctrl + Alt pisze polskie litery. Wybierz inny."
    for i, name, _ in SHORTCUTS:
        if i != what and key_codes(key_of(i)) == (mods, code):
            return f"{key_name(keys)} jest już zajęty: {name}."
    return None


class Keys:
    """Watches our keys itself. The "keyboard" library needs that nothing else is pressed (it fails while you walk
    with W/A/S/D, or when it missed the release of some key) and repeats a held key; here one press = one action."""
    def __init__(self, table, state=None, click=None):
        self.table = [(*key_codes(k), f) for k, f in table]
        self.click, self.held = click, False           # called when the left mouse button is released
        self.state = state or self._windows()
        self.down = {}

    @staticmethod
    def _windows():
        f = ctypes.windll.user32.GetAsyncKeyState
        f.restype = ctypes.c_short
        return f

    capture, base = None, None

    def catch(self, got):
        """The next combination does nothing but goes to got(name), or got(None) for Esc."""
        self.base, self.capture = None, got

    def _catch(self):
        now = {c for c in (*KEY_NAMES, ESC) if self.state(c) & 0x8000}
        if self.base is None:                      # held since before: does not count until released
            self.base = now
        self.base &= now
        new, got = now - self.base, self.capture
        if new and got:
            self.capture = None
            self.down.update({c: True for c in now})          # it must not run the action it has just been given
            code = min(new)
            got(None if code == ESC else "+".join([n for n, c in MODS.items() if self.state(c) & 0x8000] + [KEY_NAMES[code]]))

    def step(self):
        if self.capture:
            return self._catch()
        mods = {n for n, c in MODS.items() if self.state(c) & 0x8000}
        for key in {k for _, k, _ in self.table}:
            v = self.state(key)
            now, was = bool(v & 0x8000), self.down.get(key, False)
            self.down[key] = now
            if not was and (now or v & 1 and key in self.seen):
                for m, k, f in self.table:
                    if k == key and m == mods:
                        f()
        self.seen = {k for _, k, _ in self.table}
        if self.click:
            v = self.state(0x01)
            now = bool(v & 0x8000)
            if not now and (self.held or v & 1 and self.ready):
                self.click()
            self.held, self.ready = now, True
    ready = False
    seen = ()                              # the first look only clears old presses

    def run(self):
        while True:
            try:
                self.step()
            except Exception as e:
                print("Klawisze:", repr(e))
                time.sleep(2)
            time.sleep(0.02)


def cursor():
    """Where the mouse is, on the desktop."""
    import ctypes.wintypes as wt
    p = wt.POINT()
    ctypes.windll.user32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


def listen_keys(table, click=None):
    """click: no "mouse" library for this. It hooks into Windows and every move of the mouse waits for Python,
    so the cursor stutters whenever we are busy."""
    if all(key_codes(k) for k, _ in table):
        try:
            keys = Keys(table, click=click)
            threading.Thread(target=keys.run, daemon=True).start()
            return keys
        except Exception as e:
            print("Klawisze:", repr(e))
    import keyboard
    for k, f in table:
        keyboard.add_hotkey(k, f)


# ---------- alarm sound ----------
ALARM_FILE = os.path.join(HERE, "alarm.wav")



def _scaled_wav(vol):
    """Copy of alarm.wav with volume applied (winsound itself has no volume control)."""
    import tempfile
    import wave
    st = os.stat(ALARM_FILE)
    out = os.path.join(tempfile.gettempdir(), f"herbaciana_alarm_{st.st_size}_{int(st.st_mtime)}_{int(vol * 100)}.wav")
    try:
        if os.path.exists(out):
            return out
        with wave.open(ALARM_FILE, "rb") as w:
            params, frames = w.getparams(), w.readframes(w.getnframes())
        if params.sampwidth == 2:
            a = (np.frombuffer(frames, dtype=np.int16).astype(np.float32) * vol).astype(np.int16)
        elif params.sampwidth == 1:
            a = ((np.frombuffer(frames, dtype=np.uint8).astype(np.float32) - 128) * vol + 128).astype(np.uint8)
        else:
            return ALARM_FILE
        with wave.open(out, "wb") as w:
            w.setparams(params)
            w.writeframes(a.tobytes())
        return out
    except Exception as e:
        print("Głośność nie zadziałała, gram oryginał:", e)
        return ALARM_FILE


def play_alarm():
    try:
        import winsound
        if os.path.exists(ALARM_FILE):
            vol = float(SET["volume"])
            path = ALARM_FILE if vol >= 0.999 else _scaled_wav(vol)
            winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)
        else:
            winsound.PlaySound("SystemExclamation", winsound.SND_ALIAS | winsound.SND_ASYNC)
    except Exception as e:
        print("Dźwięk nie zadziałał:", e)


# ---------- trade link ----------
def open_trade(row):
    lg = urllib.parse.quote(LEAGUE)
    if row.get("id"):
        q = {"exchange": {"status": {"option": "online"}, "have": ["exalted"], "want": [row["id"]]}}
        url = f"https://www.pathofexile.com/trade2/exchange/poe2/{lg}?q=" + urllib.parse.quote(json.dumps(q))
    else:
        q = {"query": {"status": {"option": "online"}, "type": row["name"]}}
        url = f"https://www.pathofexile.com/trade2/search/poe2/{lg}?q=" + urllib.parse.quote(json.dumps(q))
    webbrowser.open(url)


# ---------- charms (licznik użyć) ----------
# The HUD shows "uses left / max" on each charm. We only READ those digits from the
# screen and count every drop (1/1 -> 0/1, 2/2 -> 1/2 or 0/2). Refills are ignored.
# Positions are pixels at game height 1440 (HUD scales with height, anchored bottom-left).
CHARM_BOXES = [(461, 1360, 517, 1416), (527, 1360, 583, 1416), (593, 1360, 649, 1416)]
STASH_POLL_SEC = 0.25      # how often to look at the stash
CHARM_POLL_SEC = 0.1       # how often to look at the charms
CHARM_MIN_SCORE = 0.55     # how sure a reading must be (0-1)
CHARM_TOP = 1386           # first screen row we look at
CHARM_SAME_ICON = 0.66     # below this the picture is another charm
CHARM_STILL_SEC = 2        # another picture unchanged this long = swapped charm
CHARM_SWAP_SEC = 15        # how long to wait before deciding it was a swap
CHARM_FILE = os.path.join(HERE, "charmy.json")
CHARM_DEBUG = os.path.join(HERE, "charmy_debug")
CHARM_S = 4                # digit templates are stored at 4x size
CHARM_GLYPHS = {"0": [0, 36], "1": [36, 21], "2": [57, 30], "3": [87, 30], "4": [117, 34], "/": [151, 22]}
CHARM_PNG = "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"


def _charm_templates():
    """{(left, max): (values, mask)} for "0/1" ... "4/4", drawn from the game's own digits."""
    import base64
    import cv2
    strip = cv2.imdecode(np.frombuffer(base64.b64decode(CHARM_PNG), np.uint8), cv2.IMREAD_GRAYSCALE)
    gl = {k: strip[:, x:x + w] for k, (x, w) in CHARM_GLYPHS.items()}
    pad, sx, width = 6, 50, 130            # sx = left edge of the slash
    out = {}
    for mx in range(1, 5):
        for left in range(0, mx + 1):
            c = np.zeros((92, width), np.uint8)

            def put(g, x, y):
                h = min(g.shape[0], c.shape[0] - y)
                c[y:y + h, x:x + g.shape[1]] = np.maximum(c[y:y + h, x:x + g.shape[1]], g[:h])
            put(gl["/"], sx, pad)
            lg, rg = gl[str(left)], gl[str(mx)]
            gap = 13 if left == 1 else 5   # "1" sits further from the slash
            put(lg, sx - gap - lg.shape[1], pad + 8)
            put(rg, sx + (30 if mx == 1 else 29), pad + 8)
            ys, xs = np.where(c > 100)
            c = c[max(0, ys.min() - pad):ys.max() + pad + 1, max(0, xs.min() - pad):xs.max() + pad + 1]
            mask = cv2.dilate((c > 100).astype(np.uint8), np.ones((9, 9), np.uint8))   # digits + black outline
            out[(left, mx)] = (c.astype(np.float32), mask.astype(np.float32))
    return out


class CharmReader:
    def __init__(self):
        self.tpl = _charm_templates()
        self.cache = {}

    def read(self, slot, gray):
        """gray: digit area of one charm at 1440p scale (uint8). Returns ((left, max) or None, score)."""
        import cv2
        old = self.cache.get(slot)
        if old is not None and old[0].shape == gray.shape and cv2.absdiff(old[0], gray).max() < 12:
            return old[1]                  # nothing changed: costs almost nothing
        big = cv2.resize(gray, None, fx=CHARM_S, fy=CHARM_S, interpolation=cv2.INTER_CUBIC).astype(np.float32)
        best = []
        for key, (t, m) in self.tpl.items():
            if t.shape[0] > big.shape[0] or t.shape[1] > big.shape[1]:
                continue
            r = cv2.matchTemplate(big, t, cv2.TM_CCOEFF_NORMED, mask=m)
            r = r[np.isfinite(r)]
            best.append((float(r.max()) if r.size else 0.0, key))
        best.sort(reverse=True)
        ok = best and best[0][0] >= CHARM_MIN_SCORE and best[0][0] - best[1][0] >= 0.02
        res = (best[0][1] if ok else None, best[0][0] if best else 0.0)
        self.cache[slot] = (gray.copy(), res)
        return res


class CharmCounter:
    """Counts drops per charm; survives restarts (charmy.json)."""
    def __init__(self):
        self.count, self.seconds, self.since = [0, 0, 0], 0.0, datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        try:
            with open(CHARM_FILE, encoding="utf-8") as f:
                d = json.load(f)
            self.count, self.seconds, self.since = list(d["count"])[:3], float(d["seconds"]), d["since"]
        except Exception:
            pass
        self.reset_state()
        self.saved = time.time()

    def reset_state(self):
        self.base = [None] * 3             # last confirmed (left, max)
        self.icon = [None] * 3             # charm picture at that moment
        self.pending = [None] * 3          # drop seen together with a changed picture
        self.cand = [None] * 3             # value waiting for a second identical reading
        self.seen = [0.0] * 3
        self.empty = [0] * 3               # readings in a row with an empty slot

    def update(self, slot, val, now, icon=None):
        """Feed one reading; returns how many uses it added."""
        p = self.pending[slot]
        if p and icon is not None:
            if same_icon(p["icon"], icon):         # same charm after all (just an effect on it): count
                self.pending[slot] = None
                return self._add(slot, p["used"])
            if not same_icon(p["new"], icon, 0.9):         # picture still moving: an effect, keep waiting
                p["new"], p["still"] = icon, now
            if now - p["still"] > CHARM_STILL_SEC or now - p["t"] > CHARM_SWAP_SEC:
                self.pending[slot] = None          # another picture that stays: you swapped the charm
        if val is None:
            self.cand[slot] = None
            # no digits and no charm picture: the slot is empty, so whatever comes next starts afresh
            # (a charm put back on returns with no charges, which is not a use)
            old = self.icon[slot]
            gone = icon is not None and old is not None and (icon.std() < 4 or not same_icon(old, icon))
            self.empty[slot] = self.empty[slot] + 1 if gone else 0
            if self.empty[slot] >= 2:
                self.base[slot] = self.pending[slot] = None
            return 0
        self.empty[slot] = 0
        if val != self.cand[slot]:         # must be read twice in a row (filters misreads)
            self.cand[slot] = val
            return 0
        base, gap, old_icon = self.base[slot], now - self.seen[slot], self.icon[slot]
        self.base[slot], self.seen[slot], self.icon[slot] = val, now, icon
        if base is None or base[1] != val[1] or gap > 8:   # start, other charm, loading screen
            return 0
        used = max(0, base[0] - val[0])
        if used and not same_icon(old_icon, icon):         # maybe a swap: decide later
            if not self.pending[slot]:
                self.pending[slot] = {"icon": old_icon, "used": used, "t": now, "new": icon, "still": now}
            return 0
        return self._add(slot, used)

    def _add(self, slot, used):
        if used:
            self.count[slot] += used
            self.save()
        return used

    def save(self):
        self.saved = time.time()
        try:
            save_json(CHARM_FILE, {"count": self.count, "seconds": round(self.seconds), "since": self.since})
        except Exception as e:
            print("Nie zapisałem charmów:", e)

    def reset(self):
        self.count, self.seconds = [0, 0, 0], 0.0
        self.since = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        self.save()


def same_icon(a, b, limit=None):
    """Is it the same charm picture? Brightness does not matter (charms may dim when empty)."""
    if a is None or b is None or a.shape != b.shape:
        return True                        # nothing to compare: trust the digits
    a, b = a.astype(np.float32).ravel(), b.astype(np.float32).ravel()
    a, b = a - a.mean(), b - b.mean()
    d = float(np.sqrt((a * a).sum() * (b * b).sum()))
    return d < 1 or float((a * b).sum()) / d >= (limit or CHARM_SAME_ICON)


def charm_area(rect):
    """Screen box around the three charms and the scale (1.0 at 1440p)."""
    s = (rect[3] - rect[1]) / 1440
    x0, y0, x1, y1 = CHARM_BOXES[0][0], CHARM_TOP, CHARM_BOXES[2][2] + 4, 1424
    return {"left": rect[0] + round(x0 * s), "top": rect[1] + round(y0 * s),
            "width": round((x1 - x0) * s), "height": round((y1 - y0) * s)}, s


def charm_crops(img):
    """img: RGB array of charm_area. Returns [(gray digit crop, icon strip)] x3 at 1440p scale."""
    import cv2
    x0 = CHARM_BOXES[0][0]
    w, h = CHARM_BOXES[2][2] + 4 - x0, 1424 - CHARM_TOP
    if img.shape[:2] != (h, w):
        img = cv2.resize(img, (w, h), interpolation=cv2.INTER_AREA if img.shape[0] > h else cv2.INTER_CUBIC)
    g = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    d = 1390 - CHARM_TOP                   # digits start here; the strip between our label and digits is the icon
    return [(g[d:, b[0] - x0 + 16:b[2] - x0 + 4], img[:11, b[0] - x0 + 3:b[2] - x0 - 3].copy()) for b in CHARM_BOXES]


# ---------- overlay window ----------
def photo(im, master):
    """Pillow picture -> picture for the window."""
    try:
        from PIL import ImageTk
        return ImageTk.PhotoImage(im, master=master)
    except ImportError:
        import base64
        import io
        b = io.BytesIO()
        im.save(b, "PNG")
        return tk.PhotoImage(data=base64.b64encode(b.getvalue()), master=master)


def notice_of(release):
    """Own words for the players: the line "Komunikat: ..." in the description of the release, or ""."""
    m = re.search(r"^[\s*_>-]*komunikat[\s*_]*:[ \t*_]*(\S.*)$", release.get("body") or "", re.I | re.M)
    text = " ".join(m[1].strip().strip("*_").split()) if m else ""
    return text if len(text) <= 80 else text[:79].rstrip() + "…"


def newer(a, b):
    """Is version a higher than b? 1.10 is higher than 1.9"""
    return [int(x) for x in re.findall(r"\d+", a)] > [int(x) for x in re.findall(r"\d+", b)]


def decimal(v):
    """5,1 and -0,3; a whole number from a hundred up."""
    t = f"{v:.0f}" if abs(v) >= 99.95 else f"{v:.1f}"
    return ("0,0" if t == "-0.0" else t).replace(".", ",")


def signed(v):
    t = decimal(v)
    return t if t[0] == "-" else "+" + t


def play_time(s):
    m = int(s // 60)
    return f"{m // 60} h {m % 60} min" if m >= 60 else f"{m} min"


def maps_pl(n):
    """1 mapa, 2 mapy, 5 map, 22 mapy"""
    if n == 1:
        return "1 mapa"
    return f"{n} mapy" if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else f"{n} map"


def windows_pl(n):
    """1 okno, 2 okna, 5 okien, 22 okna"""
    if n == 1:
        return "1 okno"
    return f"{n} okna" if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else f"{n} okien"


class Overlay:
    def __init__(self, prices, history):
        self.prices = prices
        self.history = history
        self.q = queue.Queue()
        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.configure(bg="black")
        self.root.attributes("-transparentcolor", "black")
        # cover every monitor, so labels show up wherever the game window is
        self.sw, self.sh = VW, VH
        # "+-1920", not "-1920": in Tk a bare minus means "measured from the right edge"
        self.root.geometry(f"{VW}x{VH}+{VX}+{VY}")
        self.canvas = tk.Canvas(self.root, width=self.sw, height=self.sh, bg="black", highlightthickness=0)
        self.canvas.pack()
        self.pics = {}            # tag -> pictures on screen (Tk needs them kept)
        self.visible = False      # reward prices on screen
        self.auto_shown = False
        self.hide_job = None
        self.popup_job = None
        self.last_rows, self.bars_at = [], []         # bars_at: where the bars were when the prices were put there
        self.pending, self.logged = None, False
        self.charms = CharmCounter()
        self.money = zarobek.Zarobek(MONEY_FILE, self.prices.div, DAYS_FILE)
        self.xp = doswiadczenie.Xp(XP_FILE)
        self.xp_bar = doswiadczenie.Bar()
        self.ritual_at = self.ritual_saved = 0.0
        self.tribute, self.top = doswiadczenie.Tribute(), None      # top: the handle of this window, for its thread
        self.xp_card = doswiadczenie.Card()
        self.xp_was = None        # what the bar of experience says now
        self.xp_boom, self.xp_frame = 0.0, None     # the flash after a map: which one was shown, and its picture now
        self.area = None          # where the player is, from the log
        self.resting = False      # AFK, in a hideout or in a town: this is not the time of a map
        self.expo_job = None      # the Expedition counter disappears by itself
        self.days_job = None      # and the days
        self.money_job = None     # so does the window with the earnings
        self.bar_was = None       # what the bar says now
        self.menu = None          # rune menu window
        self.updating = ""        # what the update is doing now (the text of its button)
        self.say_job = self.repaint = None
        self.temple_on = False    # the advice in the Temple is on screen
        self.console = False      # the Temple Console is open, with or without advice
        self.news = None          # number of a newer version, when there is one
        self.notice = ""          # own words of the author about that version
        self.notice_job = None
        self.urgent = False       # the title of that release says "Ważna aktualizacja"
        self.icon = None          # icon next to the clock
        self.root.update_idletasks()
        self._make_click_through()
        self._pin()
        self.covered = False      # another window in front of the game
        self.away = False         # the game is closed or minimised
        self.unseen = False       # the overlay is invisible now
        self.born = time.time()
        self.item_pics = {}
        self.menu_ready = 0.0     # when the window with runes was opened or closed
        self._cover()
        self.leaver = razem_z_gra.Leaver()
        self._leave()
        self.root.after(3000, self.write_diag)
        self.draw_hud()
        self.root.after(100, self._poll)

    def _make_click_through(self):
        try:
            hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()
            GWL_EXSTYLE = -20
            WS_EX_LAYERED, WS_EX_TRANSPARENT = 0x80000, 0x20
            WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE = 0x80, 0x08000000
            style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            ctypes.windll.user32.SetWindowLongW(
                hwnd, GWL_EXSTYLE, style | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)
        except Exception as e:
            print("Click-through nie zadziałał:", e)

    def _hwnd(self):
        return ctypes.windll.user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()

    def _pin(self):
        """Every 2 s: keep the overlay above the game and exactly over all monitors."""
        global VX, VY, VW, VH
        try:
            import ctypes.wintypes as wt
            self.top = self._hwnd()
            if (VX, VY, VW, VH) != virtual_screen():       # monitor plugged in / moved
                VX, VY, VW, VH = virtual_screen()
                self.canvas.config(width=VW, height=VH)
                self.root.geometry(f"{VW}x{VH}+{VX}+{VY}")
                self.q.put(("hud", None))
            # -1 = topmost, 0x10 = do not take focus from the game
            ctypes.windll.user32.SetWindowPos(wt.HWND(self._hwnd()), wt.HWND(-1), VX, VY, VW, VH, 0x10)
            if self.menu and self.menu.win:
                self.menu.win.lift()
        except Exception:
            pass
        self.root.after(2000, self._pin)

    def _cover(self):
        """Twice a second: do not lie over a browser or a folder opened in front of the game, nor over anything at all
        when the game is closed or minimised. Only a window asked for from the menu, and the greeting, show then."""
        self.covered = bool(SET["hide_covered"]) and game_covered()
        self.away = game_window() is None
        asked = any(self.pics.get(t) for t in ("popup", "money")) or time.time() - self.born < 25
        now = self.covered or self.away and not asked
        if now != self.unseen:
            self.unseen = now
            try:
                self.root.attributes("-alpha", 0.0 if now else 1.0)
            except tk.TclError:
                pass
        self.root.after(500, self._cover)

    def _leave(self):
        """Option "Razem z grą": closes the program some time after the game."""
        busy = bool(self.updating or self.menu and self.menu.win)        # not in the middle of an update or of the settings
        if self.leaver.step(razem_z_gra.game_on(), busy, time.monotonic()) and SET["with_game"]:
            print("Gra zamknięta, zamykam program.")
            self.charms.save()
            self.money.save()
            self.xp.save()
            try:
                self.icon.stop()
            except Exception:
                pass
            self.q.put(("quit", None))
            return
        self.root.after(2000, self._leave)

    def write_diag(self):
        """diagnostyka.txt: everything needed to find out why labels are not visible."""
        lines = [f"Herbaciana Przygoda {VERSION}, Python {sys.version.split()[0]}, Windows {platform.version()}",
                 f"Pulpit (wszystkie monitory): x={VX} y={VY} {VW}x{VH}", f"Okno gry: {game_rect()}"]
        try:
            import mss
            with (getattr(mss, "MSS", None) or mss.mss)() as sct:
                for i, m in enumerate(sct.monitors[1:], 1):
                    lines.append(f"Monitor {i}: x={m['left']} y={m['top']} {m['width']}x{m['height']}")
        except Exception as e:
            lines.append(f"Monitory: {e}")
        try:
            import ctypes.wintypes as wt
            r = wt.RECT()
            ctypes.windll.user32.GetWindowRect(wt.HWND(self._hwnd()), ctypes.byref(r))
            lines.append(f"Nakładka: ({r.left}, {r.top}, {r.right}, {r.bottom})")
        except Exception as e:
            lines.append(f"Nakładka: {e}")
        lines.append("Ustawienia: " + ", ".join(f"{k}={SET[k]}" for k in ("enabled", "show_hud", "charms", "stash", "temple", "with_game")))
        try:
            with open(os.path.join(HERE, "diagnostyka.txt"), "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
        except Exception:
            pass
        if not game_rect():
            print("UWAGA: nie widzę okna Path of Exile 2. Uruchom grę (Windowed Fullscreen).")

    def _poll(self):
        while True:
            try:
                kind, payload = self.q.get_nowait()
            except queue.Empty:
                break
            if kind == "quit":
                self.root.destroy()
                return
            try:
                self._message(kind, payload)
            except Exception as e:                 # one bad picture must not stop the whole overlay
                print(f"Rysowanie ({kind}):", repr(e))
        self.root.after(100, self._poll)

    def _message(self, kind, payload):
        if kind == "show":
            self.auto_shown = False
            self._draw(*payload)
        elif kind == "autoshow":
            self.auto_shown = True
            self._draw(payload, None)
        elif kind == "hide":
            self.hide()
        elif kind == "runes":                      # icons are read a moment after the prices
            old, new = payload
            if self.visible and self.last_rows is old:
                self._draw(new)
        elif kind == "moved":                      # the reward window went somewhere else: the prices go with it
            if self.visible and self.last_rows:
                size, dx, dy = payload
                for r in self.last_rows:
                    r["x"], r["y"], r["w"], r["h"] = r["x"] * size + dx, r["y"] * size + dy, r["w"] * size, r["h"] * size
                    if r.get("runes"):
                        r["runes"] = [(n, round(x * size + dx), round(y * size + dy), round(q * size)) for n, x, y, q in r["runes"]]
                self._draw(self.last_rows)
        elif kind == "settings":
            self.settings_menu(payload)
        elif kind == "session":
            self.session_menu(payload)
        elif kind == "key":
            menu, what, keys = payload
            menu.caught(what, keys)
        elif kind == "runemenu":
            self.rune_menu(payload)
        elif kind == "msg":
            self._draw([], payload)
        elif kind == "msg6":                       # a label of its own: prices do not wipe it
            self.say(payload)
        elif kind == "update":
            if not self.repaint:                   # several steps at once are drawn once
                self.repaint = self.root.after_idle(self._paint_menu)
            try:
                self.icon.update_menu()
            except Exception:
                pass
        elif kind == "hud":
            self.draw_hud()
            self.draw_xp()
        elif kind == "xp":
            self.draw_xp()
        elif kind == "ranking":
            self.show_ranking()
        elif kind == "expo":
            if SET["show_hud"] and SET["enabled"]:
                self.show_expo(6)
        elif kind == "money":
            self.show_money()
        elif kind == "days":
            self.show_days()
        elif kind == "stash":
            self.draw_stash(payload)
        elif kind == "console":
            self.console = payload
            self.draw_hud()
            self.draw_xp()
        elif kind == "temple":
            self.draw_temple(*payload)
        elif kind == "charms":
            self.draw_charms(payload)
        elif kind == "charmstats":
            self.show_charms()
        elif kind == "hello":
            self.say_hello(payload)
        elif kind == "news":
            self._found(payload)

    def _found(self, tag):
        """A newer version waits: the bar at the top and the menu say so until you change it. Without the bar a small
        label stands in its place for 6 seconds, and again every NEWS_MIN minutes."""
        self.news = tag
        self.draw_hud()
        self.show_notice()
        if SET["enabled"] and not SET["show_hud"]:
            w = wyglad
            parts, line = self._news_parts()
            im = w.label([("bag",)] + parts + [("sep",), ("thin", f"masz {VERSION}", w.MUTED)], line, k=self._scale(), h=42)
            self._clear("news")
            self._put_bar(im, "news")
            self.root.after(6000, lambda: self._clear("news"))
        try:
            self.icon.update_menu()
        except Exception:
            pass

    def say(self, text, seconds=8):
        g, k = game_rect(), max(.72, self._scale())
        x, y = (g[0] - VX + 30, g[1] - VY + 90) if g else (30 - VX, 90 - VY)
        self._clear("say")
        self._label(x, y, [("bag",), ("text", text, wyglad.CREAM)], "say", wyglad.GOLD_LINE, k=k, h=42)
        if self.say_job:
            self.root.after_cancel(self.say_job)
        self.say_job = self.root.after(seconds * 1000, lambda: self._clear("say"))

    # ---------- update by one click ----------
    def update_button(self):
        """(text, main?) of the button in the settings and in the menu of the icon."""
        if self.updating:
            return self.updating, False
        if self.news:
            return f"Aktualizuj do {self.news}", True
        return "Sprawdź aktualizację", False

    def _paint_menu(self):
        self.repaint = None
        if isinstance(self.menu, SettingsMenu) and self.menu.win:
            self.menu.paint()

    def _updating(self, text):
        self.updating = text
        self.q.put(("update", None))

    def update(self):
        """The button: looks for a newer version, or downloads it, changes the files and starts the program again."""
        if self.updating:
            return
        self.updating = "Sprawdzam..."
        threading.Thread(target=self._update, args=(bool(self.news),), daemon=True).start()

    def _update(self, install):
        try:
            try:
                release = self.prices._get(RELEASES)
                tag = release["tag_name"].lstrip("v")
            except Exception as e:
                raise aktualizacja.Problem("GitHub nie odpowiada. Spróbuj za chwilę.") from e
            if not newer(tag, VERSION):
                self.news = None
                self.q.put(("msg6", f"Masz najnowszą wersję ({VERSION})."))
                return
            if not install:                        # only a check: the button changes to "Aktualizuj"
                self.q.put(("news", tag))
                return
            self._updating("Pobieram...")
            aktualizacja.prepare(release, UA, lambda n: self._updating(f"Pobieram {n}%"))
            self._updating("Uruchamiam nową...")
            self.q.put(("msg", f"Wersja {tag} pobrana. Nakładka zniknie na kilkanaście sekund."))
            time.sleep(2)
            self.charms.save()
            self.money.save()
            aktualizacja.launch()
            try:
                self.icon.stop()
            except Exception:
                pass
            self.q.put(("quit", None))
            time.sleep(8)
            os._exit(0)                            # the window did not want to close
        except aktualizacja.Problem as e:
            self.q.put(("msg6", f"{e} Nic nie zmieniłem."))
        except Exception as e:
            print("Aktualizacja:", repr(e))
            self.q.put(("msg6", "Aktualizacja się nie udała. Nic nie zmieniłem."))
        finally:
            self._updating("")

    def after_update(self):
        """The first start after an update says how it went."""
        d = aktualizacja.result()
        if d:
            self.q.put(("msg6", f"Zaktualizowano do {d.get('version')}." if d.get("ok") else
                        f"Nie zaktualizowałem do {d.get('version')}: {d.get('why')}."))

    def show_notice(self, seconds=60):
        """The words of the author, red, under the bar. They come back every NEWS_MIN minutes until you update."""
        self._clear("notice")
        if self.notice_job:
            self.root.after_cancel(self.notice_job)
            self.notice_job = None
        if not (self.notice and self.news and SET["enabled"]):
            return
        im = wyglad.label([("big", self.notice, wyglad.URGENT)], wyglad.URGENT_LINE, k=self._scale(), h=46, thick=2.2)
        self._put_bar(im, "notice", 48)
        self.notice_job = self.root.after(seconds * 1000, self.hide_notice)

    def hide_notice(self):
        self.notice_job = None
        self._clear("notice")

    def _news_parts(self):
        """What the bar says about a newer version and the colour of its frame: red only for an important one."""
        parts = [("new", f"Nowa wersja {self.news}")] if self.news else []
        if parts and self.notice:                  # his words stand below, in their own frame
            return parts, wyglad.URGENT_LINE
        if parts and self.urgent:
            return parts + [("text", "Ważna aktualizacja!", wyglad.URGENT)], wyglad.URGENT_LINE
        return parts, wyglad.GOLD_LINE

    def say_hello(self, tag):
        """After the start: the price of Divine and the version. tag: newest version, or None when not known."""
        w, ex = wyglad, self.prices.ex_rate
        if not self.last_rows:
            self.hide()                            # "Pobieram ceny..."
        late = bool(tag) and newer(tag, VERSION)
        parts = [("bag",)]
        if ex:
            parts += [("text", "1", w.CREAM), ("icon", "divine"), ("text", f"= {ex:.0f}", w.CREAM), ("icon", "exalt"), ("sep",)]
        parts += [("text", f"Wersja {VERSION}", w.CREAM)]
        if tag and not late:
            parts += [("thin", "najnowsza", w.MUTED)]
        g, k = game_rect(), max(.72, self._scale())
        x, y = (g[0] - VX + 30, g[1] - VY + 40) if g else (30 - VX, 40 - VY)
        self._clear("hello")
        self._label(x, y, parts, "hello", w.GOLD_LINE, k=k, h=42)
        self.root.after(15000, lambda: self._clear("hello"))
        if late:
            self._found(tag)

    def draw_temple(self, pictures, done):
        """pictures: [(image, x, y)] on the desktop; done: event for the thread that waits for a clean screen."""
        self._clear("temple")
        was, self.temple_on = self.temple_on, bool(pictures)
        if pictures and not was and SET["hud_place"] == "center":
            self._clear("hud")                       # the bar would cover the name of the window
        elif was and not pictures:                   # hidden for a moment, or closed?
            self.root.after(1500, lambda: self.temple_on or self.draw_hud())
        for im, x, y in pictures:
            self._put(im, x - VX, y - VY, "temple")
        if done:
            self.root.update_idletasks()
            done.set()

    def hide(self):
        self.bars_at = []
        self.auto_shown = False
        self.pending, self.logged = None, False
        self._clear("rewards")
        self.visible = False

    def _clear(self, tag):
        self.canvas.delete(tag)
        self.pics[tag] = []

    def _put(self, im, x, y, tag):
        p = photo(im, self.root)
        self.pics.setdefault(tag, []).append(p)
        self.canvas.create_image(round(x), round(y), image=p, anchor="nw", tags=tag)
        return x + im.width

    def _label(self, x, cy, parts, tag, line=wyglad.GOLD_LINE, k=1.0, **more):
        """Label with its left edge at x, centred on cy. Returns the right edge."""
        im = wyglad.label(parts, line, k, **more)
        return self._put(im, x, cy - im.height / 2, tag)

    def _scale(self):
        g = game_rect()
        return (g[3] - g[1]) / 1440 if g else self.root.winfo_screenheight() / 1440

    def _game_center(self):
        g = game_rect()
        if g:
            return (g[0] + g[2]) / 2 - VX, g[1] - VY
        return -VX + self.root.winfo_screenwidth() / 2, -VY

    def draw_hud(self):
        self._clear("hud")
        if not SET["show_hud"] or not SET["enabled"] or (self.temple_on or self.console) and SET["hud_place"] == "center":
            return
        w, k = wyglad, self._scale()
        parts, line = self.money_parts()
        news, news_line = self._news_parts()
        self.bar_was = parts, line
        im = w.label(parts + ([("sep",)] + news if news else []), news_line if news else line, k=k, h=42)
        self._put_bar(im, "hud")

    # ---------- experience ----------
    def xp_parts(self, short):
        """What the bar of experience says: (level, p, gain, lost, past, parts, frame), or None when there is nothing to say."""
        w, r, sep = wyglad, self.xp.result(), ("sep",)
        if not r:
            return None
        lvl, pct = r["lvl"], ("big", f"{int(r['p'] * 100 + 1e-6)}%", w.CREAM)
        head = str(lvl or "?"), round(r["p"], 3), round(r["gain"], 3), round(r["lost"], 3), round(r["past"], 3)
        if r["up"] and lvl:
            parts = [("title", "Nowy poziom!", w.GREEN)]
            if r["took"]:
                parts += [sep, ("thin", f"{lvl - 1} zajął", w.MUTED), ("big", play_time(r["took"]), w.CREAM)]
            return *head, parts, w.GREEN
        if r["flash"]:                                             # a map has just ended
            part, sec = r["flash"]
            return *head, [pct, sep, ("big", f"+{decimal(part * 100)}%", w.GREEN), ("thin", "w", w.MUTED), ("big", play_time(max(60, sec)), w.CREAM)] \
                + ([] if short else [("thin", "z tej mapy", w.MUTED)]), w.GREEN
        parts = [pct]
        if r["lost"] >= .005:
            parts += [("skull", w.RED), ("big", f"-{r['lost'] * 100:.0f}%", w.RED)]
        elif r["run"] >= .0005 and lvl != 100:                    # what this map gave; blue when it is over
            parts += [("small", f"+{decimal(r['run'] * 100)}%", w.UP if r["over"] else w.GREEN)]
        line = w.URGENT_LINE if r["hurt"] else w.GOLD_LINE
        if lvl == 100:
            return *head, [("title", "Najwyższy poziom", w.GOLD)], line
        if r["left"] is None:
            wait = "liczę tempo" + ("" if short else ", zagraj chwilę") if lvl else ("otwórz menu" if self.xp_bar.pad else "naciśnij C") + ("" if short else ", odczytam poziom")
            return *head, parts + [sep, ("thin", wait, w.MUTED)], line if r["hurt"] else w.LINE
        # the pace on the maps now; a dash after a break, until there is a minute of play to count from
        pace = doswiadczenie.million(r["now"]) if r["now"] else decimal(r["now_part"] * 100) + "%" if r["now_part"] else None
        parts += [sep, ("big", pace, w.CREAM) if pace else ("thin", "—", w.MUTED), ("thin", "/ h", w.MUTED), sep]
        if not short:
            parts += [("title", f"Lvl {lvl + 1}" if lvl else "Następny", w.GOLD), ("thin", "za", w.MUTED)]
        left = r["left"]
        return *head, parts + [("big", play_time(left) if left < 100 * 3600 else "ponad 100 h", w.CREAM if r["hurt"] else w.GREEN)] \
            + ([sep, ("thin", ("" if r["lost"] >= .005 else "ok. ") + maps_pl(r["maps"]), w.MUTED)] if r["maps"] and not short else []), line

    def draw_xp(self):
        """Just above the bar of experience of the game; never on it, because we read it."""
        self._clear("xp")
        g = game_rect()
        if not SET["xp"] or not SET["enabled"] or self.temple_on or self.console or not g:
            return
        k, step = self._scale(), self.xp_bar.step or 51.5
        room = (235 + 9 * step - 50) * k                      # from the clock to the arrow of the passive tree
        for short in (True,) if SET["bar_short"] else (False, True):
            parts = self.xp_parts(short)
            if not parts:
                return
            im = wyglad.xp_label(*parts, k)
            if im.width <= room:
                break
        mid = (g[0] + g[2]) / 2 - VX
        x, m = mid - im.width / 2, 0
        if not self.xp_bar.pad:
            x = min(x, mid + 235 * k - im.width)
        if self.xp.boom and self.xp.boom != self.xp_boom:     # a map has just ended: the flash starts
            self.xp_boom = self.xp.boom
            if time.time() - self.xp_boom < 3 and self.xp_frame is None:
                self.xp_frame = 0
                self.root.after(50, self._xp_flash)
        if self.xp_frame is not None:
            im, m = wyglad.burst(im, self.xp_frame, k)
        # with a controller the buttons of the skills are there: the label goes above the whole panel
        y = g[3] - VY - (200 if self.xp_bar.pad else 27) * k - im.height
        self._put(im, x - m, y, "xp")
        if self.tribute.value is not None:                    # the bar covers this number of the game: here it is again
            w = wyglad
            im2 = w.label([("text", "Tribute", w.MUTED), ("big", f"{self.tribute.value:,}".replace(",", " "), w.GOLD)], w.RED, k)
            self._put(im2, mid - im2.width / 2, y + m - im2.height - 6 * k, "xp")

    def _xp_flash(self):
        self.xp_frame = self.xp_frame + 1 if self.xp_frame + 1 < wyglad.BURST else None
        if self.xp_frame is not None:
            self.root.after(50, self._xp_flash)
        self.draw_xp()

    def _ritual(self, sct, rect, now):
        """Rituals on the map: how much Tribute there is. The bar of experience lies over the number, so for the few
        milliseconds of this one picture Windows leaves our window out of it; on the monitor nothing changes."""
        t = self.tribute
        if self.xp_bar.pad or self.temple_on or self.console or self.covered or self.away:
            t.value = t.last = None
            return
        def grab(box):
            shot = sct.grab(t.area(rect, box))
            return np.frombuffer(shot.rgb, np.uint8).reshape(shot.height, shot.width, 3)
        if not t.there(grab(t.SIDE)):
            t.see(None)
            return
        if now - self.ritual_at < 1.9 or not self.top:
            return
        self.ritual_at = now
        u, h = ctypes.windll.user32, ctypes.c_void_p(self.top)
        if not u.SetWindowDisplayAffinity(h, 0x11):           # Windows older than 2004 cannot do it
            return
        try:
            img = grab(t.SPOT)
        finally:
            u.SetWindowDisplayAffinity(h, 0)
        n = t.number(img, ocr_lines)
        if n is None and now - self.ritual_saved > 60:        # to see later why it was not read
            self.ritual_saved = now
            from PIL import Image
            Image.fromarray(img).save(os.path.join(HERE, "rytual_odczyt.png"))
        t.see(n)

    def _xp_card(self, sct, rect):
        """The player has opened the window of the character: its name and level are there."""
        try:
            shot = sct.grab(self.xp_card.area(rect))
            got = self.xp_card.look(np.frombuffer(shot.rgb, np.uint8).reshape(shot.height, shot.width, 3), ocr_lines)
            if got and self.xp.seen_card(*got):
                self.xp.save()
                self.q.put(("msg", f"Mam Twoją postać: {self.xp.me}, poziom {self.xp.level}" if self.xp.me != "Postać" else f"Mam Twój poziom: {self.xp.level}"))
        except Exception as e:
            print("Okno postaci:", repr(e))

    def watch_xp(self):
        """The bar of experience and the lines about levels and deaths in the log (background thread)."""
        import mss
        log, last, looked, missed, names = doswiadczenie.Log(), time.time(), 0.0, 0, None
        with (getattr(mss, "MSS", None) or mss.mss)() as sct:
            while True:
                time.sleep(1 if missed < 30 or self.xp_bar.step else 5)
                try:
                    now = time.time()
                    dt, last = min(now - last, 10.0), now
                    hwnd, rect = game_window(), game_rect()
                    p = None
                    if SET["xp"] and SET["enabled"] and hwnd and rect:
                        if now - looked > 60:
                            looked = now
                            log.follow(zarobek.game_log_path(hwnd))
                        events = log.read()
                        if log.path and not self.xp.started:
                            self.xp.history(events)
                            events = []
                        shot = sct.grab(self.xp_bar.area(rect))
                        p = self.xp_bar.read(np.frombuffer(shot.rgb, np.uint8).reshape(shot.height, shot.width, 3))
                        missed = 0 if p is not None else missed + 1
                        self.xp.step(now, dt, self.resting, p, events, self.area)
                        self._xp_card(sct, rect)
                        self._ritual(sct, rect, now)
                        mine = self.xp.me, tuple(self.xp.mine())
                        if mine != names:
                            names = mine
                            self.q.put(("update", None))       # the menu of the icon lists them
                    says = SET["xp"] and self.xp_parts(SET["bar_short"])
                    if (says, self.xp_bar.pad, self.tribute.value) != self.xp_was:
                        self.xp_was = says, self.xp_bar.pad, self.tribute.value
                        self.q.put(("xp", None))
                except Exception as e:
                    print("Doświadczenie:", repr(e))
                    time.sleep(10)

    def money_parts(self):
        """What the bar says about the earnings, and the colour of its frame."""
        w, r, short = wyglad, self.money.result(), SET["bar_short"]
        title = [("bag",)] + ([] if short else [("title", "Zarobek", w.GOLD)])
        if not r["on"]:
            return title + [("thin", "otwórz skrzynię" + ("" if short else ", żeby zacząć liczyć"), w.MUTED)], w.LINE
        up = round(r["total"], 1) >= 0
        parts = title + [("big", signed(r["total"]), w.GREEN if up else w.DOWN), ("icon", "divine")]
        if r["rate"] is not None:
            rate = [("big", decimal(r["rate"]), w.CREAM), ("icon", "divine")]
            parts += [("sep",)] + (rate + [("thin", "/ h", w.MUTED)] if short else [("title", "Na godzinę", w.GOLD)] + rate)
        if r["idle"]:
            return parts + [("sep",), ("thin", "pauza", w.DOWN)], w.LINE
        if r["stale"]:
            return parts + [("sep",), ("thin", "odłóż łup" + ("" if short else " do skrzyni"), w.DOWN)], w.LINE
        if not short:
            parts += [("sep",), ("thin", play_time(r["played"]), w.MUTED)]
        return parts, w.GOLD_LINE

    def show_expo(self, seconds):
        """The Expedition counter, under the bar, for a moment."""
        w, h = wyglad, self.history
        tc, td = h.today()
        self._clear("expo")
        im = w.label([("title", "Expedition", w.GOLD), ("thin", windows_pl(h.session_count), w.MUTED),
                      ("big", decimal(h.session_div), w.CREAM), ("icon", "divine"), ("sep",),
                      ("title", "Dziś", w.GOLD), ("thin", windows_pl(tc), w.MUTED),
                      ("big", decimal(td), w.CREAM), ("icon", "divine")], w.UP, k=self._scale(), h=42)
        self._put_bar(im, "expo", 100 if self.notice_job else 48)
        if self.expo_job:
            self.root.after_cancel(self.expo_job)
        self.expo_job = self.root.after(seconds * 1000, lambda: self._clear("expo"))

    def money_rows(self):
        """(rows, note, the row to mark, text when there is nothing): the same for the label over the game and for the window."""
        w, r = wyglad, self.money.result()
        if not r["on"]:
            return [], None, None, "Otwórz skrzynię, żeby zacząć liczyć."
        rows = [[(name, color, "l"), (signed(v), w.GREEN if color == w.GOLD and v > -.05 else w.CREAM, "r"), ("icon", "divine")]
                for name, v, color in (("Gotówka", r["cash"], w.MUTED), ("Towar po cenie z poe.ninja", r["goods"], w.MUTED),
                                       ("Razem", r["total"], w.GOLD), ("Sprzedane później", r["sold"], w.MUTED),
                                       ("Wydane", -r["spent"], w.MUTED), ("Na czysto", r["total"] - r["spent"], w.GOLD))]
        if r["spent"] > .05:
            rows[4][1] = (rows[4][1][0], w.DOWN, "r")
        return rows, self.read_ago(r), 2, None

    @staticmethod
    def read_ago(r):
        m = int((r["ago"] or 0) // 60)
        return "Ostatni odczyt skrzyni: " + ("przed chwilą." if m < 1 else f"{m} min temu." if m < 60 else f"{m // 60} h {m % 60} min temu.")

    def show_money(self):
        """ALT+[: the Expedition counter and where the earnings come from. The second press hides them."""
        if self.money_job:
            self.root.after_cancel(self.money_job)
            self.hide_money()
            self._clear("expo")
            return
        self.show_expo(12)
        rows, note, best, empty = self.money_rows()
        im = wyglad.panel("Zarobek w tej sesji", rows or [[(empty, wyglad.CREAM, "l")]], self._scale(), note, best=best)
        self.hide_days()
        self._clear("popup")                      # the ranking stands in the same place
        self._clear("money")
        self._put_bar(im, "money", 152 if self.notice_job else 100)
        self.money_job = self.root.after(12000, self.hide_money)

    def days_rows(self):
        w = wyglad
        days, week, all_ = self.money.summary()

        def row(name, total, sold, seconds, color):
            return [(name, color, "l"), (signed(total), w.GREEN if total > -.05 else w.DOWN, "r"), ("icon", "divine"),
                    (decimal(total / seconds * 3600) + " / h" if seconds >= 300 else "", w.CREAM, "r"),
                    (play_time(seconds), w.MUTED, "r"), ("sprzedane " + signed(sold) if sold >= .05 else "", w.MUTED, "l")]
        days = [d for d in days if abs(d[1]) >= .05 or d[2] >= .05 or d[3] >= 300]
        rows = [row(f"{d.day:02}.{d.month:02} " + ("pon.", "wt.", "śr.", "czw.", "pt.", "sob.", "niedz.")[d.weekday()], *v, w.CREAM)
                for d, *v in days[:10]]
        if len(days) > 1:
            rows += [row("Ostatnie 7 dni", *week, w.GOLD), row("Razem", *all_, w.GOLD)]
        return (rows, "Sprzedane liczą się osobno, nie wchodzą do zarobku." if any(d[2] >= .05 for d in days) else None, None,
                "Jeszcze nic. Otwórz skrzynię i zagraj chwilę.")

    def show_days(self):
        """ALT+]: the earnings day by day. The second press hides them."""
        if self.days_job:
            self.hide_days()
            return
        rows, note, _, empty = self.days_rows()
        self._popup("Zarobek dzień po dniu", rows or [[(empty, wyglad.CREAM, "l")]], note, seconds=20)
        self.days_job = self.root.after(20000, self.hide_days)

    def hide_days(self):
        if self.days_job:
            self.root.after_cancel(self.days_job)
            self.days_job = None
            self._clear("popup")

    def hide_money(self):
        self.money_job = None
        self._clear("money")

    def _put_bar(self, im, tag, lower=0):
        """At the top of the game: left, middle or right, as chosen in the settings."""
        k = self._scale()
        cx, top = self._game_center()
        g, x = game_rect(), cx - im.width / 2
        if g and SET["hud_place"] == "left":
            x = g[0] - VX + 12 * k
        elif g and SET["hud_place"] == "right":
            x = g[2] - VX - im.width - 12 * k
        self._put(im, x, top + (4 + lower) * k, tag)

    def redraw(self):
        """Draw the same rewards again (rune icons just read, or a change in the rune menu)."""
        if self.visible and self.last_rows:
            self._draw(self.last_rows)

    def settings_menu(self, asked=None):
        self.open_menu("settings", asked)

    def rune_menu(self, asked=None):
        self.open_menu("runes", asked)

    keys, actions = None, {}

    def key_table(self):
        return [(key_of(i), f) for i, f in self.actions.items()]

    def bind_keys(self):
        """The shortcuts have changed: they work from now on, and the menu of the icon shows them."""
        if self.keys:
            self.keys.table = [(*key_codes(k), f) for k, f in self.key_table()]
        self.q.put(("update", None))

    def session_menu(self, asked=None):
        """ALT+\\: what this session gave. The second press closes it."""
        self.open_menu("session", asked)

    def session_data(self):
        w, r = wyglad, self.money.result()
        got, facts = r["total"], []
        if r["on"]:
            big = (f"Zarobek w tej sesji, {play_time(r['played'])}", signed(got), w.GREEN if got > -.05 else w.DOWN)
            if r["rate"] is not None:
                facts.append((decimal(r["rate"]), True, "na godzinę"))
            facts.append((decimal(got - r["spent"]), True, "na czysto"))
            note = self.read_ago(r)
        else:
            big, note = ("Otwórz skrzynię, żeby zacząć liczyć zarobek.", None, w.CREAM), ""
        facts.append((str(self.history.session_count), False, "nagrody Expedition"))
        if SET["xp"]:
            facts.append((signed(self.xp.total * 100) + "%", False, "doświadczenia"))
        rows, week, _ = self.money.summary()
        have, today = {d[0]: d[1] for d in rows}, zarobek.day_of()
        days = [today - datetime.timedelta(days=i) for i in range(6, -1, -1)]
        now = datetime.datetime.now()
        month = ("stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca", "lipca", "sierpnia", "września", "października", "listopada", "grudnia")
        return {"big": big, "facts": facts, "note": note, "week": decimal(week[0]),
                "state": ("Liczę zarobek", w.GREEN) if r["on"] else ("Czekam na skrzynię", w.GOLD),
                "clock": f"{now.day} {month[now.month - 1]}, {now:%H:%M}",
                "tiles": [(p, t, key_name(key_of(p))) for p, t in (("money", "Skąd zarobek"), ("runes", "Runy"), ("settings", "Ustawienia"))],
                "best": [(f"{x[3]}× {x[2]}", f"{x[5]:.2f}".replace(".", ","), f"{x[0][8:10]}.{x[0][5:7]}", self.item_pic(x[2])) for x in self.history.top(4)],
                "days": [("dziś" if d == today else f"{d.day:02}.{d.month:02}", have.get(d, 0.0), decimal(have[d]) if d in have else "-") for d in days]}

    def open_menu(self, page, asked=None):
        """The window on this page. The second press of the same key closes it, another key only changes the page.
        asked: when the key was pressed. A second press before the window appeared must not close it again."""
        if asked and asked < self.menu_ready + 0.3:
            return
        if self.menu and self.menu.win:
            if self.menu.page == page:
                self.menu.close()
            else:
                self.menu.go(page)
            self.menu_ready = time.time()
            return
        before = set(self.root.winfo_children())
        try:
            g = game_rect()
            k = min(.6 * (g[2] - g[0]) / wyglad.WIN_W, .7 * (g[3] - g[1]) / wyglad.WIN_H) if g else 1.3 * self._scale()      # 60% of the screen
            self.menu = SettingsMenu(self, k, page)
            cx, cy = ((g[0] + g[2]) / 2, (g[1] + g[3]) / 2) if g else (self.root.winfo_screenwidth() / 2,
                                                                      self.root.winfo_screenheight() / 2)
            self.menu.place(cx, cy)
        except Exception as e:
            import traceback
            traceback.print_exc()                      # goes to program.log
            for w in set(self.root.winfo_children()) - before:
                w.destroy()
            self.menu = None
            self._popup("Okno się nie otworzyło", [[(repr(e)[:70], wyglad.CREAM, "l")]],
                        "Wyślij plik program.log z folderu programu.")
        self.menu_ready = time.time()

    def reset_session(self):
        """Everything this session counts begins from zero; the days, the ranking and the history stay."""
        self.money.reset()
        self.history.reset_session()
        self.xp.total = 0.0
        self.q.put(("hud", None))

    def item_pic(self, name):
        """Picture of a reward, or None. One we do not have yet is fetched in the background and is there the next time."""
        k = name.lower()
        if k not in self.item_pics:
            url = self.prices.art.get(k, "")
            if not url.startswith("https://"):
                return None
            self.item_pics[k] = None

            def load():
                try:
                    im = Image.open(skrzynia.fetch(os.path.join(HERE, "ikony"), name, url, UA)).convert("RGBA")
                    self.item_pics[k] = im.crop(im.getchannel("A").getbbox())
                    self.q.put(("update", None))           # an open window draws itself again
                except Exception as e:
                    print("Obrazek:", name, repr(e))
            threading.Thread(target=load, daemon=True).start()
        return self.item_pics[k]

    def _reward(self, x):
        return self.item_pic(x[2]), f"{x[3]}× {x[2]}", f"{x[5]:.2f}".replace(".", ","), f"{x[0][8:10]}.{x[0][5:7]}, {x[1][:5]}"

    def ranking_page(self):
        rows = [self._reward(x) for x in self.history.top(10)]
        return rows, "Wartość z chwili wyboru nagrody." if rows else "", "Pusto. Otwórz kilka okien z nagrodami."

    def history_page(self):
        rows = [self._reward(x) for x in self.history.last(13)]
        return rows, "Najnowsze na górze. Całość jest w pliku historia.csv." if rows else "", "Pusto. Otwórz kilka okien z nagrodami."

    def reward_row(self, x, *first):
        w = wyglad
        return [*first, (f"{x[3]}× {x[2]}", w.CREAM, "l"), (f"{x[5]:.2f}".replace(".", ","), w.CREAM, "r"), ("icon", "divine"),
                (f"{x[0][8:10]}.{x[0][5:7]}, {x[1][:5]}", w.MUTED, "l")]

    def ranking_rows(self, n=5):
        w, rows = wyglad, []
        for i, x in enumerate(self.history.top(n), 1):
            rows.append(self.reward_row(x, ("num", str(i), w.GREEN if i == 1 else w.GOLD_LINE)))
            if i == 1:
                rows[0][2] = (rows[0][2][0], w.GREEN, "r")
        return rows, None, 0 if rows else None, "Pusto. Otwórz kilka okien z nagrodami."

    def charm_rows(self):
        w, ch = wyglad, self.charms
        h = ch.seconds / 3600
        return ([[("num", str(i + 1), w.GOLD_LINE), (f"Charm {name}", w.CREAM, "l"), (f"{ch.count[i]}×", w.GOLD, "r"),
                  (f"~{ch.count[i] / h:.0f} na godzinę" if h > 0.05 else "", w.MUTED, "l")] for i, name in enumerate(("lewy", "środkowy", "prawy"))],
                f"Od {ch.since}, licznik działał {int(ch.seconds // 3600)} h {int(ch.seconds % 3600 // 60)} min", None, "")

    def xp_rows(self):
        """(share of the level, part of it from this map, rows, text when there is nothing)"""
        w, r = wyglad, self.xp.result() if SET["xp"] else None
        if not r:
            return 0, 0, [], "Zagraj chwilę, zaraz policzę." if SET["xp"] else "Włącz „Pasek doświadczenia” w ustawieniach, zakładka „Na ekranie”."
        lvl = r["lvl"]
        pace = doswiadczenie.million(r["now"]) + " / h" if r["now"] else decimal(r["now_part"] * 100) + "% / h" if r["now_part"] else "—"
        rows = [("Poziom", str(lvl) if lvl else "otwórz okno postaci", w.GOLD), ("Do następnego uzbierane", decimal(r["p"] * 100) + "%", w.CREAM),
                ("Ta mapa" if not r["over"] else "Poprzednia mapa", signed(r["run"] * 100) + "%", w.UP if r["over"] else w.GREEN),
                ("Cała sesja", signed(self.xp.total * 100) + "%", w.GREEN if self.xp.total > -.0005 else w.DOWN), ("Tempo na mapach", pace, w.CREAM)]
        if lvl != 100:
            rows.append(("Następny poziom za", "liczę tempo" if r["left"] is None else play_time(r["left"]) if r["left"] < 360000 else "ponad 100 h", w.GREEN))
            if r["maps"]:
                rows.append(("To około", maps_pl(r["maps"]), w.CREAM))
        return r["p"], max(0, r["run"]), [[(a, w.MUTED, "l"), (b, c, "r")] for a, b, c in rows], ""

    def show_ranking(self):
        rows, _, best, empty = self.ranking_rows()
        self._popup("Najlepsze nagrody z ekspedycji", rows, None if rows else empty, best)

    def _popup(self, title, rows, note=None, best=None, seconds=12):
        self.hide_days()
        self._clear("popup")
        if self.money_job:                         # it stands in the same place
            self.root.after_cancel(self.money_job)
            self.hide_money()
        k = self._scale()
        cx, top = self._game_center()
        im = wyglad.panel(title, rows, k, note, best)
        self._put(im, cx - im.width / 2, top + 64 * k, "popup")
        if self.popup_job:
            self.root.after_cancel(self.popup_job)
        self.popup_job = self.root.after(seconds * 1000, lambda: self._clear("popup"))

    def draw_stash(self, info):
        """info: (game rect, tab, [(name, count, slot)]) or None to hide. Value of every stack, and the sum."""
        self._clear("stash")
        rate = self.prices.ex_rate
        if not info or not rate:
            return
        w = wyglad
        rect, tab, items, *pad = info                             # pad: the panel of the controller layout
        s = (rect[3] - rect[1]) / 1440
        ox, oy = rect[0] - VX, rect[1] - VY
        if pad:
            ox, oy = ox + pad[0][0] * s, oy + pad[0][1] * s
        total, unknown = 0.0, 0
        low = 0 if items[0][2] in skrzynia.LAYOUTS[tab] else skrzynia.FOLDER     # a tab in a folder
        for name, count, (_, x, y, _, h) in items:
            one = self.prices.full(name)
            if one is None:
                unknown += 1
                im = w.stash_tag("?", None, s)
            else:
                ex = one * count
                total += ex
                kind, v = ("divine", ex / rate) if ex >= rate else ("exalt", ex)
                im = w.stash_tag(fmt_stash(v), kind, s)
            # stays inside the slot border: the border is how the program knows the slot is visible
            self._put(im, ox + (x + 7) * s, oy + (y + h - 7) * s - im.height, "stash")
        parts = [("bag",), ("title", skrzynia.TITLES[tab], w.GOLD), ("big", f"{total / rate:.1f}", w.CREAM), ("icon", "divine")]
        if unknown:
            parts += [("sep",), ("thin", f"bez ceny: {unknown}", w.MUTED)]
        self._label(ox + 24 * s, oy + (1042 + low) * s, parts, "stash", k=s, h=42)

    def draw_charms(self, info):
        """info: (game rect, [slots visible now]) or None to hide. One "xN" per charm, top-left corner."""
        self._clear("charms")
        if not info:
            return
        rect, slots = info
        s = (rect[3] - rect[1]) / 1440
        for i in slots:
            self._put(wyglad.charm_tag(self.charms.count[i], s), rect[0] - VX + CHARM_BOXES[i][0] * s + 1,
                      rect[1] - VY + CHARM_BOXES[i][1] * s + 1, "charms")

    def show_charms(self):
        rows, note, _, _ = self.charm_rows()
        self._popup("Użycia charmów", rows, note)

    # reads the charm digits (background thread); only looks at the screen
    # prices in the stash (background thread)
    def watch_stash(self):
        import cv2
        import mss
        st = skrzynia.Stash(os.path.join(HERE, "ikony"), UA)
        shop = skrzynia.Earnings(st.counts, st.icons)
        rect, rect_t, shown, asked, at = None, 0.0, None, 0.0, (0, 0)
        with (getattr(mss, "MSS", None) or mss.mss)() as sct:
            while True:
                time.sleep(STASH_POLL_SEC)
                try:
                    now, new = time.time(), None
                    if now - rect_t > 2:
                        rect, rect_t = game_rect(), now
                    if SET["enabled"] and (SET["stash"] or SET["show_hud"]) and rect and not self.covered:
                        if now - asked > 600 or (not st.icons.img and now - asked > 30):
                            asked = now
                            st.icons.load(self.prices.pics)       # only what is not on disk yet
                        k = (rect[3] - rect[1]) / 1440
                        if st.last is None:                    # closed: look only at a piece of its title
                            at = None
                            for box, test in ((skrzynia.PLATE, skrzynia.is_open), (skrzynia.PAD_CLASP, skrzynia.is_open_pad)):
                                x, y, w, h = box
                                shot = sct.grab({"left": rect[0] + round(x * k), "top": rect[1] + round(y * k),
                                                 "width": round(w * k), "height": round(h * k)})
                                there = test(np.frombuffer(shot.raw, np.uint8).reshape(shot.height, shot.width, 4)[..., :3])
                                if there:
                                    at = (0, 0) if there is True else (round(x * k) / k + there[0], round(y * k) / k + there[1])
                                    break
                            if at is None:
                                if shown is not None:
                                    shown = None
                                    self.q.put(("stash", None))
                                continue
                        if at[0] > skrzynia.PAD[0] + skrzynia.PAD_SHOP:    # a controller, the shop of Ange
                            def piece(dx, dy, w, h):       # counted from the clasp
                                shot = sct.grab({"left": rect[0] + round((at[0] - skrzynia.PAD[0] + 356 + dx) * k),
                                                 "top": rect[1] + round((at[1] - skrzynia.PAD[1] + 114 + dy) * k),
                                                 "width": round(w * k), "height": round(h * k)})
                                return np.frombuffer(shot.raw, np.uint8).reshape(shot.height, shot.width, 4)[..., :3]
                            if skrzynia.is_earnings_pad(piece(*skrzynia.PAD_WORD)):
                                money = shop.look(*skrzynia.pad_earnings(piece(*skrzynia.PAD_GRID)))
                                if money[1]:
                                    self.money.shop(money[0])
                            if shown is not None:
                                shown = None
                                self.q.put(("stash", None))
                            continue
                        shot = sct.grab({"left": rect[0] + round(at[0] * k), "top": rect[1] + round(at[1] * k),
                                         "width": round(skrzynia.W * k), "height": round(skrzynia.H * k)})
                        img = np.frombuffer(shot.raw, np.uint8).reshape(shot.height, shot.width, 4)[..., :3]
                        if img.shape[:2] != (skrzynia.H, skrzynia.W):
                            img = cv2.resize(img, (skrzynia.W, skrzynia.H),
                                             interpolation=cv2.INTER_AREA if k > 1 else cv2.INTER_CUBIC)
                        money = shop.look(img)
                        if money:
                            if money[1]:
                                self.money.shop(money[0])
                            st.last = None
                            if shown is not None:
                                shown = None
                                self.q.put(("stash", None))
                            continue
                        tab, items, wait = st.look(img)
                        if st.full and self.prices.ex_rate:
                            t, counts, free_known = st.full
                            if self.money.see(t, counts, free_known, skrzynia.OWN[t]):
                                self.q.put(("hud", None))
                        if tab and items and not wait and SET["stash"]:
                            new = (rect, tab, items, at) if at[0] else (rect, tab, items)
                    if new != shown:
                        shown = new
                        self.q.put(("stash", new))
                except Exception as e:
                    print("Skrzynia:", e)
                    time.sleep(2)

    def watch_play(self):
        """The time of play for the earnings per hour (background thread)."""
        log, last, looked = zarobek.GameLog(), time.time(), 0.0
        while True:
            time.sleep(2)
            try:
                now = time.time()
                dt, last = min(now - last, 10.0), now
                hwnd = game_window()
                if not hwnd:
                    continue
                if now - looked > 60:
                    looked = now
                    try:
                        log.follow(zarobek.game_log_path(hwnd))
                    except Exception as e:
                        print("Dziennik gry:", e)
                log.read()
                if log.path:
                    self.money.gap(log.visits)
                self.area = log.area
                self.resting = log.afk or bool(log.area) and zarobek.resting(log.area)
                self.money.tick(now, dt, log.idle(now), log.sale, log.deal, log.order)
                if self.money_parts() != self.bar_was:
                    self.q.put(("hud", None))
            except Exception as e:
                print("Czas gry:", e)
                time.sleep(10)

    def watch_charms(self):
        import mss
        reader = CharmReader()
        ch = self.charms
        rect, rect_t, shown, last_ok, last_t = None, 0.0, None, 0.0, time.time()
        bad_since, saved_dbg = [0.0] * 3, 0
        with (getattr(mss, "MSS", None) or mss.mss)() as sct:
            while True:
                time.sleep(CHARM_POLL_SEC)
                try:
                    now = time.time()
                    dt, last_t = min(now - last_t, 1.0), now
                    if not (SET["enabled"] and SET["charms"]):
                        ch.reset_state()
                        if shown:
                            shown = None
                            self.q.put(("charms", None))
                        continue
                    if now - rect_t > 2:
                        rect, rect_t = game_rect(), now
                    if rect:
                        box, _ = charm_area(rect)
                        shot = sct.grab(box)
                        img = np.frombuffer(shot.rgb, np.uint8).reshape(shot.height, shot.width, 3)
                        crops = charm_crops(img)
                        vals = [reader.read(i, g)[0] for i, (g, _) in enumerate(crops)]
                    else:
                        img, vals, crops = None, [None] * 3, None
                    for i, v in enumerate(vals):
                        ch.update(i, v, now, crops[i][1] if crops else None)
                    if any(vals):
                        last_ok = now
                        ch.seconds += dt
                        if now - ch.saved > 60:
                            ch.save()
                        # one charm unreadable while others are fine: keep a picture for diagnosis
                        for i, v in enumerate(vals):
                            if v or not ch.seen[i]:
                                bad_since[i] = now
                            elif now - bad_since[i] > 3 and saved_dbg < 10:
                                os.makedirs(CHARM_DEBUG, exist_ok=True)
                                Image.fromarray(img).save(os.path.join(CHARM_DEBUG, f"charm{i + 1}_{int(now)}.png"))
                                saved_dbg, bad_since[i] = saved_dbg + 1, now + 30
                    if now - last_ok < 3 and rect:
                        slots = tuple(i for i in range(3) if ch.seen[i])
                        new = (rect, slots, tuple(ch.count))
                    else:
                        new = None
                    if new != shown:
                        shown = new
                        self.q.put(("charms", new[:2] if new else None))
                except Exception as e:
                    print("Charmy:", e)
                    time.sleep(2)

    # the Temple Console (background thread)
    def watch_temple(self):
        import mss
        keeper = swiatynia.Watcher(os.path.join(HERE, "temple_zapis"))
        rect, rect_t, shown, opened = None, 0.0, False, False

        def show(pictures, wait=False):
            nonlocal shown
            done = threading.Event() if wait else None
            shown = bool(pictures)
            self.q.put(("temple", (pictures, done)))
            if done:
                done.wait(1.0)
                time.sleep(0.12)                     # until the screen is really clean
        with (getattr(mss, "MSS", None) or mss.mss)() as sct:
            def grab(x, y, w, h):
                """Piece of the game picture as if it were 1440 high."""
                import cv2
                k = (rect[3] - rect[1]) / 1440
                shot = sct.grab({"left": rect[0] + round(x * k), "top": rect[1] + round(y * k),
                                 "width": round(w * k), "height": round(h * k)})
                a = np.frombuffer(shot.rgb, np.uint8).reshape(shot.height, shot.width, 3)
                return a if a.shape[:2] == (h, w) else cv2.resize(
                    a, (w, h), interpolation=cv2.INTER_AREA if k > 1 else cv2.INTER_CUBIC)
            while True:
                time.sleep(0.35)
                try:
                    if time.time() - rect_t > 2:
                        rect, rect_t = game_rect(), time.time()
                    if not (SET["enabled"] and SET["temple"] and rect) or self.covered:
                        keeper.forget()
                        if opened:
                            opened = False
                            self.q.put(("console", False))
                        if shown:
                            show([])
                        continue
                    if swiatynia.WANT != SET["temple_want"]:
                        swiatynia.WANT = SET["temple_want"]
                        keeper.forget()
                    k = (rect[3] - rect[1]) / 1440
                    width = round((rect[2] - rect[0]) / k)
                    todo = keeper.step(lambda x, y, w, h: grab(x, y, w, h), width)
                    if keeper.open != opened:
                        opened = keeper.open
                        self.q.put(("console", opened))
                    if todo == "hide":
                        if shown:
                            show([])
                    elif todo == "again":
                        show([(im, rect[0] + x, rect[1] + y) for im, x, y in
                              swiatynia.draw(*keeper.last, rect[2] - rect[0], k, keeper.now)])
                    elif todo == "read":
                        if shown:
                            show([], wait=True)
                        found = keeper.read(grab(0, 0, width, 1440))
                        if found:
                            show([(im, rect[0] + x, rect[1] + y) for im, x, y in
                                  swiatynia.draw(*found, rect[2] - rect[0], k)])
                except Exception as e:
                    print("Temple:", repr(e))
                    time.sleep(2)

    def watch_news(self):
        """Is there a newer version on GitHub? Asked at the start and then every NEWS_MIN minutes. The bar
        keeps the notice; without the bar the label goes away, so it comes back every time until you update."""
        told, first, said = None, True, ""
        while True:
            tag = None
            try:
                if SET["news"]:
                    release = self.prices._get(RELEASES)
                    tag = release["tag_name"].lstrip("v")
                    self.notice = notice_of(release)
                    self.urgent = "ważna aktualizacja" in (release.get("name") or "").lower()
            except Exception as e:
                print("Nie sprawdziłem nowej wersji:", e)
            if first:
                for _ in range(60):                # the prices come a moment after the start
                    if self.prices.ex_rate:
                        break
                    time.sleep(.5)
                self.q.put(("hello", tag))
            elif SET["news"] and newer(tag or told or VERSION, VERSION) and (
                    newer(tag or VERSION, told or VERSION) or not SET["show_hud"] or self.notice or said):
                while self.covered or self.away:                # you would not see it now
                    time.sleep(3)
                self.q.put(("news", tag or told))
            if tag and newer(tag, told or VERSION):
                told = tag
            first, said = False, self.notice
            time.sleep(NEWS_MIN * 60)

    def _draw(self, rows, message=None):
        w, k = wyglad, max(.72, self._scale())
        self._clear("rewards")
        if message:
            g = game_rect()
            mx0, my0 = (g[0] - VX + 30, g[1] - VY + 40) if g else (30 - VX, 40 - VY)
            self._label(mx0, my0, [("bag",), ("text", message, w.CREAM)], "rewards", k=k, h=42)
        if rows and self.prices.ex_rate:
            self.last_rows = rows
            p = self.prices
            rates = [("divine", f"{p.ex_rate:.0f}", "exalt")]
            if p.chaos_rate:
                rates += [("chaos", fmt(p.ex_rate / p.chaos_rate), "exalt"), ("divine", fmt(p.chaos_rate), "chaos")]
        if rows:
            sizes = w.price_widths(rows, k)
        if rows and self.prices.ex_rate:
            im = w.rates_box(rates, max(sizes[1], round(190 * k)), k)
            x, first = text_right(rows) + 26 * k, min(r["y"] + r["h"] / 2 for r in rows) - 23 * k
            y = first - im.height - 5 * k
            if y < (game_rect() or (0, 0))[1] - VY + 2:      # no room above: next to the prices
                x, y = x + sizes[1] + 14 * k, first
            self._put(im, x, y, "rewards")
        for r in rows:
            bad = bad_runes(r)
            lx, ly = max(text_right(rows), r["x"] + r["w"] - 14 * k) + 26 * k, r["y"] + r["h"] / 2
            self._put(w.price_tag(r, sizes, k, bool(bad)), lx, ly - 23 * k, "rewards")
            end = lx + sizes[1]
            for found, mark, line, tint, ink, thin in (
                    (bad, ("skull", (255, 226, 214)), w.DANGER, (200, 30, 20), (255, 238, 228), (255, 190, 172)),
                    (good_runes(r), ("tick", w.GOOD), w.GOOD, (24, 130, 58), (232, 255, 236), (176, 236, 192))):
                if not found:
                    continue
                for _, bx, by, q in found:
                    self._put(w.ring(q + 10, q + 10, line, 3.4, round(8 * k)), bx - 5, by - 5, "rewards")
                names = list(dict.fromkeys(b[0] for b in found))
                parts = [mark]
                for i, n in enumerate(names):
                    parts.append(("text", n + ("," if i < len(names) - 1 and len(names) > 2 else ""), ink))
                    if len(names) < 3:
                        parts.append(("thin", RUNES[n][0], thin))
                end = self._label(end + 10 * k, ly, parts, "rewards", line, k, tint=tint, thick=2.2)
        self.visible = True
        if self.hide_job:
            self.root.after_cancel(self.hide_job)
            self.hide_job = None
        if not self.auto_shown:
            self.hide_job = self.root.after(HIDE_AFTER_SEC * 1000, self.hide)

    def _after_found(self, rows, log):
        best = [r for r in rows if r.get("best")]
        if best and self.prices.ex_rate:
            b = best[0]
            if SET["alert_div"] and b["ex"] / self.prices.ex_rate >= SET["alert_div"]:
                play_alarm()
        if log:
            # count it only when you actually click one of the rewards
            self.pending, self.logged = rows, False

    # called from the thread that watches the keys (left button released anywhere)
    def on_click(self):
        rows = self.pending
        if not rows or self.logged:
            return
        try:
            mx, my = cursor()
            if self.menu and self.menu.win and self.menu.contains(mx, my):
                return
            mx, my = mx - VX, my - VY
        except Exception:
            return
        right = text_right(rows)
        hmed = sorted(r["h"] for r in rows)[len(rows) // 2]
        if not (right - 32 * hmed <= mx <= right + 15):
            return
        for r in rows:
            if r["y"] - 0.9 * r["h"] <= my <= r["y"] + 1.9 * r["h"]:
                if r.get("ex") is not None:
                    self.history.add(r, self.prices.ex_rate)
                    self.q.put(("expo", None))
                self.logged = True
                return

    # called from hotkey thread
    def trigger(self):
        if self.visible:
            self.q.put(("hide", None))
            return
        threading.Thread(target=self._work, daemon=True).start()

    def trade(self):
        best = [r for r in self.last_rows if r.get("best")]
        if best:
            open_trade(best[0])
        else:
            self.q.put(("msg", "Najpierw otwórz okno z nagrodami"))

    def _work(self):
        try:
            self.prices.ensure_fresh()
            self.bars_at = []
            img, ox, oy, at = standing(*capture_primary())
            lines, rows = read_rewards(img, ox, oy, self.prices)
            if not rows:
                try:
                    img.save(os.path.join(HERE, "debug_ekran.png"))
                    with open(os.path.join(HERE, "debug_ocr.txt"), "w", encoding="utf-8") as f:
                        for t, *_ in lines:
                            f.write(t + "\n")
                except Exception:
                    pass
                self.q.put(("msg", "Nie znalazłem nagród - zapisałem debug_ocr.txt i debug_ekran.png w folderze programu"))
            else:
                self.q.put(("show", (rows, None)))
                self._after_found(rows, log=False)
                self._add_runes(img, ox, oy, lines, rows)
                self.bars_at = at                  # from now on watch() keeps the prices next to the window
        except Exception as e:
            self.q.put(("msg", f"Błąd: {e}"))

    def _add_runes(self, img, ox, oy, lines, rows):
        """Second step, after the prices are on screen: rune warnings and rewards missed at first."""
        runes = detect_runes(img, ox, oy, rows)
        new = reread_missing(img, ox, oy, lines, rows, runes, self.prices)
        if new:
            if self.pending is rows and not self.logged:
                self.pending = new
            was, now = (max((r["ex"] or 0 for r in x), default=0) for x in (rows, new))
            if now > was:                              # the reward missed at first is the best one
                limit = SET["alert_div"] * self.prices.ex_rate
                if SET["alert_div"] and was < limit <= now:
                    play_alarm()
        self.q.put(("runes", (rows, new or rows)))

    # automatic detection of the reward window (background thread)
    def _follow(self, img, ox, oy):
        """The reward window went somewhere else or grew: tell the prices to go with it."""
        if not self.bars_at:
            return
        k, now_at = img.height / 1252, bar_boxes(img)
        fit = bars_fit(self.bars_at, now_at, k)
        if not fit:
            return
        size, dx, dy = fit
        gone = max(max(abs(q[i] * size + d - q[i]) for i, d in ((2, dx), (1, dy), (3, dy))) for q in self.bars_at)
        if gone > 1.5 * k:
            self.bars_at = now_at
            self.q.put(("moved", (size, dx + ox * (1 - size), dy + oy * (1 - size))))

    def watch(self):
        shown_bars = 0
        last_fail = looked = 0.0
        there, turn = False, 0
        while True:
            time.sleep(CHECK_EVERY_SEC)
            try:
                if not SET["enabled"]:
                    if shown_bars:
                        shown_bars = 0
                        self.q.put(("hide", None))
                    continue
                if self.covered:
                    continue
                now = time.time()
                if now - looked > 2:                         # without the game there is nothing to look for
                    there, looked = game_rect() is not None, now
                if not there:
                    continue
                turn = (turn + 1) % 5                        # the rewards open on the left: a third of the screen
                share = LEFT if turn else 1.0                # is enough, and now and then the whole one
                img, ox, oy = capture_primary(share)
                bars = bar_rows(img, share)
                if share < 1 and not shown_bars and bars >= 6:
                    img, ox, oy = capture_primary()
                    bars = bar_rows(img)
                if shown_bars:
                    if bars < max(3, shown_bars * 0.5):      # window closed
                        shown_bars = 0
                        self.q.put(("hide", None))
                    else:
                        self._follow(img, ox, oy)
                    continue
                if self.visible:                             # prices from the key
                    self._follow(img, ox, oy)
                    continue
                if bars < 6 or time.time() - last_fail < 2.0:
                    continue
                self.prices.ensure_fresh()
                self.bars_at = []
                img, ox, oy, at = standing(img, ox, oy)
                lines, rows = read_rewards(img, ox, oy, self.prices)
                try:   # last OCR result, handy when something is not priced
                    with open(os.path.join(HERE, "ostatni_odczyt.txt"), "w", encoding="utf-8") as f:
                        f.write("\n".join(t for t, *_ in lines))
                except Exception:
                    pass
                if len(rows) >= 2:
                    shown_bars = bars
                    self.q.put(("autoshow", rows))
                    self._after_found(rows, log=True)
                    self._add_runes(img, ox, oy, lines, rows)
                    self.bars_at = at
                else:
                    last_fail = time.time()
            except Exception as e:
                print("Wykrywanie:", e)
                time.sleep(2)

    def run(self):
        if AUTO_DETECT:
            threading.Thread(target=self.watch, daemon=True).start()
        threading.Thread(target=self.watch_charms, daemon=True).start()
        threading.Thread(target=self.watch_stash, daemon=True).start()
        threading.Thread(target=self.watch_play, daemon=True).start()
        threading.Thread(target=self.watch_xp, daemon=True).start()
        threading.Thread(target=self.watch_temple, daemon=True).start()
        threading.Thread(target=self.watch_news, daemon=True).start()
        self.root.after(4000, self.after_update)
        self.root.mainloop()


# ---------- tray icon ----------
def start_tray(ov):
    try:
        import pystray
        from pystray import Menu, MenuItem as Item
    except Exception as e:
        print("Ikona w zasobniku niedostępna (brak pystray):", e)
        return

    img = wyglad.tray_icon()

    def toggle(key):
        def f(icon, item):
            SET.set(key, not SET[key])
            if key == "enabled" and not SET["enabled"]:
                ov.q.put(("hide", None))
            ov.q.put(("hud", None))
        return f

    def open_history(icon, item):
        if os.path.exists(HISTORY_FILE):
            os.startfile(HISTORY_FILE)
        else:
            ov.q.put(("msg", "Historia jest jeszcze pusta"))

    def quit_app(icon, item):
        ov.charms.save()
        ov.money.save()
        ov.xp.save()
        icon.stop()
        ov.q.put(("quit", None))

    menu = Menu(
        Item(lambda i: f"Ustawienia... ({key_name(key_of('settings'))})", lambda i, it: ov.q.put(("settings", time.time())), default=True),
        Item(lambda i: f"Runy do omijania... ({key_name(key_of('runes'))})", lambda i, it: ov.q.put(("runemenu", time.time()))),
        Item("Nakładka włączona", toggle("enabled"), checked=lambda i: SET["enabled"]),
        Menu.SEPARATOR,
        Item(lambda i: f"Przegląd sesji ({key_name(key_of('session'))})", lambda i, it: ov.q.put(("session", time.time()))),
        Item(lambda i: f"Ranking: top 5 nagród ({key_name(key_of('ranking'))})", lambda i, it: ov.q.put(("ranking", None))),
        Item(lambda i: f"Zarobek i licznik Expedition ({key_name(key_of('money'))})", lambda i, it: ov.q.put(("money", None))),
        Item(lambda i: f"Zarobek dzień po dniu ({key_name(key_of('days'))})", lambda i, it: ov.q.put(("days", None))),
        Item("Otwórz historię (Excel)", open_history),
        Item("Charmy: ile razy użyte", lambda i, it: ov.q.put(("charmstats", None))),
        Item("Charmy: wyzeruj licznik", lambda i, it: ov.charms.reset()),
        Item("Moja postać (pasek doświadczenia)", Menu(lambda: [
            Item(f"{n} ({ov.xp.chars[n]['lvl'] or '?'})", (lambda n: lambda i, it: (ov.xp.choose(n), ov.q.put(("xp", None))))(n),
                 checked=(lambda n: lambda i: ov.xp.me == n)(n), radio=True) for n in ov.xp.mine()[:8] if n in ov.xp.chars]
            or [Item("Włącz pasek i zagraj chwilę", None, enabled=False)]), visible=lambda i: SET["xp"]),
        Item("Reset licznika", Menu(
            Item("Wyzeruj zarobek", lambda i, it: (ov.money.reset(), ov.q.put(("hud", None)))),
            Item("Wyczyść zarobek z dni (zostanie kopia)", lambda i, it: ov.money.clear_days()),
            Item("Expedition: wyzeruj sesję", lambda i, it: (ov.history.reset_session(), ov.q.put(("hud", None)))),
            Item("Expedition: wyzeruj sesję i dzisiaj", lambda i, it: (ov.history.reset_today(), ov.q.put(("hud", None)))),
            Item("Expedition: wyczyść całą historię i ranking (zostanie kopia)",
                 lambda i, it: (ov.history.clear_all(), ov.q.put(("hud", None)))),
        )),
        Item(lambda i: f"Trade dla najlepszej nagrody ({key_name(key_of('trade'))})", lambda i, it: ov.trade()),
        Menu.SEPARATOR,
        Item(lambda i: ov.update_button()[0], lambda i, it: ov.update()),
        Item(f"Strona programu (masz {VERSION})", lambda i, it: webbrowser.open(PAGE)),
        Item("Zakończ", quit_app),
    )
    icon = pystray.Icon("poe2overlay", img, f"Herbaciana Przygoda {VERSION}", menu)
    ov.icon = icon
    threading.Thread(target=icon.run, daemon=True).start()
    return icon


def message_box(text):
    try:
        ctypes.windll.user32.MessageBoxW(None, text, "Herbaciana Przygoda", 0x40040)   # info, on top
    except Exception:
        print(text)


def already_running():
    """Without a window it is easy to start it twice; a named mutex lives as long as the program."""
    try:
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateMutexW.restype = ctypes.c_void_p
        k.CreateMutexW(None, False, "PoE2RuneshapeOverlay")
        return ctypes.get_last_error() == 183             # ERROR_ALREADY_EXISTS
    except Exception:
        return False


def remove_autostart():
    """Version 1.4 could start with Windows. That option is gone: clean up what it left behind."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run",
                            0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, "PoE2RuneshapeOverlay")      # its waiting process then ends by itself
    except Exception:
        pass                                                   # nothing to remove
    try:
        os.remove(os.path.join(HERE, "start_z_gra.py"))
    except OSError:
        pass


def be_gentle():
    """The game goes first: lower priority for us, and picture comparing on at most two cores."""
    try:
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.GetCurrentProcess.restype = ctypes.c_void_p
        k.SetPriorityClass(ctypes.c_void_p(k.GetCurrentProcess()), 0x4000)      # below normal
    except Exception:
        pass
    try:
        import cv2
        cv2.setNumThreads(2)
    except Exception:
        pass
    try:                                   # with this flag Windows hides the cursor for every picture: it blinks
        import mss.windows as m
        for part in (m, getattr(m, "gdi", None)):
            if hasattr(part, "CAPTUREBLT"):
                part.CAPTUREBLT = 0
    except Exception:
        pass


def main():
    be_gentle()
    remove_autostart()
    if already_running():
        if razem_z_gra.QUIET in sys.argv:
            return
        message_box("Program już działa. Szukaj ikony herbacianego ludka przy zegarku (może być pod strzałką ^).")
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    if SET["with_game"] or razem_z_gra.registered():       # moved folder, or settings that got lost
        razem_z_gra.turn(SET["with_game"])
    global VX, VY, VW, VH
    VX, VY, VW, VH = virtual_screen()
    prices = Prices()
    age = prices.load()
    ov = Overlay(prices, History())
    if age is None:
        ov.q.put(("msg", "Pobieram ceny z poe.ninja..."))
    prices.start_background()
    ov.actions = {"prices": ov.trigger, "trade": ov.trade,
                  "runes": lambda: ov.q.put(("runemenu", time.time())),
                  "settings": lambda: ov.q.put(("settings", time.time())),
                  "ranking": lambda: ov.q.put(("ranking", None)),
                  "money": lambda: ov.q.put(("money", None)),
                  "days": lambda: ov.q.put(("days", None)),
                  "session": lambda: ov.q.put(("session", time.time()))}
    ov.keys = listen_keys(ov.key_table(), ov.on_click)
    start_tray(ov)
    print(f"Gotowe. Ceny pokażą się same po otwarciu okna nagród ({key_name(key_of('prices'))} = ręcznie, "
          f"{key_name(key_of('trade'))} = trade). Ustawienia: ikona herbacianego ludka przy zegarku.")
    ov.run()
    os._exit(0)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        import traceback
        traceback.print_exc()
        message_box(f"Program się zatrzymał: {e}\n\nSzczegóły są w pliku program.log w folderze programu.")
        os._exit(1)
