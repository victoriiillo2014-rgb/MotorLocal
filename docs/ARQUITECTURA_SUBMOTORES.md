# Arquitectura de submotores de MotorLocal

## Objetivo

MotorLocal se organiza como un motor principal que coordina módulos especializados. El análisis facial es un submotor de apoyo al análisis capilar: aporta referencias anatómicas estimadas por el modelo para ayudar a situar la cara y entender las relaciones espaciales del cabello.

## Submotor facial actual

El submotor usa MediaPipe Face Landmarker y el modelo local `face_landmarker.task`, que se incorpora al paquete de Windows durante la compilación. No requiere que el usuario etiquete ojos, nariz o boca ni que descargue el modelo por separado.

Extrae regiones de referencia para:
- ojos y sus contornos;
- puente, punta y alas de la nariz;
- comisuras y regiones de los labios;
- mejillas;
- mentón y zona central de la frente;
- laterales y óvalo facial.

Calcula relaciones 2D cuando existen suficientes anclas, como la inclinación aproximada de la línea de los ojos, la línea de la boca y el desplazamiento proyectado de la nariz respecto al eje de los ojos.

## Límites y abstención

- Las coordenadas son estimaciones del modelo; no son una reconstrucción anatómica ni prueban que cada rasgo sea directamente visible.
- La inclinación y las asimetrías son referencias proyectadas 2D, no una estimación fiable de pose 3D.
- La ausencia de una región no significa que el rasgo no exista.
- El óvalo facial no representa el contorno del cráneo ni la extensión del cabello.
- El modelo no proporciona una medida fiable de visibilidad u oclusión por rasgo. No se debe afirmar que ha reconocido como visible un ojo tapado, una nariz oculta o una zona de pelo invisible. Cada región queda marcada como estimación y con visibilidad no evaluada.
- Si no hay señales suficientes, el submotor debe informar de ello y abstenerse.

## Integración con el submotor capilar

El análisis capilar puede utilizar las regiones faciales como sistema de referencia espacial, pero no debe confundir piel, pelo, ropa, fondo ni accesorios. La clasificación de cabello debe apoyarse también en textura, continuidad, forma, color, contorno y relaciones con cuello y hombros.

La información facial no debe decidir por sí sola si existe una coleta, trenza, moño, flequillo, raya o cabello suelto. Esas categorías requieren evidencia capilar propia.

## Evolución prevista

1. Validar el detector con fotografías variadas: frontal, tres cuartos, perfil, distintas inclinaciones, gafas, maquillaje, iluminación y oclusiones parciales.
2. Añadir métricas de calidad y pruebas con imágenes reales, sin inventar puntuaciones de confianza que el modelo no entregue.
3. Construir el análisis espacial capilar alrededor de las anclas faciales, cuello y hombros.
4. Incorporar clasificadores especializados para peinados solo cuando existan datos y pruebas suficientes.
5. Mantener cada submotor desacoplado y con resultados explícitos, para poder ampliarlo sin rehacer MotorLocal.

## Referencias visuales

El modelo preentrenado de MediaPipe aporta su conocimiento aprendido a partir de sus datos de entrenamiento; esta implementación no incorpora una colección adicional de fotografías etiquetadas por nosotros. Si se añaden referencias propias en el futuro, deberán ser variadas, autorizadas y representativas, y servir para validar o entrenar componentes concretos, no para sustituir el modelo por una galería de ejemplos.


## Submotor capilar: geometría observable del recorte

La primera ampliación del submotor capilar incorpora descriptores de la máscara alfa del recorte:
- distribución de ocupación en una cuadrícula;
- perfiles de ocupación horizontal y vertical;
- desplazamiento del centro de masa por franjas verticales;
- relación de aspecto y extensión de los límites seleccionados.

Estos descriptores se usan como señal adicional al comparar características relacionadas con forma y estructura. No equivalen a reconocer semánticamente una trenza, coleta o moño.

### Calidad de la selección

El editor permite una selección rectangular o una máscara dibujada. Si la máscara ocupa prácticamente todo el recorte, el motor lo identifica como selección rectangular y advierte que no dispone de un contorno capilar segmentado. En ese caso no presenta la forma del rectángulo como si fuera la silueta real del cabello.

Una máscara parcial aporta más información geométrica, pero sigue dependiendo de la delimitación humana actual. Esta fase no segmenta automáticamente pelo frente a piel, ropa, fondo o accesorios, ni reconstruye cabello oculto. La clasificación de peinados requiere un componente específico entrenado y validado con fotografías variadas y etiquetas fiables.
