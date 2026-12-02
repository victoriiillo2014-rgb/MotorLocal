name: MotorLocal - Compilar Windows y publicar Release

on:
  workflow_dispatch:
    inputs:
      version:
        description: "Versión para la Release (sin v, por ejemplo 0.1.1)"
        required: true
        default: "0.1.1"
        type: string
  push:
    tags:
      - "v*"

permissions:
  contents: write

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

      - name: Guardar ZIP como artefacto de Actions
        uses: actions/upload-artifact@v4
        with:
          name: MotorLocal-Windows
          path: dist/MotorLocal-Windows.zip
          if-no-files-found: error
          retention-days: 14

      - name: Determinar versión de la Release
        id: release_version
        if: github.event_name == 'workflow_dispatch' || startsWith(github.ref, 'refs/tags/v')
        shell: pwsh
        run: |
          if ("${{ github.event_name }}" -eq "workflow_dispatch") {
            $tag = "v${{ inputs.version }}"
          } else {
            $tag = "${{ github.ref_name }}"
          }
          "tag=$tag" >> $env:GITHUB_OUTPUT

      - name: Publicar en GitHub Releases
        if: github.event_name == 'workflow_dispatch' || startsWith(github.ref, 'refs/tags/v')
        uses: softprops/action-gh-release@v2
        with:
          tag_name: ${{ steps.release_version.outputs.tag }}
          name: MotorLocal ${{ steps.release_version.outputs.tag }}
          generate_release_notes: true
          files: dist/MotorLocal-Windows.zip
