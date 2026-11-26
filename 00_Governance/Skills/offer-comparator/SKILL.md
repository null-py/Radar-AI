---
name: offer-comparator
description: Clasifica y ordena las ofertas de Radar AI usando la matriz de verificación.
metadata:
  version: "1.0.0"
---

# offer-comparator

## Activación, entrada y herramientas

Actívala después de verificar. Entrada: resultados por condición. Herramienta: radar.verify.compare.

## Salida y validaciones

Devuelve primero las ofertas verificadas en orden ascendente de precio, seguidas de pendientes y descartadas. Comprueba que solo se ordenen por precio las verificadas de la moneda solicitada.

## Errores y límites

Una contradicción obligatoria confirmada prevalece sobre datos faltantes. Conserva los motivos por condición.

## Prueba

Probar un lote con los tres estados y dos verificadas con distintos precios.
