@echo off
setlocal
cd /d "%~dp0"
set "OUATT_J03_DATA_DIR=%LOCALAPPDATA%\OUATT_LIBRAIRIE_J03C\data"
echo.
echo === LIBRAIRIE DU BORD CHEZ OUATT - J03-C DEMONSTRATION ===
echo Donnees FICTIVES uniquement, pas de production.
echo J03-B et J03-A ne sont pas modifies ; nouvelle base J03-C.
echo Serveur local: http://127.0.0.1:8765
where py >nul 2>nul
if %ERRORLEVEL% EQU 0 (
  py -3 src\poc_server.py --port 8765
) else (
  where python >nul 2>nul
  if %ERRORLEVEL% EQU 0 (
    python src\poc_server.py --port 8765
  ) else (
    echo Python non trouve. Installer Python 3.11+.
  )
)
echo Fin du serveur.
pause
