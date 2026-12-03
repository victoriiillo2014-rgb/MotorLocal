# Actualizador de MotorLocal (Windows)

El actualizador adopta el mismo mecanismo portable por carpetas que CambiadorChroma.

## Instalación y migración del actualizador

La migración desde el actualizador antiguo de un solo EXE es automática. Al ejecutar la versión antigua desde la carpeta `Actualizador`, esta descarga y verifica el nuevo paquete portable, prepara `Actualizador.new`, espera a que se cierre, sustituye la carpeta completa y abre la versión nueva. También traslada la configuración guardada para conservar la ubicación de MotorLocal. No hace falta extraer archivos manualmente.

En las siguientes actualizaciones se repite el mismo procedimiento: descarga verificada, sustitución completa de la carpeta, comprobación de que la nueva versión arranca y eliminación de la anterior. Si algo falla, intenta restaurar la carpeta previa.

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
