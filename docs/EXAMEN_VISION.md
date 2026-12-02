# Examen visual a ciegas

MotorLocal tiene un botón **Examen (IA)** que analiza una fotografía seleccionada por el usuario.

## Comportamiento

- El examen abre un selector de archivo y procesa únicamente esa imagen.
- No busca el archivo en la biblioteca, no consulta hashes, referencias, máscaras, recortes ni bases de datos.
- No guarda la imagen ni la respuesta en la biblioteca de MotorLocal.
- Cada petición contiene una única imagen y una instrucción fija de análisis del cabello.
- El análisis se ejecuta en segundo plano para mantener la interfaz receptiva.
- Se solicita a la API que no almacene la respuesta (store: false).

La frase «a ciegas» significa que MotorLocal no consulta sus propios datos previos. El proveedor de visión puede haber visto imágenes parecidas durante su entrenamiento; no es posible garantizar que una imagen sea completamente nueva para el modelo.

## Configuración

1. Crear una clave de OpenAI API en el portal de desarrolladores de OpenAI.
2. En MotorLocal, pulsar **Configurar IA** y pegar la clave.
3. Elegir un modelo de visión habilitado para la cuenta.
4. Pulsar **Examen (IA)** y seleccionar una fotografía.

La clave se guarda mediante keyring en el almacén de credenciales de Windows, no en un archivo de configuración de texto. El archivo Datos/Configuracion/examen_vision.json solo guarda el nombre del modelo.

## Costes y privacidad

OpenAI API se factura por separado de una suscripción de ChatGPT. Cada examen envía la fotografía elegida al servicio de OpenAI a través de Internet y puede generar un coste. No se hace ninguna petición hasta que el usuario pulsa el botón Examen y selecciona una imagen.

El resultado es una descripción asistida por IA, no una clasificación infalible. El modelo debe señalar características que no se puedan determinar con claridad.
