"""Aktualizacja jednym kliknięciem: pobiera paczkę z wydania na GitHubie, sprawdza ją i podmienia pliki programu.

Dzieje się to tylko po kliknięciu "Aktualizuj". Dwa etapy:
1. prepare(): w działającym programie. Pobiera ZIP, porównuje sumę SHA-256 z tą, którą podaje GitHub, sprawdza listę
   plików i rozpakowuje do folderu tymczasowego. Gdy coś się nie zgadza, nic nie zostaje zmienione.
2. main(): osobny proces. Czeka, aż program się zamknie, odkłada stare pliki, wstawia nowe i uruchamia program.
   Gdy nowa wersja od razu pada, wracają stare pliki.
Ustawień, zarobku, historii i zapisów świątyń nie rusza.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = "https://github.com/arturdyb-herbata/Herbaciana-Przygoda/releases/download/"
ASSET = "Herbaciana-Przygoda.zip"
MAIN = "herbaciana_przygoda.py"
NEW, OLD, RESULT = "aktualizacja_nowa", "aktualizacja_kopia", "aktualizacja_wynik.json"
BIGGEST = 40_000_000                       # bytes, of the archive and of what is inside
ALLOWED = re.compile(r"[\w.\- ]+\.(?:py|bat|txt|wav)|grafika/(?:[\w\-]+/)*[\w.\- ]+\.(?:png|ttf|txt|webp|jpg)")
OWN = {"alarm.wav", "swieta.wav"}          # you may put your own sound there or remove it: never replaced nor brought back
DATA = re.compile(r"program\.log|diagnostyka\.txt|ostatni_odczyt\.txt|wylaczenie\.txt|wylacz_komputer\.bat|debug_.*", re.I)
STAY = 12                                  # seconds the new version has to live to be taken for a good one


class Problem(Exception):
    """Something the user should read; nothing was changed."""


def version_in(folder):
    with open(os.path.join(folder, MAIN), encoding="utf-8") as f:
        m = re.search(r'^VERSION = "([\d.]+)"', f.read(), re.M)
    return m and m[1]


# ---------- 1. download and check ----------
def asset(release):
    """(address, size, sha256) of the package in this release."""
    tag = release.get("tag_name") or ""
    for a in release.get("assets") or []:
        if a.get("name") == ASSET:
            url, digest = a.get("browser_download_url") or "", a.get("digest") or ""
            if url != f"{REPO}{tag}/{ASSET}":
                raise Problem("Paczka jest pod innym adresem niż zwykle.")
            if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
                raise Problem("GitHub nie podał sumy kontrolnej paczki.")
            return url, int(a.get("size") or 0), digest[7:]
    raise Problem("W tym wydaniu nie ma jeszcze paczki. Spróbuj za chwilę.")


def download(url, size, digest, path, headers, progress=None, opener=urllib.request.urlopen):
    if not 0 < size <= BIGGEST:
        raise Problem("Paczka ma dziwny rozmiar.")
    got, h, last = 0, hashlib.sha256(), -1
    try:
        with opener(urllib.request.Request(url, headers=headers), timeout=20) as r, open(path, "wb") as f:
            while chunk := r.read(65536):
                got += len(chunk)
                if got > size:
                    break
                h.update(chunk)
                f.write(chunk)
                part = got * 100 // size
                if progress and part // 20 != last:
                    last = part // 20
                    progress(part)
    except OSError as e:                   # also URLError and a broken connection
        raise Problem("Nie udało się pobrać paczki. Sprawdź internet.") from e
    if got != size or h.hexdigest() != digest:
        raise Problem("Paczka doszła uszkodzona.")


def unpack(path, folder, tag):
    """Only files of the program, only inside the folder, all of them readable by Python."""
    try:
        with zipfile.ZipFile(path) as z:
            files = [i for i in z.infolist() if not i.is_dir()]
            for i in files:
                if not ALLOWED.fullmatch(i.filename) or ".." in i.filename or DATA.fullmatch(i.filename):
                    raise Problem(f"W paczce jest obcy plik: {i.filename[:60]}")
            if sum(i.file_size for i in files) > BIGGEST or z.testzip():
                raise Problem("Paczka jest uszkodzona.")
            for i in files:
                to = os.path.join(folder, *i.filename.split("/"))
                os.makedirs(os.path.dirname(to), exist_ok=True)
                with z.open(i) as a, open(to, "wb") as b:
                    shutil.copyfileobj(a, b)
    except zipfile.BadZipFile as e:
        raise Problem("Paczka jest uszkodzona.") from e
    names = [i.filename for i in files]
    if MAIN not in names or "start.bat" not in names or version_in(folder) != tag:
        raise Problem("Paczka nie zgadza się z numerem wersji.")
    for n in names:
        if n.endswith(".py"):
            with open(os.path.join(folder, n), encoding="utf-8") as f:
                try:
                    compile(f.read(), n, "exec")
                except SyntaxError as e:
                    raise Problem("Nowa wersja ma błąd w pliku programu.") from e
    return names


def prepare(release, headers, progress=None, here=HERE, opener=urllib.request.urlopen):
    """Everything up to the replacement. Returns the version; the files wait in the folder NEW."""
    folder = os.path.join(here, NEW)
    pack = os.path.join(here, NEW + ".zip")
    try:
        shutil.rmtree(folder, ignore_errors=True)
        os.makedirs(folder)
        tag = (release.get("tag_name") or "").lstrip("v")
        download(*asset(release), pack, headers, progress, opener)
        unpack(pack, folder, tag)
        return tag
    except OSError as e:
        shutil.rmtree(folder, ignore_errors=True)
        raise Problem("Nie mogę zapisać plików w folderze programu.") from e
    except Problem:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    finally:
        try:
            os.remove(pack)
        except OSError:
            pass


def launch(here=HERE):
    """Starts the second stage as a separate process. The program should close itself right after that."""
    subprocess.Popen([python(here), os.path.join(here, "aktualizacja.py"), str(os.getpid())], cwd=here, close_fds=True)


# ---------- 2. replace and start ----------
def python(here, window=False):
    name = "python.exe" if window else "pythonw.exe"
    p = os.path.join(here, ".venv", "Scripts", name)
    return p if os.path.exists(p) else sys.executable


def swap(here):
    """Puts the new files in place. Returns what is needed to go back: (files replaced, files that were not there)."""
    new, old = os.path.join(here, NEW), os.path.join(here, OLD)
    shutil.rmtree(old, ignore_errors=True)
    os.makedirs(old)
    names = [os.path.relpath(os.path.join(d, f), new) for d, _, fs in os.walk(new) for f in fs]
    names = [n for n in names if n not in OWN]
    there = [n for n in names if os.path.exists(os.path.join(here, n))]
    for n in there:                        # the whole copy first, only then the first change
        os.makedirs(os.path.dirname(os.path.join(old, n)), exist_ok=True)
        shutil.copy2(os.path.join(here, n), os.path.join(old, n))
    added = [n for n in names if n not in there]
    try:
        for n in names:
            put(os.path.join(new, n), os.path.join(here, n))
    except OSError:
        back(here, there, added)
        raise
    return there, added


def put(a, b):
    """Copied next to the place and swapped in, so there is never half a file. An antivirus may hold it for a moment."""
    os.makedirs(os.path.dirname(b), exist_ok=True)
    for i in range(10):
        try:
            shutil.copyfile(a, b + ".tmp")
            os.replace(b + ".tmp", b)
            return
        except OSError:
            if i == 9:
                raise
            time.sleep(.3)


def back(here, there, added):
    for n in there:
        put(os.path.join(here, OLD, n), os.path.join(here, n))
    for n in added:
        try:
            os.remove(os.path.join(here, n))
        except OSError:
            pass


def gone(pid, seconds=25):
    """Waits until the old program ends; one that does not want to is closed."""
    if os.name != "nt":
        for _ in range(int(seconds * 10)):
            try:
                os.kill(pid, 0)
            except OSError:
                return
            time.sleep(.1)
        return
    import ctypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = ctypes.c_void_p
    h = k.OpenProcess(0x100001, False, pid)                   # SYNCHRONIZE | TERMINATE
    if h:
        if k.WaitForSingleObject(ctypes.c_void_p(h), int(seconds * 1000)):
            k.TerminateProcess(ctypes.c_void_p(h), 0)
            k.WaitForSingleObject(ctypes.c_void_p(h), 5000)
        k.CloseHandle(ctypes.c_void_p(h))


def libraries(here):
    """New version, new libraries? Only when the list has changed."""
    a, b = (os.path.join(here, d, "requirements.txt") for d in ("", OLD))
    if os.path.exists(a) and os.path.exists(b) and open(a, "rb").read() == open(b, "rb").read():
        return True
    return not subprocess.run([python(here, True), "-m", "pip", "install", "-q", "-r", a], cwd=here,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).returncode


def start(here):
    return subprocess.Popen([python(here), MAIN], cwd=here, close_fds=True)


def stays(p, seconds=STAY):
    """Does the program just started keep running?"""
    end = time.time() + seconds
    while time.time() < end:
        if p.poll() is not None:
            return p.returncode == 0       # closed by the user in the meantime is fine, a crash is not
        time.sleep(.2)
    return True


def tell(here, **what):
    with open(os.path.join(here, RESULT), "w", encoding="utf-8") as f:
        json.dump(what, f)


def result(here=HERE):
    """What the last update has to say; read once by the program that starts after it."""
    path = os.path.join(here, RESULT)
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        os.remove(path)
        return d
    except (OSError, ValueError):
        return None


def main(pid, here=HERE):
    gone(pid)
    before, after = version_in(here), version_in(os.path.join(here, NEW))
    try:
        there, added = swap(here)
    except OSError as e:
        tell(here, ok=False, version=after, why=f"nie mogłem podmienić plików ({type(e).__name__})")
        start(here)
        return False
    ok = False
    try:
        if libraries(here):
            tell(here, ok=True, version=after)
            ok = stays(start(here))
    except OSError:
        pass
    if not ok:
        back(here, there, added)
        tell(here, ok=False, version=after, why=f"nowa wersja nie ruszyła, wróciła {before}")
        start(here)
    shutil.rmtree(os.path.join(here, NEW), ignore_errors=True)
    return ok


if __name__ == "__main__":
    try:
        sys.exit(0 if main(int(sys.argv[1])) else 1)
    except Exception as e:                 # without a window nobody would see it
        with open(os.path.join(HERE, "aktualizacja_blad.txt"), "w", encoding="utf-8") as f:
            f.write(repr(e) + "\n")
        raise
