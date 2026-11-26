---
name: error-analyzer
description: Clasifica fallos de validación, búsqueda y extracción e identifica recurrencias en Radar AI.
metadata:
  version: "1.0.0"
---

# error-analyzer

## Activación, entrada y herramientas

Actívala si una ejecución falla o varias condiciones quedan sin confirmar. Entrada: registros y evidencia. Herramientas: radar.agent.analyze y registros aprobados.

## Salida y validaciones

Devuelve etapa, frecuencia, patrones y causas comprobadas o hipótesis. Comprueba si los casos remiten al mismo campo y proveedor.

## Errores y límites

Las hipótesis carecen de autoridad para cambiar permisos. Ante el umbral de parada, registra un incidente.

## Prueba

Probar tres errores de extracción consecutivos y dos ofertas sin el mismo dato.
