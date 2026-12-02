@echo off
cd /d "%~dp0.."
call .venv\Scripts\activate
pip install pyinstaller
pyinstaller --noconfirm --clean --windowed --name MotorLocal --paths src main.py
pause
