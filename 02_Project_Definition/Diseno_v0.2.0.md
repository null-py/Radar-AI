# Diseño funcional — Radar AI v0.2.0

## Estado

Documento de diseño. La línea base `v0.1.0` se conserva sin modificaciones funcionales. Este documento no implica que Expedia esté integrado ni que las consultas reales estén habilitadas.

## 1. Decisiones confirmadas

| Parámetro | Decisión v0.2.0 |
|---|---|
| Edad del conductor | Rango admitido por la configuración: 30 a 70 años. La edad real se solicita en cada búsqueda y se verifica contra los términos de la tarifa. |
| Categoría del vehículo | Cualquiera. |
| Transmisión | Automática, obligatoria. |
| Proveedores | Avis, Budget, Sixt, Hertz, Europcar y Alamo como preferidos; se permiten otros proveedores identificables que cumplan todos los requisitos. |
| Devolución | Configurable por búsqueda. |
| Estrategia de optimización inicial | Modo A: recogida fija y devolución variable. |
| Horizonte de la primera prueba | 31 días transcurridos desde la recogida. |
| Integración Expedia | Primero estudiar requisitos, condiciones y autorización de Rapid Car API. No implementar scraping ni asumir acceso API. |

## 2. Alcance de la primera optimización

La búsqueda recibe una recogida fija (ubicación, fecha, hora y zona horaria) y una fecha límite de devolución. El generador crea una consulta independiente por cada fecha de devolución diaria desde el día siguiente a la recogida hasta la fecha límite, ambas interpretadas en la zona horaria local de la sucursal.

Para el caso de prueba:

- Recogida fija: 20/12/2026 a las 12:00, Aeropuerto Marco Polo de Venecia (VCE).
- Última devolución: 20/01/2027 a las 12:00, en la misma sucursal.
- Zona horaria: `Europe/Rome`.
- Devoluciones candidatas: 21/12/2026, 22/12/2026, ... 20/01/2027, todas a las 12:00.
- Total esperado: 31 combinaciones de fechas.

La fecha de recogida no se desplaza en este modo. La modalidad de variar recogida y devolución queda fuera de `TEST-OPT-001` y se reserva para una ampliación posterior.

## 3. Filtros constantes en todas las combinaciones

- Transmisión automática.
- Cualquier categoría de vehículo.
- Edad real del conductor informada en la búsqueda; la configuración admite conductores de 30 a 70 años. Las reglas concretas de edad de cada proveedor/tarifa deben verificarse.
- Cancelación gratuita, con fecha límite y condiciones específicas de la tarifa verificadas.
- Pago al recoger y ausencia de prepago obligatorio.
- Ubicación de recogida fija; ubicación de devolución según el destino configurado para esa búsqueda.
- Moneda solicitada constante. No convertir importes silenciosamente.
- Proveedores preferidos como criterio secundario; no excluir automáticamente proveedores alternativos que cumplan requisitos.

Todos los demás parámetros permanecen constantes mientras se comparan fechas, para que la comparación sea válida.

## 4. Identidad de consulta y tarifa

Cada combinación tendrá un `combination_id` y un `search_id` propios. Cada resultado debe conservar `offer_id`, `rate_id`, `vehicle_id` y `provider_id` cuando la fuente los proporcione. Tarifas distintas de un mismo vehículo se evalúan por separado: las condiciones de cancelación, pago, precio y depósito pueden variar por tarifa.

La evidencia debe asociarse a la combinación y tarifa exactas. Una política general del proveedor no demuestra por sí sola las condiciones de una tarifa concreta.

## 5. Cálculos y clasificaciones

Por tarifa verificada se calcularán:

- Duración en días y horas reales entre los instantes locales con zona horaria.
- Precio total y moneda.
- Precio medio diario = precio total / días facturables de alquiler.
- Diferencia de precio y días frente a una alternativa comparable.
- Costo marginal por día adicional = diferencia de precio / diferencia de duración, solo si la diferencia de duración es positiva.
- Depósito y cargos obligatorios por separado cuando la fuente los publique.

El informe presentará tres rankings separados:

1. Menor precio total.
2. Menor precio medio diario.
3. Mejor valor incremental: días adicionales obtenidos por el costo adicional.

No se utilizará una puntuación opaca para mezclar los tres objetivos. La recomendación explicará qué alternativa conviene según el período de uso deseado. Una tarifa de mayor duración no se recomendará como sustituto de una duración menor si el usuario no necesita esos días.

## 6. Reglas de verificación

- `VERIFICADA`: todos los requisitos obligatorios están confirmados para esa tarifa.
- `DESCARTADA`: al menos un requisito obligatorio incumple de forma confirmada.
- `PENDIENTE`: falta evidencia suficiente, hay contradicción o la tarifa no puede validarse.

No se clasificará una tarifa como gratuita por cancelación si no se conoce el plazo aplicable. No se afirmará pago al recoger si existe prepago obligatorio. Un precio que no permita determinar los cargos obligatorios se marcará pendiente para comparación concluyente.

## 7. Control de consultas

La primera prueba tiene un máximo de 31 combinaciones. Se registrarán consultas, reintentos, errores, límites y resultados. No se intentarán eludir controles, CAPTCHAs, autenticación, límites de frecuencia ni términos del proveedor. La integración de Expedia queda bloqueada hasta estudiar y confirmar el acceso y las condiciones de uso autorizadas.

## 8. Fuera de alcance de v0.2.0 / primera prueba

- Variar simultáneamente fecha de recogida y devolución.
- Reservar, pagar, modificar o cancelar alquileres.
- Suponer disponibilidad de Rapid Car API o credenciales.
- Automatizar navegación contraria a las condiciones del proveedor.
- Convertir moneda sin mostrar explícitamente tipo de cambio, fecha y fuente.
