# Contrato de datos v1

## Solicitud

El JSON recibe siete cadenas obligatorias. `pickup_location` indica una sucursal, dirección o aeropuerto resuelto. `pickup` y `return` llevan fecha y hora ISO 8601 con desplazamiento explícito. `timezone` identifica la zona IANA oficial de la sucursal que debe corresponder a ambos instantes. `company` identifica a la arrendadora que entrega el vehículo. `currency` lleva un código de moneda de tres letras. `category` indica la categoría acordada con el usuario. La recogida debe estar en el futuro y la devolución debe ser posterior.

Los requisitos fijos son `transmission: automatic`, `cancellation: free` y `payment: at_pickup`. Pueden omitirse de la entrada ya que el motor los incorpora a la solicitud validada. Una ubicación ambigua se resuelve en la fase de búsqueda antes de usar el motor.

## Captura

El contenedor es `{"offers": [...]}`. Opcionalmente admite `human_intervention: true` y un texto `incident` que detiene el procesamiento y registra la causa. Cada oferta tiene `id` único dentro del lote, `url` HTTPS directa a la tarifa, `observed_at` ISO 8601 y `claims`.

Cada condición presente en `claims` tiene un `value` normalizado y `evidence` con `url`, `quote` literal que respalda el valor, `observed_at` y, opcionalmente, `capture` como referencia local a una captura sanitizada. Para términos compuestos conserva en la cita los fragmentos de la misma fuente que respaldan todos los atributos. No rellenes valores a partir de etiquetas ambiguas ni mezcles evidencia entre tarifas. Si hay contradicción sin resolver, omite el campo.

Para detallar por qué falta evidencia, la oferta admite `uncertainties`, un objeto que asocia el nombre del campo con una explicación breve.

| Campo | Valor normalizado |
| --- | --- |
| `pickup_location`, `company`, `category` | Texto que coincide con el requisito, tras resolver equivalencias documentadas |
| `pickup`, `return` | Instantes ISO 8601 con desplazamiento |
| `transmission` | `automatic` o `manual` |
| `cancellation` | `free` booleano y, si es gratuita, `deadline` ISO 8601 con desplazamiento |
| `payment` | `method` con `at_pickup` o `prepay` y `mandatory_prepayment` booleano |
| `price` | `total` como cadena decimal, `currency` e `includes_mandatory_charges` booleano |
| `availability` | Booleano que respalda si la tarifa sigue seleccionable |
| `deposit` | `required` booleano y, cuando consten, `amount` y `currency` |
| `card` | `required` booleano y `terms` si la tarjeta es obligatoria |
| `age` | `minimum` entero y `terms` si hay condiciones adicionales |

La vigencia de la consulta y de las citas es de 30 minutos. El precio se compara como decimal en la moneda solicitada. El depósito se presenta separado del total del alquiler, con el importe si está publicado. Tarjeta y edad se reportan como restricciones y pueden quedar sin confirmar. Las demás condiciones definen la clasificación. Un incumplimiento confirmado prevalece sobre cualquier dato faltante. Una tarifa con todas las condiciones obligatorias confirmadas es `VERIFICADA`. Los casos intermedios quedan `PENDIENTE`.

El motor valida estructura, vigencia y valores normalizados. El agente extractor y el supervisor deben comprobar que la cita respalda el valor y pertenece al mismo itinerario y tarifa. El motor local carece de un mecanismo independiente para autenticar una página externa o derivar la semántica de texto libre.

Los ejemplos de [solicitud](../03_Agent/examples/solicitud.json) y [captura](../03_Agent/examples/captura.json) contienen únicamente datos sintéticos.
