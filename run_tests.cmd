@echo off
setlocal
cd /d "%~dp0"
".venv\Scripts\python.exe" -B -X utf8 tools\run_tests.py
if errorlevel 1 pause
