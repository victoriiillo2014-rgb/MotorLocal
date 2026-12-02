# Arquitectura MotorLocal 0.1

La aplicación se organiza en capas: `ui` (PySide6), `core` (servicios comunes), `infrastructure/database` (SQLite) y `modules/pelo` (lógica específica). Las vistas no deben ejecutar SQL directamente.

## Persistencia
`motor_central.db` registra módulos e imágenes originales. `pelo.db` guarda referencias y atributos de Pelo. La base del módulo se crea al solicitarlo; los módulos futuros no se crean en 0.1. Cada base tiene versión de esquema propia.

## Biblioteca visual
El original se copia una sola vez, identificado por SHA-256 calculado en bloques. Las referencias enlazan mediante `image_id`. Miniaturas son derivadas; el original no se modifica.

## Aprendizaje
En esta entrega aprendizaje significa conservar ejemplos clasificados manualmente y permitir recuperarlos desde SQLite. No hay reconocimiento automático ni entrenamiento de redes neuronales.

## Recursos y actualizaciones
La importación se procesa imagen a imagen y copia archivos mediante streaming del sistema. El gestor avanzado de recursos, cola de tareas cancelable, backups, rollback y actualización firmada están pendientes de implementación y pruebas.

## Datos
Los datos de usuario viven en `%LOCALAPPDATA%\MotorLocal\Datos` en Windows, separados del repositorio y de la instalación.
