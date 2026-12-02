@echo off
cd /d "%~dp0.."
py -3.12 -m venv .venv
call .venv\Scripts\activate
python -m pip install --upgrade pip
pip install -e .[dev]
pause
