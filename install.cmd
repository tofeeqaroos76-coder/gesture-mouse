@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" py -3.13 -m venv .venv
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -B tools\download_landmarker.py
if errorlevel 1 goto failed
echo Installation complete. Start with start_preview.cmd.
exit /b 0
:failed
echo Installation failed. See the error above. Python 3.13 x64 is required.
pause
exit /b 1
