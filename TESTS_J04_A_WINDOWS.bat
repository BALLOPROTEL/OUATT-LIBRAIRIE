@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if %ERRORLEVEL% EQU 0 (
  py -3 -m unittest discover -s tests -p "test_*.py" -v
) else (
  python -m unittest discover -s tests -p "test_*.py" -v
)
set "RC=%ERRORLEVEL%"
pause
exit /b %RC%
