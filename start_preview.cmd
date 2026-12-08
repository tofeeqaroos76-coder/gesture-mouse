@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" goto missing
".venv\Scripts\python.exe" -B -X utf8 app.py --learned-contact --natural-move --thumb-scroll --double-preview --reliable-clicks --full-gestures --v-zoom %*
if errorlevel 1 pause
exit /b
:missing
echo Run install.cmd first.
pause
exit /b 1
