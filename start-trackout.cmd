@echo off
setlocal
cd /d "%~dp0"

where python.exe >nul 2>&1
if errorlevel 1 goto try_launcher
python.exe -X utf8 start-trackout.py
if errorlevel 1 goto pause_on_error
exit /b 0

:try_launcher
where py.exe >nul 2>&1
if errorlevel 1 goto no_python
py.exe -3 -X utf8 start-trackout.py
if errorlevel 1 goto pause_on_error
exit /b 0

:no_python
echo Python 3.11 or newer is required. Install Python and add it to PATH.

:pause_on_error
pause
exit /b 1
