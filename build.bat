@echo off
REM Builds StellaSoraModManager.exe (put icon.ico next to this file to use a custom icon)
cd /d "%~dp0"
pip install -r requirements.txt pyinstaller || goto :err

set "ICON_ARGS="
if exist icon.ico set "ICON_ARGS=--icon icon.ico --add-data icon.ico;."

pyinstaller --noconfirm --clean --noconsole --onefile --name StellaSoraModManager %ICON_ARGS% ^
  --collect-all customtkinter --hidden-import pystray._win32 --hidden-import win32com.client main.py || goto :err

echo.
echo Done: dist\StellaSoraModManager.exe
pause
exit /b 0
:err
echo Build failed.
pause
exit /b 1
