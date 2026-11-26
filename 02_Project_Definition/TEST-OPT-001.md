# TEST-OPT-001 — Optimización con recogida fija y devolución variable

## Identificación

- Versión del optimizador: Radar AI v0.2.1
- Tipo: prueba funcional y de regresión del optimizador de períodos
- Modo: A — recogida fija, devolución variable
- Horizonte: 31 días transcurridos
- Estado: PASS simulado; prueba real pendiente de acceso, configuración y revisión

## 1. Objetivo

Comprobar que Radar genere las 31 combinaciones de devolución posibles para una recogida fija, obtenga o procese los resultados de cada combinación, verifique cada tarifa y calcule cuál ofrece el mejor equilibrio entre duración y precio sin sacrificar los requisitos obligatorios.

## 2. Datos de entrada

| Campo | Valor |
|---|---|
| Proveedor/fuente | Expedia Rapid (adaptador implementado; acceso del socio pendiente) |
| Recogida | Venice Marco Polo Airport (VCE), 20/12/2026 12:00 |
| Devolución máxima | Venice Marco Polo Airport (VCE), 20/01/2027 12:00 |
| Zona horaria | `Europe/Rome` |
| Edad del conductor | Debe suministrarse; dentro del rango de configuración 30–70 |
| Transmisión | Automática |
| Categoría | Cualquiera |
| Cancelación | Gratuita, confirmada por tarifa |
| Pago | Al recoger, sin prepago obligatorio |
| Moneda | USD |
| Proveedores preferidos | Avis, Budget, Sixt, Hertz, Europcar, Alamo Rent a Car |
| Otros proveedores | Permitidos si son identificables y cumplen todos los requisitos |
| Orden de consulta | Fecha de devolución ascendente |

## 3. Combinaciones esperadas

La recogida permanece en `2026-12-20T12:00:00+01:00`. Se generan devoluciones a las 12:00 hora local en cada fecha desde 2026-12-21 hasta 2027-01-20, inclusive.

Resultado esperado del generador: exactamente 31 combinaciones únicas, ordenadas cronológicamente. No debe existir una combinación con devolución igual o anterior a la recogida ni posterior al límite. No debe cambiar la fecha/hora/ubicación de recogida.

## 4. Pruebas de cálculo con datos sintéticos

Estos datos son fixtures de prueba, no precios reales de Expedia.

| Caso | Duración | Total sintético | Resultado esperado |
|---|---:|---:|---|
| A | 10 días | US$90 | US$9.00/día |
| B | 21 días | US$95 | US$4.5238/día; frente a A: +11 días por +US$5 = US$0.4545 por día adicional |
| C | 31 días | US$160 | US$5.1613/día; frente a B: +10 días por +US$65 = US$6.50 por día adicional |

El optimizador debe identificar B como mejor valor incremental frente a A, pero no debe declararla universalmente mejor que todas las alternativas ni asumir que el usuario necesita 21 días. Debe mantener rankings distintos por total, promedio diario y valor incremental.

## 5. Casos funcionales

1. **Generación de fechas:** produce exactamente 31 devoluciones y conserva la recogida fija.
2. **Cruce de año:** calcula correctamente fechas de diciembre de 2026 a enero de 2027.
3. **Zona horaria:** conserva `Europe/Rome` y la hora local 12:00; calcula la duración a partir de instantes con zona horaria.
4. **Orden de precio:** ordena precio total ascendente sin confundirlo con el ranking de valor incremental.
5. **Tarifa extendida:** detecta el caso B de fixture como incremento de solo US$5 por 11 días adicionales frente a A.
6. **Misma unidad, tarifas distintas:** evalúa cada `rate_id` separadamente aunque comparta vehículo.
7. **Cancelación no gratuita:** descarta una tarifa si el incumplimiento está confirmado.
8. **Cancelación desconocida:** deja la tarifa pendiente, no verificada.
9. **Prepago obligatorio:** descarta una tarifa que incumpla pago al recoger sin prepago obligatorio.
10. **Transmisión manual:** descarta la tarifa.
11. **Proveedor alternativo:** permite una oferta de otro proveedor si cumple los requisitos; la preferencia de marca solo afecta el criterio secundario de ranking.
12. **Evidencia incompleta:** marca pendiente cualquier tarifa cuyo precio o condición obligatoria no esté respaldada por evidencia específica de la tarifa.
13. **Combinación sin resultados:** registra cero resultados para esa combinación; no inventa ofertas ni reutiliza resultados de otra fecha.
14. **Error de proveedor o límite:** registra el incidente y respeta política de reintentos y límites; no intenta evadir controles.
15. **No mutación de recogida:** cualquier cambio accidental en recogida debe hacer fallar la validación de la combinación.

