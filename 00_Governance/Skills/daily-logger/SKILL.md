---
name: daily-logger
description: Registra el Daily y el historial auditable de cada ejecución de Radar AI.
metadata:
  version: "1.0.0"
---

# daily-logger

## Activación, entrada y herramientas

Actívala al finalizar incluso con errores. Entrada: estado, resultados y versiones. Herramienta: radar.report.save.

## Salida y validaciones

Devuelve una carpeta por fecha e identificador con execution.json y daily.md. Comprueba que ambos archivos pertenezcan a la misma ejecución.

## Errores y límites

Si falla una escritura, comunica el fallo al operador y conserva las ejecuciones previas. Omite secretos y separa las simulaciones.

## Prueba

Probar una ejecución persistida y dos ejecuciones con identificadores distintos para la misma fecha.
