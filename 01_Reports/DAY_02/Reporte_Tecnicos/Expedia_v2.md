# Validación de Radar AI v0.2.0

La solicitud de Venecia coincide con el aeropuerto, fechas, horas, zona y moneda del material recibido. El punto de venta y la edad permanecen abiertos en esa solicitud. La simulación usa US y 40 años como datos de prueba independientes.

| Caso sintético | Resultado |
| --- | --- |
| Hertz y alternativa con USD 170,00 | Ambas verificadas. Hertz aparece primero por desempate |
| Avis con USD 184,20 | Verificada, detrás de la alternativa más económica |
| Budget sin plazo de cancelación verificable | Pendiente |
| Sixt con prepago obligatorio | Descartada |

Pasaron 12 pruebas históricas y 17 de integración simulada. Las pruebas incluyen identidad de tarifa, evidencia caducada, edad, impuestos, recuperación parcial, cambio de proveedor y bloqueo de destinos ajenos o métodos distintos de GET. La comprobación de configuración sin credenciales registra un incidente. La [simulación v2](../../../04_Logs/AGENT_Radar/Simulaciones/2026-11-25/RAD-071c8b1c70f54aeb8f395ff50af037f6/) contiene el Daily y el registro estructurado.

La revisión de la especificación oficial permitió alinear parámetros, autenticación y estructura de detalle. Queda pendiente una consulta con acceso de socio y la validación comercial contra resultados reales.
