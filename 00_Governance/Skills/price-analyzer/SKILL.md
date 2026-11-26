---
name: price-analyzer
description: Verifica el total obligatorio en la moneda solicitada y permite ordenar tarifas de Radar AI.
metadata:
  version: "1.0.0"
---

# price-analyzer

## Activación, entrada y herramientas

Actívala al revisar el desglose final. Entrada: total y cargos de la tarifa. Herramienta: radar.verify.price.

## Salida y validaciones

Devuelve total decimal, moneda y evidencia de impuestos y cargos obligatorios incluidos. Conserva los depósitos y extras opcionales por separado.

## Errores y límites

Una moneda distinta incumple. Si falta el desglose necesario para confirmar el total, deja la oferta pendiente.

## Prueba

Probar USD frente a EUR y una tarifa que anuncia un total sin impuestos.
