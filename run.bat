@echo off
cd /d "%~dp0"
python cleaner.py
if errorlevel 1 pause
