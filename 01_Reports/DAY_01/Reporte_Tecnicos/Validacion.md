# Validación inicial del motor

La primera ejecución procesó tres ofertas sintéticas con el mismo itinerario, arrendadora, moneda y categoría.

| Oferta | Resultado | Evidencia determinante |
| --- | --- | --- |
| DEMO-01 | VERIFICADA | USD 184.20 con cargos obligatorios incluidos, cancelación sin penalización vigente y pago en recogida. Se informa por separado el depósito de USD 250.00, la tarjeta requerida y la edad mínima de 25 años. |
| DEMO-02 | PENDIENTE | Falta evidencia de la política de cancelación. |
| DEMO-03 | DESCARTADA | La política exige prepago obligatorio. |

Las 12 pruebas del motor finalizaron correctamente. El registro de la simulación está en [Dailies de simulación](../../../04_Logs/AGENT_Radar/Simulaciones/2026-11-25/). La precisión y cobertura en una plataforma real siguen pendientes de evaluación.
