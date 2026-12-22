@echo off
setlocal
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"
if exist ".venv\fertig.txt" goto render

echo Erste Einrichtung, einmalig einige Minuten ...
py -3.13 --version >nul 2>&1
if errorlevel 1 (
  echo Python 3.13 fehlt und wird jetzt installiert.
  winget install -e --id Python.Python.3.13 --accept-source-agreements --accept-package-agreements
  echo.
  echo Bitte dieses Fenster schliessen und RENDERN.bat noch einmal starten.
  pause
  exit /b
)
py -3.13 -m venv .venv
if errorlevel 1 goto fehler
"%PY%" -m pip install --upgrade pip
"%PY%" -m pip install bpy==5.3.1 imageio-ffmpeg
if errorlevel 1 goto fehler
echo ok> ".venv\fertig.txt"

:render
if not exist fertig mkdir fertig
if "%~1"=="" goto alle
"%PY%" -W ignore baukasten.py "%~1" --gpu --res 100 --samples 48 --out "fertig\%~n1.mp4"
if errorlevel 1 goto fehler
goto ende

:alle
for %%f in (..\folgen\*.json) do (
  if exist "fertig\%%~nf.mp4" (
    echo Folge %%~nf ist schon fertig, wird uebersprungen.
  ) else (
    echo.
    echo === Folge %%~nf ===
    "%PY%" -W ignore baukasten.py "%%f" --gpu --res 100 --samples 48 --out "..\clips\%%~nf"
    if errorlevel 1 goto fehler
    "%PY%" ..\render.py "%%f" --clips "..\clips\%%~nf" --out fertig
    if errorlevel 1 goto fehler
  )
)
for %%f in (szenen\*.json) do (
  if exist "fertig\%%~nf.mp4" (
    echo %%~nf ist schon fertig, wird uebersprungen.
  ) else (
    echo.
    echo === %%~nf ===
    "%PY%" -W ignore baukasten.py "%%f" --gpu --res 100 --samples 48 --out "fertig\%%~nf.mp4"
    if errorlevel 1 goto fehler
  )
)

:ende
echo.
echo Fertig. Die Videos liegen im Ordner "fertig".
explorer fertig
pause
exit /b

:fehler
echo.
echo Es gab einen Fehler. Bitte den Text oben kopieren und an Claude schicken.
pause
exit /b 1
