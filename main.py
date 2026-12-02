name: MotorLocal - Compilar Windows (privado)

on:
  workflow_dispatch:
  push:
    branches:
      - main

permissions:
  contents: read

jobs:
  build:
    runs-on: windows-latest

    steps:
      - name: Descargar código
        uses: actions/checkout@v4

      - name: Preparar Python
        uses: actions/setup-python@v5
        with:
          python-version: "3.12"
          cache: "pip"

      - name: Instalar dependencias
        run: |
          python -m pip install --upgrade pip
          pip install -r requirements.txt
          pip install pyinstaller

      - name: Ejecutar pruebas
        run: python -m pytest

      - name: Crear ejecutable con PyInstaller
        run: |
          python -m PyInstaller --noconfirm --clean --windowed --onedir --name MotorLocal --paths src --collect-all motorlocal main.py

      - name: Comprimir aplicación
        shell: pwsh
        run: |
          Compress-Archive -Path "dist\MotorLocal\*" -DestinationPath "dist\MotorLocal-Windows.zip" -Force

      - name: Guardar ZIP privado como artefacto de Actions
        uses: actions/upload-artifact@v4
        with:
          name: MotorLocal-Windows
          path: dist/MotorLocal-Windows.zip
          if-no-files-found: error
          retention-days: 14
