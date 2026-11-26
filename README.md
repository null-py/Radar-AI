# Radar AI

Radar AI busca y verifica ofertas de alquiler de vehículos. La versión 2 integra Expedia Rapid mediante un adaptador de lectura. El motor Python valida la solicitud, aplica las reglas comerciales, clasifica ofertas y guarda el resultado auditable. La lógica de clasificación funciona sin un proveedor de modelos específico.

## Ejecutar

Desde la raíz del proyecto, con Python 3.10 o posterior y una base de zonas horarias IANA disponible en el sistema:

```bash
PYTHONPATH=03_Agent python3 -m radar demo
PYTHONPATH=03_Agent python3 -m unittest discover -s 03_Agent/tests -v
```

La demo utiliza una arrendadora ficticia y un reloj fijo. Devuelve una oferta verificada, una pendiente y una descartada. La demo original y su contrato v1 se conservan para reproducir resultados históricos. El flujo operativo de Expedia se describe más abajo y en [AGENTS.md](AGENTS.md).

También puedes procesar una captura existente, siguiendo el [contrato de datos](02_Project_Definition/Contrato.md).

```bash
PYTHONPATH=03_Agent python3 -m radar verificar solicitud.json captura.json
```

Los informes se guardan en `04_Logs/AGENT_Radar/<fecha>/<ejecución>/` como `execution.json` y `daily.md`. La demo usa el subdirectorio `Simulaciones`. `--salida` permite elegir otro directorio. Los códigos de salida son 0 para completado, 1 para fallo, 2 para incidente y 3 para resultado parcial.

La [extensión de Chrome](07_Chrome_Extension/README.md) guarda fichas públicas de FuelEconomy.gov y compara resultados visibles de la demo de alquileres en FastAPI local.

## Carpetas

| Carpeta | Contenido |
| --- | --- |
| `00_Governance` | Seguridad, supervisión, plantillas y 18 skills versionadas |
| `01_Reports` | Carpetas de revisión existentes e informe de la primera simulación |
| `02_Project_Definition` | Diseño, contrato de datos y protocolo de evaluación |
| `03_Agent` | Código, ejemplos sintéticos y pruebas |
| `04_Logs` | Historial del agente y registros del operador |
| `05_Backups` | Instrucciones de copia y restauración |
| `07_Chrome_Extension` | Extensión de captura manual y guía de la prueba local |

La simulación comprueba el flujo de clasificación y registro. La aceptación operativa requiere comprobar la captura de evidencia y medir falsos positivos con tarifas reales de la plataforma elegida. El proyecto se entrega sin credenciales.

## Expedia en Radar AI v0.2.0

La búsqueda de Venecia incluida recoge y devuelve en Marco Polo (VCE) a las 12:00 del 20 y del 27 de diciembre de 2026, hora de Roma. La moneda es USD y se aceptan todas las categorías automáticas. La cancelación gratuita y el pago en recogida se verifican en la tarifa. Avis, Budget, Sixt, Hertz, Europcar y Alamo solo desempatan el precio total.

```bash
PYTHONPATH=03_Agent python3 -m radar demo-v2
PYTHONPATH=03_Agent python3 -m unittest discover -s 06_Integration_Tests -v
PYTHONPATH=03_Agent python3 -m radar historial
```

Para acceso autorizado, configura `RADAR_RAPID_ACCESS_TOKEN` con un token OAuth de corta duración desde el almacén seguro del entorno. Define `RADAR_RAPID_TRAFFIC_PROFILE` con el perfil asignado. El host por defecto es `test.ean.com`. Usa `RADAR_RAPID_HOST=api.ean.com` con un perfil autorizado de producción. El canal usa `agent_tool` por defecto y puede configurarse con `RADAR_RAPID_SALES_CHANNEL` según las condiciones del socio. Completa el `country_code` real en una copia de la solicitud y ejecuta `PYTHONPATH=03_Agent python3 -m radar buscar-expedia SOLICITUD.json`. El resultado y los códigos de incidente quedan en los Dailies. Las pruebas del paquete usan respuestas simuladas.

