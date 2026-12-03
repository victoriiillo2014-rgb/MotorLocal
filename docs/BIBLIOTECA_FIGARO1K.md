# Biblioteca externa Figaro1K

MotorLocal detecta una carpeta `Figaro1K` situada junto al ejecutable o dentro de la ruta de datos. Se espera esta estructura:

```
Figaro1K/
  Train/
    Originales/ Mascaras/ Etiquetas/ Metadatos/
  Test/
    Originales/ Mascaras/ Etiquetas/ Metadatos/
```

Cada partición conserva el manifiesto y los índices JSONL creados por ConversorFi. El lector comprueba los registros, las rutas de imágenes y máscaras y el recuento de etiquetas sin cargar las imágenes completas en memoria.

## Seguridad y alcance de esta primera conexión

- Es una lectura de solo consulta. No mueve ni modifica los archivos de Figaro1K.
- No escribe nada en SQLite ni altera referencias, correcciones o ejemplos ya guardados.
- No incorpora automáticamente fotografías de Figaro1K al aprendizaje manual.
- Esta fase permite a MotorLocal reconocer y validar la biblioteca. El uso de máscaras y etiquetas en un proceso de entrenamiento o evaluación se implementará después de validar el flujo y la compatibilidad de datos.
- Se conserva el código numérico original de cada etiqueta. Se muestra además una traducción descriptiva para la interfaz.

La carpeta puede permanecer junto a `MotorLocal.exe`, como en la instalación de prueba del usuario, o ubicarse en `Datos/Aprendizaje/AprendizajeAdaptado/BibliotecaExterna/Figaro1K`.
