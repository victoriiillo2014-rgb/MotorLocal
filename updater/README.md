# Actualizador de MotorLocal (Windows)

El actualizador adopta el mismo mecanismo portable por carpetas que CambiadorChroma.

## Instalación del actualizador

La primera migración a este formato requiere sustituir una vez la carpeta completa:

1. Descarga `MotorLocal-Actualizador-portable.zip` desde la Release.
2. Cierra el actualizador.
3. Extrae la carpeta `Actualizador` del ZIP junto a `MotorLocal.exe`, sustituyendo la carpeta anterior.
4. Abre `Actualizador/MotorLocal-Actualizador.exe`.

A partir de ahí el propio actualizador podrá renovarse: descarga el ZIP portable verificado, prepara `Actualizador.new`, espera a que se cierre, sustituye la carpeta completa y elimina la carpeta anterior después de comprobar que la nueva versión arranca. Si falla, restaura la carpeta anterior.

## Actualizaciones normales

- Al pulsar **Actualizar MotorLocal**, primero comprueba si existe una versión nueva del actualizador. Si la hay, sustituye la carpeta portable completa y continúa automáticamente con la actualización de MotorLocal, igual que CambiadorChroma.
- El actualizador permanece en su carpeta fija `Actualizador`; no se copia dentro de nuevas carpetas en cada actualización normal.
- El botón **Actualizar solo el actualizador** permite renovar únicamente esa carpeta, sin modificar MotorLocal.
- Las actualizaciones de MotorLocal descargan el ZIP de la aplicación y verifican el SHA-256 del paquete y de cada archivo antes de instalar.
- Los archivos temporales y la copia transaccional para poder revertir un fallo se guardan en la carpeta temporal de Windows y se eliminan al terminar. En `Datos/Actualizador/CopiasZIP` se conserva únicamente el último ZIP verificado, sustituyendo el anterior. Tras una operación correcta se limpian las carpetas históricas `respaldo-anterior`, `respaldo-en-curso` y `respaldo-anterior-temporal`.
- En `Datos/Actualizador` permanecen la configuración y el manifiesto de archivos instalados; en `CopiasZIP` queda un único ZIP verificado, siempre el más reciente.

## Protección de datos

- No se modifican los datos de usuario, fotografías, referencias, modelos, bases de datos ni el Cambiador. Solo se usa `Datos/Actualizador` para la configuración, el manifiesto y el último ZIP verificado.
- Se rechazan rutas absolutas, traversal, enlaces simbólicos y rutas de datos protegidos.
- Si una sustitución falla, se restauran los archivos de la operación desde la copia temporal antes de cerrar el proceso.
- El actualizador se reemplaza mediante PowerShell oculto, espera al cierre de su propio proceso y comprueba que la nueva carpeta arranque antes de eliminar la anterior.
