@echo off
title YT Saver
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo.
  echo   YT Saver is not installed yet - run install.bat first.
  echo   YT Saver dar neidiegtas - pirmiausia paleiskite install.bat.
  echo.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" updater.py
".venv\Scripts\python.exe" app.py