## 6. Criterios de aceptación

- 31/31 combinaciones generadas correctamente.
- 0 cambios no autorizados en recogida, hora, ubicación o filtros constantes.
- Cálculos de duración, precio diario y costo marginal correctos dentro de la precisión decimal definida.
- Ninguna tarifa incumplidora aparece como verificada.
- Ninguna tarifa pendiente aparece en el ranking de ofertas verificadas sin una etiqueta explícita.
- Evidencia vinculada a la combinación y tarifa correctas.
- Informe con tres clasificaciones separadas y explicación de las diferencias.
- Registro auditable de consultas, errores, reintentos y resultados.

## 7. Evidencias de ejecución requeridas

Guardar como mínimo:

- Solicitud normalizada y su `search_id`.
- Lista de 31 combinaciones con `combination_id`.
- Respuesta original o referencia autorizada de cada consulta.
- Ofertas normalizadas con IDs de oferta/tarifa/vehículo/proveedor.
- Evidencia de cada requisito obligatorio.
- Resultados de cálculo y rankings.
- Incidentes, consultas fallidas y reintentos.
- Informe final y resultado PASS/FAIL con versión del código.

## 8. Condición de ejecución real

La primera consulta real se ejecutará después de confirmar el acceso autorizado de Rapid, el país del punto de venta y la edad real del conductor. El [archivo de prueba](../03_Agent/fixtures/test-opt-001.json) deja ambos datos de búsqueda sin completar. Hasta entonces se usan respuestas sintéticas. El resultado comercial real requiere contrastar los datos originales y la evidencia de las tarifas observadas.

## 9. Reconciliación e implementación

La copia de Descargas contenía esta especificación y el código de v0.1.0. El proyecto de trabajo tenía la integración Rapid y el verificador v2. El optimizador conserva el diseño de recogida fija y usa esa integración. El 30 de diciembre es el caso de cálculo de 10 días. El primer período del barrido oficial empieza el 21 de diciembre.

El cálculo utiliza segundos transcurridos entre instantes UTC y divide por 86.400 para comparar días de 24 horas. Un cambio de horario local puede producir fracciones de día. Si una devolución intermedia cae en una hora inexistente o ambigua, el plan se detiene y solicita aclarar esa hora. Radar presenta el precio informado por la tarifa y los cargos y depósitos publicados por separado.

Las diferencias frente a la tarifa más barata figuran por tarifa verificada. El ranking incremental compara la tarifa verificada más barata de cada duración con la siguiente duración disponible. El cálculo acepta un incremento negativo cuando la duración superior cuesta menos. `needed_days` permite mostrar la tarifa más económica que cubre el uso indicado. Con días de uso sin especificar, el informe presenta las tres clasificaciones y explica el beneficio incremental sin elegir una duración en nombre del usuario.

Cada período genera un Daily independiente. El informe general conserva el alcance, todos los períodos previstos, el estado de cada consulta, sus contadores, la referencia a la evidencia y los rankings. El campo `evaluation` vale `PASS_SIMULADO` cuando los resultados conocidos coinciden; una búsqueda real completa queda `PENDIENTE_REVISION` hasta auditarla. Un incidente o recorte impide considerar completa la prueba. El cliente se detiene ante incidentes y no reintenta automáticamente.

La verificación de edad del optimizador acepta límites explícitos en reglas de la tarifa reconocidas por el adaptador. Si el formato o el texto no permite verificar la elegibilidad, la tarifa queda pendiente. La primera prueba real permitirá comprobar qué formatos de edad devuelve Rapid para el perfil autorizado.

## Primera ejecución real con el intervalo de diciembre a enero

La solicitud `test-opt-001-expedia.json` fija el 30 de diciembre de 2026 como primera devolución y mantiene la última el 20 de enero de 2027, a las 12:00 en VCE. Esta configuración exige exactamente 22 fechas consecutivas con recogida fija el 20 de diciembre. Los criterios de verificación y cálculo anteriores se aplican a esas 22 fechas. La simulación histórica de 31 combinaciones conserva su fixture independiente.

El PDF de preparación permite completar edad, país de venta y días de uso. Antes de consultar, Radar vincula la ficha con la solicitud de origen y valida el itinerario. El PDF de resultados se genera con los registros de optimización y la evidencia por período. La documentación de acceso se encuentra en [Expedia Rapid](https://developers.expediagroup.com/rapid/cars).
