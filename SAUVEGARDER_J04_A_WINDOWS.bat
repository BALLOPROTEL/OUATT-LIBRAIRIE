@echo off
setlocal
cd /d "%~dp0"
set "BASE_J04A=%LOCALAPPDATA%\OUATT_LIBRAIRIE_J04A\data\ouatt_j04a.db"
set "DEST_J04A=%USERPROFILE%\Documents\OUATT_J04A_SAUVEGARDES_TEST"
echo Sauvegarde fictive J04-A, jamais une sauvegarde de production.
where py >nul 2>nul
if %ERRORLEVEL% EQU 0 (
  py -3 ops\backup_cli.py backup --db "%BASE_J04A%" --directory "%DEST_J04A%"
) else (
  python ops\backup_cli.py backup --db "%BASE_J04A%" --directory "%DEST_J04A%"
)
set "RC=%ERRORLEVEL%"
pause
exit /b %RC%
