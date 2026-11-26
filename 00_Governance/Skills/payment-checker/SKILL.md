---
name: payment-checker
description: Verifica pago en recogida, prepago obligatorio, depósito y tarjeta en Radar AI.
metadata:
  version: "1.0.0"
---

# payment-checker

## Activación, entrada y herramientas

Actívala al revisar términos de pago. Entrada: políticas de la tarifa. Herramientas: navegador y comprobaciones de radar.verify.

## Salida y validaciones

Devuelve modalidad, obligación de prepago, depósito o bloqueo y requisito de tarjeta, cada uno con evidencia. Distingue el cargo obligatorio anticipado de la retención al recoger.

## Errores y límites

Si las cláusulas se contradicen, deja el campo pendiente. Evita ingresar datos de pago o activar una reserva.

## Prueba

Probar pago en recogida con depósito, prepago parcial obligatorio y ausencia de términos.
