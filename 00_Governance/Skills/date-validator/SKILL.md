---
name: date-validator
description: Valida el itinerario y la zona horaria para una búsqueda de Radar AI.
metadata:
  version: "1.0.0"
---

# date-validator

## Activación, entrada y herramientas

Actívala antes de abrir ofertas. Entrada: recogida, devolución y zona. Herramienta: radar.input.read_request.

## Salida y validaciones

Devuelve el itinerario normalizado o un error de entrada. Comprueba desplazamiento, horario local, orden y recogida futura.

## Errores y límites

Las horas ambiguas del cambio de horario requieren desplazamiento explícito. Rechaza instantes locales inexistentes.

## Prueba

Probar un intervalo invertido y un horario inexistente por cambio de hora.
