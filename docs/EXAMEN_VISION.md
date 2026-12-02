# Examen local de Pelo

El botón **Examen local** permite seleccionar cualquier fotografía y estimar sus características a partir de las fotos y fichas de Pelo que el usuario haya clasificado en la base de datos de MotorLocal.

## Funcionamiento

- La fotografía se selecciona desde un archivo; puede estar fuera de la biblioteca o haber sido importada previamente.
- MotorLocal compara localmente descriptores visuales sencillos (distribución de color, luminosidad, composición aproximada y bordes) con las fotografías que tienen una ficha de Pelo.
- Las características guardadas en las referencias visualmente más cercanas se combinan para generar una estimación.
- El examen no usa una API ni envía imágenes por Internet.
- No consulta hashes, nombres de archivo ni identificadores de la foto seleccionada para averiguar si ya existe. Tampoco muestra una indicación de foto repetida.
- El resultado es una estimación por similitud, no un análisis de visión IA ni una clasificación exacta. La calidad depende de cuántas fichas y qué variedad haya guardadas.

## Preparación

Importa algunas fotografías, entra en **Editar máscara / Clasificar Pelo** y guarda las características. Después selecciona **Examen local** y elige una fotografía.

