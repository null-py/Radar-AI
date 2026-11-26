---
name: vehicle-filter
description: Identifica transmisión y categoría de la tarifa exacta para Radar AI.
metadata:
  version: "1.0.0"
---

# vehicle-filter

## Activación, entrada y herramientas

Actívala al examinar un candidato. Entrada: ficha de tarifa. Herramienta: navegador y matriz del verificador.

## Salida y validaciones

Devuelve transmisión, categoría y citas. Valida el tipo de categoría acordado y exige que la transmisión se publique en la ficha.

## Errores y límites

Un modelo de ejemplo o un filtro del listado deja el dato pendiente si la ficha es ambigua.

## Prueba

Probar un sedán automático, un SUV automático y un sedán manual.
