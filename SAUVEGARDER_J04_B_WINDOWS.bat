@echo off
setlocal
cd /d "%~dp0"
set "BASE_J04B=%LOCALAPPDATA%\OUATT_LIBRAIRIE_J04B\data\ouatt_j04b.db"
set "DEST_J04B=%USERPROFILE%\Documents\OUATT_J04B_SAUVEGARDES_TEST"
echo Sauvegarde fictive J04-B, jamais une sauvegarde de production.
where py >nul 2>nul
if %ERRORLEVEL% EQU 0 (
  py -3 ops\backup_cli.py backup --db "%BASE_J04B%" --directory "%DEST_J04B%"
) else (
  python ops\backup_cli.py backup --db "%BASE_J04B%" --directory "%DEST_J04B%"
)
set "RC=%ERRORLEVEL%"
pause
exit /b %RC%
