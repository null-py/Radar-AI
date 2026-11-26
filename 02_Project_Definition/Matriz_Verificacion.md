# Matriz de verificación Expedia

| Condición | Prioridad | Evidencia de la tarifa |
| --- | --- | --- |
| Recogida y devolución | Obligatoria | Ubicación, fecha y hora devueltas por el detalle |
| Identidad del proveedor | Obligatoria | Nombre del proveedor y comprobación de consistencia entre resultado y detalle |
| Preferencia de proveedor | Desempate | Coincidencia con la lista configurable |
| Transmisión automática | Obligatoria | Especificación o código ACRISS válido. Manual se descarta y desconocida queda pendiente |
| Cancelación gratuita | Obligatoria | Vigencia y tramo sin penalización en las reglas de cancelación. Una política genérica carece de alcance suficiente |
| Pago en recogida | Obligatoria | Cobro por proveedor y cero importe debido al reservar, o términos expresos revisados. Un prepago obligatorio descarta |
| Precio total | Obligatoria | Total en moneda solicitada con impuestos y cargos obligatorios incluidos y edad evaluada para determinar el precio |
| Disponibilidad | Obligatoria | Detalle vigente recuperado desde la tarifa seleccionable en disponibilidad, o evidencia revisada de que sigue seleccionable |
| Edad | Informativa y de elegibilidad | Edad mínima y máxima si están publicadas. Una edad incompatible descarta. La edad desconocida deja el precio provisional |
| Categoría | Informativa | Categoría publicada o primer carácter ACRISS |
| Depósito o bloqueo | Informativa | Requisito, importe y moneda cuando constan |
| Tarjeta | Informativa | Tipo de tarjeta y condiciones verificadas |
| Kilometraje y combustible | Informativa | Límite o política de la tarifa |
| Seguro y franquicia | Informativa | Cobertura, franquicia y moneda |
| Cargos locales | Informativa | Conceptos, importes y moneda publicados. Si un cargo obligatorio puede cambiar el total, el precio queda pendiente |

Las ofertas verificadas se ordenan por total ascendente y la preferencia de proveedor desempata. Las pendientes y descartadas se conservan con el motivo de cada condición. Las recomendaciones se extraen de las verificadas y requieren una ejecución sin incidente.
