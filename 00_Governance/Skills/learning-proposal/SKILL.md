---
name: learning-proposal
description: Propone mejoras supervisadas para skills y verificaciones de Radar AI.
metadata:
  version: "1.0.0"
---

# learning-proposal

## Activación, entrada y herramientas

Actívala ante evidencia de un patrón reproducible. Entrada: registros comparables y etiquetas del supervisor. Herramientas: pruebas locales y plantilla de revisión.

## Salida y validaciones

Devuelve hipótesis, cambio propuesto, casos reproducibles, resultados de pruebas y reversión. Comprueba que la mejora no admita falsos positivos conocidos.

## Errores y límites

Conserva las propuestas para aprobación humana antes de modificar cualquier skill, instrucción, configuración o permiso.

## Prueba

Probar un patrón de cancelación no resuelta y verificar que la propuesta no modifique los archivos activos.
