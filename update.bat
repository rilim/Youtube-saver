@echo off
title YT Saver - update
cd /d "%~dp0"
".venv\Scripts\python.exe" updater.py --force
echo.
pause
