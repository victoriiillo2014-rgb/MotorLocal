# Actualizador de MotorLocal (Windows)

El actualizador sigue el mismo flujo de seguridad que el actualizador de CambiadorChroma: descarga un único ZIP de distribución, verifica primero su SHA-256 completo, extrae a una carpeta temporal, valida rutas, tamaños y SHA-256 de cada archivo y solo entonces instala.

## Uso

1. Descarga `MotorLocal-Actualizador.exe` desde la Release más reciente.
2. Selecciona la carpeta raíz que contiene MotorLocal y el Cambiador.
3. Comprueba que se ha localizado `MotorLocal.exe` y pulsa **Buscar y actualizar**.

## Protección de datos

- El manifiesto y el ZIP se publican juntos en la rama `distribution`.
- El ZIP se verifica íntegramente antes de abrirse.
- Cada archivo extraído se compara con su tamaño y SHA-256 del manifiesto.
- Se rechazan rutas absolutas, traversal y rutas de datos protegidos.
- Los archivos anteriores se respaldan antes de sustituirlos; si falla la instalación se restauran los sustituidos.
- El Cambiador, fotografías, referencias y bases de datos de usuario quedan fuera del paquete.

GitHub Actions comprueba sintaxis, pruebas y compilación. Antes de dar la actualización por probada en un equipo real, hay que realizar allí una instalación/actualización y comprobar la conservación de datos.
