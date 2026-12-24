@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "VPY=.venv\Scripts\python.exe"
set "CHECK=import sys; sys.exit(0 if sys.version_info[:2]==(3,12) else 1)"

if not exist "%VPY%" goto create
"%VPY%" -c "%CHECK%" >nul 2>nul
if not errorlevel 1 goto install
echo Srodowisko jest z innej wersji Pythona, tworze je od nowa...
rmdir /s /q ".venv"

:create
echo Pierwsze uruchomienie: szukam Pythona 3.12...
py -3.12 -c "%CHECK%" >nul 2>nul
if not errorlevel 1 (
  py -3.12 -m venv .venv
  goto created
)
set "PY="
if exist "%LocalAppData%\Programs\Python\Python312\python.exe" set "PY=%LocalAppData%\Programs\Python\Python312\python.exe"
if not defined PY if exist "%ProgramFiles%\Python312\python.exe" set "PY=%ProgramFiles%\Python312\python.exe"
if not defined PY set "PY=python"
"%PY%" -c "%CHECK%" >nul 2>nul
if errorlevel 1 goto nopython
"%PY%" -m venv .venv

:created
if not exist "%VPY%" goto novenv
"%VPY%" -m pip install --upgrade pip

:install
set "LIBS=import numpy, PIL, cv2, mss, keyboard, pystray, winsdk"
"%VPY%" -c "%LIBS%" >nul 2>nul
if not errorlevel 1 goto run
echo Instaluje biblioteki, chwile to potrwa...
"%VPY%" -m pip install -q -r requirements.txt
"%VPY%" -c "%LIBS%"
if errorlevel 1 goto nolibs

:run
echo Uruchamiam. To okno zaraz zniknie, a program bedzie przy zegarku (ikona herbacianego ludka).
rem Jesli program juz dziala, zamknij go, zeby ruszyla nowa wersja (tylko ten program, nic innego).
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'pythonw.exe' -and $_.CommandLine -like '*herbaciana_przygoda.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }" >nul 2>nul
timeout /t 1 >nul
start "" ".venv\Scripts\pythonw.exe" herbaciana_przygoda.py
timeout /t 3 >nul
exit /b 0

:nolibs
echo.
echo Brakuje bibliotek (blad powyzej). Sprawdz internet i sprobuj ponownie albo zrob zrzut tego okna.
pause
exit /b 1

:nopython
echo.
echo Nie znalazlem Pythona 3.12. Zainstaluj 3.12.10 z python.org (Windows installer 64-bit).
echo Inne wersje moga zostac na komputerze, nie trzeba ich usuwac.
pause
exit /b 1

:novenv
echo Nie udalo sie utworzyc srodowiska .venv. Zrob zrzut tego okna.
pause
exit /b 1
