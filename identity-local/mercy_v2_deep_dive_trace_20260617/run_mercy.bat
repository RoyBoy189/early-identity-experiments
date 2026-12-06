@echo off
cd /d "%~dp0"
python mercy_chat_gui.py
if errorlevel 1 pause
