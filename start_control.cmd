@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" goto missing
echo REAL MOUSE: automatically enabled two seconds after camera readiness.
".venv\Scripts\python.exe" -B -X utf8 app.py --learned-contact --natural-move --thumb-scroll --double-preview --reliable-clicks --full-gestures --v-zoom --real-mouse --auto-enable %*
if errorlevel 1 pause
exit /b
:missing
echo Run install.cmd first.
pause
exit /b 1
