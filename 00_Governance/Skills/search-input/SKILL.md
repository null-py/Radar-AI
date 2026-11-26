---
name: search-input
description: Estructura solicitudes de búsqueda de vehículos de alquiler.
metadata:
  version: "1.0.0"
---

# search-input

## Activación, entrada y herramientas

Actívala al recibir una búsqueda nueva. Entrada: solicitud del usuario. Herramienta: contrato y validador de Radar.

## Salida y validaciones

Devuelve un objeto de solicitud. Comprueba sucursal, itinerario, zona horaria, arrendadora, moneda y categoría. Pregunta solo por datos indispensables que sigan faltando.

## Errores y límites

Si dos requisitos se contradicen, registra la ambigüedad. Excluye datos del conductor y de pago.

## Prueba

Probar una solicitud completa y otra sin moneda.
