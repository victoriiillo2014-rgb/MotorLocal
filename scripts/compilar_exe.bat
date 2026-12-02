@echo off
cd /d "%~dp0.."
call .venv\Scripts\activate
pip install pyinstaller
pyinstaller --noconfirm --clean --windowed --name MotorLocal --icon=src\motorlocal\assets\motorlocal.ico --paths src --add-data "src\motorlocal\assets;motorlocal\assets" main.py
pause
