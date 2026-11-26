---
name: location-resolver
description: Resuelve aeropuertos, sucursales y direcciones de recogida para Radar AI.
metadata:
  version: "1.0.0"
---

# location-resolver

## Activación, entrada y herramientas

Actívala antes de buscar si la ubicación requiere resolución. Entrada: nombre, dirección o código. Herramientas: buscador y localizador público de la arrendadora.

## Salida y validaciones

Devuelve nombre o código exacto, zona IANA, fuente y posibles coincidencias. Comprueba que la sucursal pertenezca a la arrendadora.

## Errores y límites

Distingue terminal, oficina externa y traslado. En caso de varias coincidencias relevantes, solicita precisión.

## Prueba

Probar un código IATA con dos sucursales distintas y una sucursal inexistente.
