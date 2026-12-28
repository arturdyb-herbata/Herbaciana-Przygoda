"""Starts Herbaciana Przygoda together with Path of Exile 2 (option "Razem z grą", off by default).

When the option is on, Windows runs this small file at log-in. It only looks every few seconds whether the window
of the game exists, and then starts the program once. The program closes itself after the game. It does not touch
the game, does not use the internet and ends by itself when the option is switched off or the folder is gone.
"""
import ctypes
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
MAIN = "herbaciana_przygoda.py"
KEY, NAME = r"Software\Microsoft\Windows\CurrentVersion\Run", "HerbacianaPrzygoda"
PROGRAM, WATCH = "PoE2RuneshapeOverlay", "HerbacianaPrzygodaRazemZGra"      # names of the mutexes
QUIET = "--z-gra"                          # started by us: do not complain when the program already runs
EVERY = 3                                  # seconds between two looks
GONE = 12                                  # the game is closed when its window is away that long...
LEAVE = 20                                 # ...and then the program closes. Must be longer than GONE + EVERY
PENDING = 10                               # so long after the start of the game we wait for an old copy to end


def pythonw():
    p = os.path.join(HERE, ".venv", "Scripts", "pythonw.exe")
    return p if os.path.exists(p) else sys.executable


def command():
    return f'"{pythonw()}" "{os.path.join(HERE, "razem_z_gra.py")}"'


# ---------- Windows ----------
def game_on():
    """Does the window of PoE 2 exist? Also minimised or not answering; PoE 1 has the same class, so the title too."""
    try:
        u = ctypes.windll.user32
        u.FindWindowExW.restype = ctypes.c_void_p
        u.FindWindowExW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p]
        u.GetWindowTextW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
        h = None
        for _ in range(20):
            h = u.FindWindowExW(None, h, "POEWindowClass", None)
            if not h:
                return False
            t = ctypes.create_unicode_buffer(64)
            u.GetWindowTextW(h, t, 64)
            if t.value.strip().startswith("Path of Exile 2"):
                return True
    except Exception:
        pass
    return False


def running(name):
    """Is the program with this mutex alive?"""
    try:
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.OpenMutexW.restype = ctypes.c_void_p
        h = k.OpenMutexW(0x100000, False, name)                # SYNCHRONIZE
        if h:
            k.CloseHandle(ctypes.c_void_p(h))
            return True
        return ctypes.get_last_error() == 5                    # it runs as administrator
    except Exception:
        return False


def registered():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as k:
            return winreg.QueryValueEx(k, NAME)[0]
    except OSError:
        return ""


def ours(value):
    return os.path.join(HERE, "razem_z_gra.py").lower() in value.lower()


# ---------- switch ----------
def turn(on):
    """Adds or removes the entry of this folder. False when Windows refused."""
    try:
        import winreg
        if on:
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_SET_VALUE) as k:
                winreg.SetValueEx(k, NAME, 0, winreg.REG_SZ, command())
            subprocess.Popen([pythonw(), os.path.join(HERE, "razem_z_gra.py")], cwd=HERE, close_fds=True)
        elif ours(registered()):                               # a copy in another folder keeps its own
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_SET_VALUE) as k:
                winreg.DeleteValue(k, NAME)
        return True
    except (OSError, ImportError) as e:
        print("Razem z grą:", repr(e))
        return False


# ---------- decisions ----------
class Starter:
    """When to start the program: once for every start of the game, so one closed by hand stays closed."""
    def __init__(self):
        self.on, self.last, self.until = False, None, 0

    def step(self, game, program, now):
        if game:
            if not self.on:
                self.on, self.until = True, now + PENDING
            self.last = now
        elif self.on and now - self.last >= GONE:
            self.on = False
        if game and now <= self.until and not program:
            self.until = 0
            return True
        return False


class Leaver:
    """When the program should close: only if the game was on before, and never in the middle of something."""
    def __init__(self):
        self.seen, self.gone = False, None

    def step(self, game, busy, now):
        if game:
            self.seen, self.gone = True, None
        elif busy or not self.seen:
            self.gone = None
        elif self.gone is None:
            self.gone = now
        return self.gone is not None and now - self.gone >= LEAVE


def only_one():
    """One watcher is enough. The previous one may just be ending, so a few tries."""
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateMutexW.restype = ctypes.c_void_p
    for _ in range(4):
        h = k.CreateMutexW(None, False, WATCH)
        if ctypes.get_last_error() != 183:                     # ERROR_ALREADY_EXISTS
            return True
        if h:
            k.CloseHandle(ctypes.c_void_p(h))
        time.sleep(EVERY / 2)
    return False


def main():
    if not only_one():
        return
    s = Starter()
    while ours(registered()) and os.path.exists(os.path.join(HERE, MAIN)):
        if s.step(game_on(), running(PROGRAM), time.monotonic()):
            subprocess.Popen([pythonw(), MAIN, QUIET], cwd=HERE, close_fds=True)
        time.sleep(EVERY)


if __name__ == "__main__":
    main()
