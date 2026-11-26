---
name: availability-checker
description: Comprueba si una tarifa de Radar AI sigue seleccionable para el itinerario consultado.
metadata:
  version: "1.0.0"
---

# availability-checker

## Activación, entrada y herramientas

Actívala justo antes de finalizar la captura. Entrada: tarifa e itinerario. Herramientas: navegador y radar.verify.availability.

## Salida y validaciones

Devuelve disponibilidad booleana, cita y fecha de observación. Comprueba que la tarifa siga visible como seleccionable para el mismo itinerario.

## Errores y límites

Un listado genérico o antiguo deja la disponibilidad pendiente. Evita acciones que reserven o bloqueen inventario.

## Prueba

Probar una tarifa seleccionable, una agotada y evidencia caducada.
