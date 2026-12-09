@echo off
setlocal
cd /d "%~dp0"
set "BASE_J03C=%LOCALAPPDATA%\OUATT_LIBRAIRIE_J03C\data\ouatt_j03c.db"
set "DEST_J03C=%USERPROFILE%\Documents\OUATT_J03C_SAUVEGARDES_TEST"
echo.
echo === SAUVEGARDE TEST J03-C ===
echo Source : %BASE_J03C%
echo Destination : %DEST_J03C%
echo AVERTISSEMENT : choisir un support externe pour une vraie politique de sauvegarde.
where py >nul 2>nul
if %ERRORLEVEL% EQU 0 (
  py -3 ops\backup_cli.py backup --db "%BASE_J03C%" --directory "%DEST_J03C%"
) else (
  python ops\backup_cli.py backup --db "%BASE_J03C%" --directory "%DEST_J03C%"
)
echo Sauvegarder precieusement le fichier .db et le fichier .manifest.json.
pause
