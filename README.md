# MotorLocal 0.1 — motor central + Pelo

Proyecto de escritorio local para Windows. Esta entrega contiene una **base funcional inicial**, no la totalidad de las funciones descritas en el prompt.

## Implementado
- GUI PySide6.
- Bases SQLite central y Pelo (Pelo se crea al abrir el módulo).
- Importación de imágenes, SHA-256 en streaming, detección de duplicados exactos y miniaturas.
- Biblioteca visual, clasificación básica de Pelo y persistencia de referencias.
- Catálogos JSON y validador.
- Pruebas iniciales y workflow de GitHub Actions.

## Pendiente
Editor avanzado de regiones/máscaras, búsqueda inteligente, parser natural completo, cola de tareas cancelable, panel de recursos, backups/restauración, actualizador modular con rollback y firma, instalador validado en máquina limpia y reconocimiento automático. No se afirma que estas funciones estén terminadas.

## Ejecutar en Windows
1. Instala Python 3.11 o 3.12.
2. Ejecuta `scripts\preparar_entorno.bat`.
3. Ejecuta `scripts\ejecutar_desarrollo.bat`.

Pruebas: `python -m pytest`. Datos de usuario: `%LOCALAPPDATA%\MotorLocal\Datos` (fuera del repositorio).

Sube el contenido de esta carpeta a la raíz del repositorio GitHub.
