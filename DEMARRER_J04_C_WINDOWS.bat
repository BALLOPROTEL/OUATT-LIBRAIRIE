@echo off
setlocal
cd /d "%~dp0"
set "OUATT_J04_DATA_DIR=%LOCALAPPDATA%\OUATT_LIBRAIRIE_J04C\data"
echo === LIBRAIRIE DU BORD CHEZ OUATT - J04-C DEMONSTRATION ===
echo Nouvelle base separee J04-C. Les bases J03 ne sont pas modifiees.
echo Donnees fictives uniquement. http://127.0.0.1:8765
where py >nul 2>nul
if %ERRORLEVEL% EQU 0 (
  py -3 src\poc_server.py --port 8765
) else (
  python src\poc_server.py --port 8765
)
set "RC=%ERRORLEVEL%"
pause
exit /b %RC%
