@echo off
setlocal
cd /d "%~dp0"
set "BASE_J04C=%LOCALAPPDATA%\OUATT_LIBRAIRIE_J04C\data\ouatt_j04c.db"
set "DEST_J04C=%USERPROFILE%\Documents\OUATT_J04C_SAUVEGARDES_TEST"
echo Sauvegarde fictive J04-C, jamais une sauvegarde de production.
where py >nul 2>nul
if %ERRORLEVEL% EQU 0 (
  py -3 ops\backup_cli.py backup --db "%BASE_J04C%" --directory "%DEST_J04C%"
) else (
  python ops\backup_cli.py backup --db "%BASE_J04C%" --directory "%DEST_J04C%"
)
set "RC=%ERRORLEVEL%"
pause
exit /b %RC%
