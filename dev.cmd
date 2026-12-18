@echo off
rem Starts the server, sk8bot and the app for testing on a phone. See scripts\dev.py.
cd /d "%~dp0backend"
if not exist .venv\Scripts\python.exe uv venv --python 3.11
.venv\Scripts\python.exe "%~dp0scripts\dev.py" %*
if errorlevel 1 pause
