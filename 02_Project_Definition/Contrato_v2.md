# Contrato de datos v2

La solicitud separa `source`, `itinerary`, `requirements`, `preferences` y `execution`. `search_id` identifica la búsqueda. Cada tramo tiene nombre, hora ISO 8601 con desplazamiento y zona IANA propia. La devolución es explícita. Para búsquedas de aeropuerto Rapid usa el ID de región como parámetro y el código IATA devuelto en detalles para comprobar la ubicación. Para búsquedas por coordenadas se utiliza un radio de 1 km y la comprobación final requiere coincidencia con el nombre de la sucursal. El [ejemplo de Venecia](../03_Agent/fixtures/expedia-solicitud.json) reproduce el itinerario suministrado y deja la edad y el mercado sin completar.

La fuente es Expedia. `authorized_api` habilita la consulta oficial desde el comando de búsqueda. `reviewed_capture` permite verificar capturas adquiridas y revisadas legítimamente por separado. El código de país corresponde al punto de venta y se requiere antes de consultar la API. USD es la moneda solicitada, con independencia de la moneda del depósito o de cargos condicionales. La edad desconocida permite buscar con un supuesto técnico de 40 años en Rapid. En ese caso el precio se indica como provisional y la tarifa queda pendiente de confirmar.

`requirements` fija transmisión automática, cancelación gratuita, pago al recoger sin prepago obligatorio, disponibilidad y moneda. `preferences` mantiene todas las categorías y proveedores. Las seis arrendadoras de preferencia desempatan el precio total. `vehicle_categories` admite una lista de preferencias informativas sin excluir ni alterar el orden. `execution` permite reducir los máximos de 100 tarifas, 300 segundos y tres errores consecutivos.

## Captura y evidencia

Un lote lleva `schema_version`, `search_id`, `source`, `captured_at`, `source_search_url`, `coverage` y `offers`. `coverage.status` es `completed` cuando se recorrió todo el conjunto devuelto por la consulta y `partial` si hubo un límite, errores o resultados sin recorrer. El motivo queda en el informe. `provider_errors` conserva códigos seguros. `incident` identifica un corte que requiere revisión.

Cada elemento de `offers` representa una tarifa con `offer_id` y `rate_id`. Un mismo `offer_id` puede llevar diferentes `rate_id`. Los identificadores de proveedor y vehículo solo se guardan cuando la fuente los documenta. Rapid documenta un identificador de alquiler por candidato. Se calcula la referencia local de tarifa a partir de ese identificador, sin persistirlo en claro. Si Expedia rota sus identificadores, no se presupone continuidad de una tarifa entre ejecuciones.

Cada dato mantiene `claims.<campo>.value` y su propia `evidence`. La evidencia identifica búsqueda y tarifa, origen, momento de observación y `scope`. El alcance `rate` es obligatorio para precio, cancelación, pago, itinerario y disponibilidad. Se admite alcance `vehicle` para transmisión y categoría con la misma identidad de vehículo. Una referencia de búsqueda es útil para la trazabilidad. Su alcance es insuficiente para confirmar una tarifa.

- `rapid_structured` guarda el dato fuente pertinente. El verificador reproduce la transformación y compara el resultado con el valor extraído. Una discrepancia deja la condición pendiente.
- `reviewed_quote` requiere cita literal, identificador del revisor y revisión independiente con `supports_value: true` y `reviewed_value` igual al valor extraído. En la revisión se lee el original y se comprueba la correspondencia con la misma tarifa antes de emitir la confirmación. El motor valida la atestación registrada. La autenticidad de una captura importada depende de quien la recopiló y revisó.
- `capture` puede referenciar una evidencia sanitizada mediante un identificador local. El informe guarda la referencia pública sin parámetros ni fragmentos. La URL de detalle con credenciales o identificadores temporales solo se utiliza en memoria durante la consulta.
- Cada consulta y evidencia tiene 30 minutos de vigencia. Una tarifa caducada queda pendiente. Una condición obligatoria con incumplimiento confirmado descarta la tarifa.

Véanse los esquemas de [solicitud](../00_Governance/Schemas/search-request-v2.json), [captura](../00_Governance/Schemas/offer-capture-v2.json) e [informe](../00_Governance/Schemas/execution-report-v2.json), y la [matriz de condiciones](Matriz_Verificacion.md).

El optimizador admite el bloque raíz opcional `optimization`, con `max_duration_seconds` para el presupuesto global y `needed_days` para la recomendación contextual. Para cada consulta activa `execution.require_age_evidence`. En esa modalidad se conserva la edad real y la elegibilidad sin respaldo deja la tarifa pendiente. El barrido y las métricas están definidos en [TEST-OPT-001](TEST-OPT-001.md).