El historial resume una semana por defecto. Puede acotarse con `--desde` y `--hasta` y consultar otro directorio con `--registros`. Agrupa fallos y campos pendientes por día, skill, proveedor y versión registrada. Una reaparición después de un día evaluado sin el problema no acredita una corrección causal. La validación con respuesta real de Rapid sigue pendiente de acceso autorizado. Consulta la [arquitectura](02_Project_Definition/Arquitectura_Expedia.md), el [contrato v2](02_Project_Definition/Contrato_v2.md) y la [matriz](02_Project_Definition/Matriz_Verificacion.md).

## TEST-OPT-001 · Optimización de duración

Radar v0.2.1 consulta una devolución por fecha con recogida fija y compara el total, el promedio diario y el costo marginal. La prueba planifica 31 devoluciones a las 12:00, del 21 de diciembre de 2026 al 20 de enero de 2027, con recogida el 20 de diciembre en VCE. Las tarifas deben tener evidencia vigente de elegibilidad por edad y de las condiciones obligatorias.

```bash
PYTHONPATH=03_Agent python3 -m radar demo-optimizacion
PYTHONPATH=03_Agent python3 -m radar planificar-optimizacion SOLICITUD.json
```

La demo usa edad, mercado y precios sintéticos. Para la primera prueba real, utiliza una copia de [test-opt-001.json](03_Agent/fixtures/test-opt-001.json), completa la edad real entre 30 y 70 años y el país del punto de venta, y configura el acceso Rapid indicado arriba. La consulta autorizada se ejecuta con `PYTHONPATH=03_Agent python3 -m radar optimizar-expedia SOLICITUD.json`. `optimization.needed_days` permite evaluar una necesidad concreta. El presupuesto global viene configurado en 300 segundos, admite entre 1 y 1800 y preserva los límites por período.

El informe guarda los períodos procesados de forma individual y los enlaza desde el resumen. Consulta el [protocolo de aceptación](02_Project_Definition/TEST-OPT-001.md).

## UX-001 · Interfaz de alquiler

```bash
PYTHONPATH=03_Agent python3 -m radar interfaz
```

Abre [Radar en localhost](http://127.0.0.1:8765/) mientras esté en ejecución. Usa `--puerto` si necesitas otro puerto. La interfaz abre en la demostración de Venecia y permite pasar al formulario, comparar ofertas y consultar sus condiciones. Para ejecutar búsquedas reales, configura previamente el acceso autorizado a Rapid. El catálogo inicial de la interfaz incluye VCE.

Cada optimización genera `resultado.md` para el usuario. El informe técnico y el JSON siguen disponibles en la sección de auditoría y en la carpeta de ejecución. Véase [UX-001](02_Project_Definition/UX-001.md).

## Flujo principal en PDF

La ficha de la primera prueba real usa [test-opt-001-expedia.json](03_Agent/fixtures/test-opt-001-expedia.json). Planifica 22 devoluciones desde el 30 de diciembre de 2026. El fixture de 31 devoluciones sigue sirviendo para reproducir la simulación histórica. Para otro itinerario, se actualiza la solicitud estructurada y se genera una ficha nueva.

Con `reportlab` y `pypdf` instalados en el Python que ejecuta Radar:

```bash
export PYTHONPATH=03_Agent
python3 -m radar ficha-pdf 03_Agent/fixtures/test-opt-001-expedia.json ficha.pdf
python3 -m radar leer-ficha ficha.pdf 03_Agent/fixtures/test-opt-001-expedia.json solicitud.json
python3 -m radar planificar-optimizacion solicitud.json
python3 -m radar optimizar-expedia solicitud.json
python3 -m radar resultado-pdf RUTA_DE_LA_EJECUCION/execution.json resultado.pdf
```

Se completan en la ficha la edad real, el país de venta y, si se conoce, el número de días de uso. El importador comprueba que la ficha corresponde a la solicitud que se le proporciona y valida los datos con el motor. La consulta real requiere acceso autorizado a Expedia Rapid. El PDF de resultados se alimenta de la ejecución guardada y enlaza los detalles de las tarifas verificadas. Los registros técnicos de cada consulta siguen en la carpeta de auditoría.
