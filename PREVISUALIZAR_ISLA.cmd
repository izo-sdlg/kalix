@echo off
setlocal
cd /d "%~dp0"
start "" "%~dp0venv\Scripts\pythonw.exe" "%~dp0disenos\isla\isla.py"
