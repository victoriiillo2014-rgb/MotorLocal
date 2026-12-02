# Actualizador de MotorLocal (Windows)

El workflow de GitHub Actions compila `updater/actualizador.py` como `MotorLocal-Actualizador.exe` y lo publica como activo independiente de la Release junto a `MotorLocal-Windows.zip`.

## Primer uso

1. Descarga `MotorLocal-Actualizador.exe` desde la Release más reciente.
2. Ejecútalo y selecciona una sola vez el archivo `MotorLocal.exe` de tu instalación.
3. Pulsa **Buscar y actualizar**. La ruta queda guardada en `%LOCALAPPDATA%\\MotorLocal\\Actualizador\\config.json`.
4. En usos posteriores, abre el mismo actualizador y pulsa el botón. Si la carpeta requiere permisos, Windows solicitará autorización UAC.

## Seguridad y conservación

- Descarga el ZIP de la última GitHub Release del repositorio oficial.
- Comprueba que el ZIP es válido y que contiene `MotorLocal.exe` antes de modificar la instalación.
- Cierra MotorLocal, crea una copia de seguridad de los archivos actuales y después instala el paquete.
- Conserva las carpetas y archivos de datos reconocidos (`Datos`, `BaseDatos`, `BibliotecaVisual`, `motor_central.db`, `pelo.db`, etc.).
- Guarda la ruta elegida y la información de la última Release en el perfil local del usuario.

## Limitaciones de esta primera versión

- El usuario inicia manualmente el actualizador; no hay actualización silenciosa en segundo plano.
- No se ejecuta todavía una restauración automática de la copia de seguridad si Windows bloquea algún archivo durante la sustitución.
- La conservación de datos dentro de la carpeta de instalación es una protección adicional; la ubicación recomendada para datos de usuario es fuera de la carpeta de programa.
- Antes de distribuirlo como definitivo hay que validar en Windows una instalación real, una actualización y la conservación de una base de datos de prueba.
