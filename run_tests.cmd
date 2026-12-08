@echo off
setlocal
cd /d "%~dp0"
".venv\Scripts\python.exe" -B -X utf8 -m unittest discover -v
if errorlevel 1 pause
