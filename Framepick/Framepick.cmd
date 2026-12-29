@echo off
cd /d "%~dp0"
wsl.exe -d Ubuntu -- bash run.sh
if errorlevel 1 pause
