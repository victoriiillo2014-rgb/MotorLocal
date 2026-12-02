# Examen local de Pelo

El botón **Examen local** compara recortes de cabello que el usuario marca en la fotografía de examen y en las referencias clasificadas.

## Funcionamiento

- La fotografía de examen puede estar fuera de la biblioteca.
- Antes de comparar, el usuario debe marcar únicamente la zona del cabello con el editor de máscara. El fondo, la ropa y la piel quedan fuera de la comparación.
- Las referencias también deben tener máscara y recorte guardados al clasificarlas.
- La comparación usa histogramas HSV de los píxeles enmascarados y descriptores sencillos de forma y bordes.
- El color tiene prioridad: una similitud de forma o luminosidad no puede compensar una diferencia fuerte de color.
- Solo se aceptan características respaldadas por referencias que superen un umbral conservador. Si no hay coincidencia suficiente o las referencias discrepan, MotorLocal se abstiene y muestra «No identificado».
- Las referencias antiguas sin recorte de cabello válido deben volver a clasificarse.
- El examen se realiza localmente, sin API ni envío de imágenes por Internet.

## Límites

Los umbrales iniciales son conservadores y necesitan calibrarse con un conjunto de fotografías reales variadas. El resultado es una comparación visual clásica, no una identificación exacta ni un análisis de inteligencia artificial.
