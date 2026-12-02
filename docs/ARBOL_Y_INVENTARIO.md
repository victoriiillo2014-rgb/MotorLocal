# Inventario principal

- `main.py`: punto de entrada.
- `src/motorlocal/app.py`: inicia QApplication.
- `config.py`: rutas y estructura de datos local.
- `core/image_hash.py`: SHA-256 en bloques.
- `core/image_importer.py`: importación, deduplicación y miniaturas.
- `core/visual_library.py`: consulta de biblioteca y miniaturas.
- `core/catalog_loader.py`: lectura y validación de JSON.
- `infrastructure/database/manager.py`: conexiones central y Pelo bajo demanda.
- `modules/pelo/service.py`: guardar y consultar clasificaciones.
- `modules/pelo/catalogs/*.json`: catálogos editables.
- `ui/main_window.py`: ventana de biblioteca e importación/clasificación.
- `tests/`: pruebas iniciales.
- `scripts/`: entorno, ejecución y compilación.
- `especificacion_promp_motor.txt`: requerimiento original aportado.

Los datos personales, fotografías, miniaturas y bases SQLite no deben subirse a GitHub.
