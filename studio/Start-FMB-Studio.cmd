@echo off
cd /d "%~dp0"
where py >nul 2>nul
if %ERRORLEVEL% EQU 0 (
  py -3 studio.py
  if errorlevel 1 pause
  exit /b
)
where python >nul 2>nul
if %ERRORLEVEL% EQU 0 (
  python studio.py
  if errorlevel 1 pause
  exit /b
)
echo Python 3.10 or newer for Windows is required.
echo Download from https://www.python.org/downloads/windows/
pause
