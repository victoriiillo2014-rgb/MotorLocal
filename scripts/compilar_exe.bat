@echo off
cd /d "%~dp0.."
call .venv\Scripts\activate
pip install -e .
pip install pyinstaller
pyinstaller --noconfirm --clean --windowed --name MotorLocal --icon=src\motorlocal\assets\motorlocal.ico --paths src --collect-all numpy --add-data "src\motorlocal\assets;motorlocal\assets" --add-data "src\motorlocal\modules\pelo\catalogs;motorlocal\modules\pelo\catalogs" main.py
pause
