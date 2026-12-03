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

## Revisión y aprendizaje de resultados

- El resultado muestra una fila independiente por característica.
- «Valores acertados» permite confirmar o desmarcar cada parte de un atributo múltiple; por ejemplo, conservar «Castaño» y quitar «Rosa».
- «Corrección / valor correcto» es un campo de texto independiente y siempre visible para escribir la descripción correcta.
- Las correcciones confirmadas se guardan en el historial sin modificar la ficha original.
- Si se marca la opción de guardar un ejemplo, el recorte se incorpora como referencia nueva con las etiquetas confirmadas. Los valores «No identificado» nunca se convierten en etiquetas de aprendizaje.
- Para pelo negro, blanco o gris, el comparador no penaliza el hecho de que el matiz HSV no exista en colores acromáticos.

## Nuevos datos de disposición y caída del cabello

El esquema de características incorpora tres campos adicionales:

- **Disposición del cabello:** describe si está suelto, recogido, echado hacia atrás o cae hacia un lado.
- **Lado de caída (imagen):** izquierda, derecha o ambos lados, siempre desde el punto de vista de quien mira la fotografía.
- **Ubicación exacta de la caída:** texto descriptivo libre para indicar dónde termina o reposa el cabello (junto a una mejilla, sobre un hombro concreto, ambos hombros, pecho o espalda).

El prompt de análisis externo solicita estos campos y el importador conserva las descripciones exactas. Si el dato no se aprecia, se omite como «No determinable»; no se inventa. La raya/partición sigue siendo una característica independiente.

**Límite importante:** el examen local actual compara recortes con referencias previamente clasificadas; no interpreta por sí solo la fotografía como un modelo de visión. Por eso estos datos los aporta el análisis externo o una corrección confirmada y después pueden almacenarse y reutilizarse en las referencias locales.
