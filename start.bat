@echo off
cd /d "%~dp0"
where python >nul 2>nul || (echo Python fehlt: https://www.python.org/downloads/ installieren, Haken bei "Add python.exe to PATH" setzen. & pause & exit /b)
if not exist .env (
  copy .env.example .env >nul
  echo Trage jetzt deinen Bot-Token hinter DISCORD_TOKEN= ein, speichern, Notepad schliessen.
  notepad .env
)
if not exist .venv python -m venv .venv
call .venv\Scripts\activate.bat
pip install -q -r requirements.txt
echo Bot startet... Fenster offen lassen. Beenden mit Strg+C.
python -m bot.main
pause
