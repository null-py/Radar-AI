---
name: cancellation-checker
description: Comprueba cancelación gratuita y la fecha límite en una tarifa de Radar AI.
metadata:
  version: "1.0.0"
---

# cancellation-checker

## Activación, entrada y herramientas

Actívala antes de clasificar una tarifa. Entrada: política de cancelación para la tarifa. Herramientas: navegador y radar.verify.cancellation.

## Salida y validaciones

Devuelve gratuidad, límite ISO 8601 y cita. Comprueba ausencia expresa de penalización y que el plazo siga vigente.

## Errores y límites

Una insignia sin condiciones o una fecha sin zona resoluble dejan el campo sin confirmar. Si hay cargo confirmado, marca incumplimiento.

## Prueba

Probar cancelación sin plazo, plazo vencido y cláusula con penalización.
