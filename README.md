# Herbaciana Przygoda

Nakładka na Path of Exile 2 (Windows). Pokazuje ceny z poe.ninja prosto na ekranie gry.

**Strona programu: https://arturdyb-herbata.github.io/Herbaciana-Przygoda/**

## [⬇ Pobierz najnowszą wersję](https://github.com/arturdyb-herbata/Herbaciana-Przygoda/releases/latest/download/Herbaciana-Przygoda.zip)

Ten link zawsze prowadzi do najnowszej wersji. Lista zmian jest w [Releases](https://github.com/arturdyb-herbata/Herbaciana-Przygoda/releases).

## Co robi

- **Ceny nagród** w oknach Runeshape Combinations, z zaznaczoną najlepszą
- **Ceny w skrzyni**: wartość każdego stosu i suma zakładki (zakładki specjalne)
- **Runy do omijania**: wybierasz, przed którymi ma ostrzegać
- **Temple of Atziri**: podpowiada, gdzie położyć karty, żeby dojść do Architekta, klucza i Atziri
- **Licznik charmów**, licznik sesji i historia
- **Alarm dźwiękowy** przy drogiej nagrodzie

Program tylko czyta obraz z ekranu i wyświetla informacje. Nie wysyła do gry żadnych klawiszy ani kliknięć.

## Instalacja

1. Zainstaluj [Pythona 3.12.10](https://www.python.org/downloads/release/python-31210/) (Windows installer 64-bit). Musi być 3.12, inne wersje mogą zostać.
2. Pobierz ZIP z linku wyżej i rozpakuj do dowolnego folderu.
3. Kliknij dwa razy `start.bat`. Za pierwszym razem pobierze biblioteki, więc chwilę to potrwa.
4. W grze ustaw tryb **Windowed Fullscreen**.

Program działa w tle, jego ikona jest przy zegarku Windows. Tam są ustawienia i „Zakończ".

Zamiast ZIP-a możesz pobrać całe repozytorium, jest w nim kompletny program:

```
git clone https://github.com/arturdyb-herbata/Herbaciana-Przygoda.git
```

## Aktualizacja

1. Wyłącz program (ikona przy zegarku → „Zakończ").
2. Pobierz nowy ZIP i wypakuj go do tego samego folderu, zgadzając się na podmianę plików.
3. Uruchom `start.bat`. Ustawienia i historia zostają.

Jeśli masz repozytorium z gita, wystarczy `git pull` i ponowne uruchomienie `start.bat`.

## Klawisze

| Klawisz | Działanie |
|---|---|
| F7 | pokaż lub ukryj ceny ręcznie |
| Ctrl+F7 | otwórz trade dla najlepszej nagrody |
| Shift+F7 | wybór run do omijania |
| Alt+F7 | ranking 5 najlepszych nagród |

Pełny opis i pomoc przy problemach: [INSTRUKCJA.txt](INSTRUKCJA.txt)

## Pliki

| Plik | Co w nim jest |
|---|---|
| `herbaciana_przygoda.py` | start, ceny, okno nagród, nakładka, menu |
| `skrzynia.py` | rozpoznawanie skrzyni |
| `swiatynia.py` | Temple: odczyt planszy, zasady, planowanie |
| `wyglad.py`, `grafika/` | cały wygląd nakładki |

---

Projekt fanowski, niezwiązany z Grinding Gear Games. Ceny pochodzą z [poe.ninja](https://poe.ninja).
