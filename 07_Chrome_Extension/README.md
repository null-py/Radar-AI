# Instalar y conectar Radar AI para Chrome

El panel de Radar consulta los CSV de Web Scraper guardados en el mismo equipo. Usa **Importar un CSV** o el monitor de Descargas. Elige las fechas exactas de recogida y devolución y pulsa **Consultar CSV** para ver hasta 10 ofertas por precio total. El panel permite elegir el archivo cuando coinciden varios. Por defecto usa el archivo comparable con más ofertas con total. Cada resultado conserva el período y la referencia a su archivo. Si el símbolo `$` carece de un código de moneda, se muestra como observado y con la moneda por confirmar.

## 1. Iniciar FastAPI

Desde la raíz de Radar-AGENT, en Terminal:

```sh
python3 -m venv .venv-radar-chrome
. .venv-radar-chrome/bin/activate
python -m pip install -r 07_Chrome_Extension/requirements.txt
PYTHONPATH=03_Agent python -m uvicorn radar.dom_api:app --host 127.0.0.1 --port 8766 --no-proxy-headers
```

Deja esa Terminal abierta. En Chrome, abre [la comprobación de FastAPI](http://127.0.0.1:8766/health). Debe mostrar `{"status":"ok"}`. Para reiniciar luego, vuelve a activar el entorno y ejecuta el comando de Uvicorn.

## 2. Cargar la extensión en Google Chrome

1. Abre Google Chrome y escribe `chrome://extensions` en la barra de direcciones.
2. Activa **Modo desarrollador** y pulsa **Cargar descomprimida**. Selecciona la carpeta `07_Chrome_Extension`, donde está `manifest.json`.
3. En el menú de extensiones de Chrome, fija **Radar AI** a la barra. Abre el panel desde ese icono. El archivo `popup.html` abierto como pestaña carece de los permisos del panel de Chrome.
4. El panel debe decir **Conectado**. Si Radar ya estaba instalado desde esa carpeta, pulsa **Volver a cargar** en su tarjeta de `chrome://extensions`.

[Instrucciones oficiales de instalación de Chrome](https://developer.chrome.com/docs/extensions/get-started/tutorial/hello-world#load-unpacked)

## Funciones de versiones anteriores

Las secciones sobre capturas de imagen, consultas Rapid y búsquedas en otras fuentes describen versiones anteriores del panel. Para la versión actual, usa [Registrar la recepción y las fechas de un CSV local](#registrar-la-recepción-y-las-fechas-de-un-csv-local).

### 3. Importar una captura de precios

1. Pulsa **Importar captura**. Radar abre una pestaña de revisión.
2. Selecciona un PNG o JPEG de hasta 8 MiB que tengas permiso de procesar. Usa una imagen por tarifa y asegúrate de que se vean el precio total y las condiciones que quieres comparar.
3. Compara el texto leído con la imagen original. Completa los datos comprobables de importe, moneda, fechas y oficina. Si escribes la hora local, completa también la zona horaria. Guarda la captura y repite con las demás tarifas.
4. Pulsa **Finalizar recopilación y analizar**. Los precios de imágenes quedan identificados como observaciones hasta su verificación independiente.

Apple Vision lee la imagen en el Mac. Radar conserva el original y el texto reconocido en `04_Logs/AGENT_Radar/extension-local.images/`. El primer uso compila el lector con Xcode Command Line Tools.

## Capturar dos fichas públicas

1. Abre [Toyota Corolla 2025](https://www.fueleconomy.gov/feg/noframes/48494.shtml) directamente en Chrome. Con esa pestaña activa, pulsa el icono de Radar AI, abre **Otras fuentes** y pulsa **Leer página compatible**. Debe aparecer **Captura recibida**.
2. Repite con [Toyota Corolla FX 2025](https://www.fueleconomy.gov/feg/noframes/48496.shtml). El panel debe indicar **2 fichas públicas**.
3. Pulsa **Finalizar recopilación y analizar**. En estas fichas, el resultado esperado es 34 MPG combinados para ambos vehículos. El informe muestra las especificaciones que Radar pudo leer. Pulsa **Nueva sesión** para empezar otra recopilación.

Las fichas de FuelEconomy.gov contienen especificaciones técnicas. Para ensayar la comparación de **precios de alquiler** usa la [demo local](http://127.0.0.1:8766/radar-demo), envía los períodos de 10, 21 y 31 días y pulsa **Finalizar recopilación y analizar**. Sus importes ficticios comparables son USD 90, USD 95 y USD 160. La sección [Barrido de devoluciones con Web Scraper](#barrido-de-devoluciones-con-web-scraper) describe el flujo de Chrome para Expedia.

## Si la conexión falla

| Lo que ves | Qué comprobar |
| --- | --- |
| **Sin conexión** | Abre la comprobación de FastAPI. Si falla, revisa que Uvicorn siga abierto y escuche en `127.0.0.1:8766`. Vuelve a abrir el panel después. |
| Error al cargar la extensión | Selecciona la carpeta que contiene `manifest.json`. Para una actualización, recarga Radar desde `chrome://extensions`. |
| Se solicita una ficha pública o la demo | Abre uno de los enlaces admitidos en Google Chrome y abre el panel desde el icono con esa ficha activa. |
| **Leer página compatible** desactivado tras el análisis | Pulsa **Nueva sesión**. |

FastAPI conserva las sesiones en `04_Logs/AGENT_Radar/extension-local.sqlite3`. El navegador envía a ese servicio local los campos visibles, su URL de origen y la hora de captura. Reenviar la misma ficha agrega una captura y mantiene el recuento de fichas únicas.

## Importar una búsqueda de Expedia

Abre Expedia y consulta manualmente los resultados y el detalle de cada tarifa. Copia el texto visible. En el panel de Radar, abre **Pegar texto de Expedia**. Pega los datos de una búsqueda en el primer cuadro y el texto de sus tarifas en el segundo. Separa cada tarifa con una línea `---`. Si Expedia carga más resultados, puedes copiarlos y guardar otra captura de la misma búsqueda.

Radar conserva el texto pegado aunque carezca de etiquetas reconocibles. Para que pueda calcular, incluye al comienzo de cada cuadro las líneas que correspondan y estén respaldadas por la página. Los ejemplos siguientes son ficticios.

```text
Recogida: 2026-12-20T12:00:00+01:00
Devolución: 2026-12-30T12:00:00+01:00
Lugar de recogida: Venecia Marco Polo (VCE)
Lugar de devolución: Venecia Marco Polo (VCE)
Moneda: USD
Edad del conductor: 40
País del punto de venta: US
```

```text
Proveedor: Avis
Vehículo: Peugeot 208 o similar
Categoría: Compacto
Transmisión: Automática
Pasajeros: 5
Precio total: 90.00 USD
Cancelación: Gratuita hasta 2026-12-19T12:00:00+01:00
Pago: Pago al recoger, sin prepago obligatorio
Disponibilidad: Disponible
Elegibilidad de edad: Apta
Depósito: 250 EUR
Kilometraje: Ilimitado
```

También puedes registrar `Tarjeta requerida`, `Cargos obligatorios`, `Impuestos`, `Seguro`, `Franquicia`, `Horarios de recogida y devolución` como líneas separadas `Horario de recogida` y `Horario de devolución`, `Traslado`, `Combustible` y `Restricciones`. Si la página carece de un dato, omite su línea. Guarda cada período y pulsa **Finalizar recopilación y analizar**. Radar identifica los campos pendientes y calcula el costo marginal solo entre duraciones comparables. La captura manual aporta datos observados. La verificación de tarifas requiere evidencia independiente según el contrato v2.

## Abrir el análisis en este chat de Radar

Finaliza la recopilación y pulsa **Copiar referencia para el chat**. Pega aquí el mensaje que contiene el identificador de sesión. La extensión comparte la referencia de la sesión y Radar lee los datos directamente de SQLite en el mismo proyecto.

Para consultar una sesión desde Terminal, usa el identificador que aparece en la referencia:

```sh
PYTHONPATH=03_Agent python3 -m radar capturas-chrome
PYTHONPATH=03_Agent python3 -m radar capturas-chrome --sesion IDENTIFICADOR
```

## Consultar Expedia Rapid desde la extensión

El panel **Consultar Expedia Rapid** usa el adaptador autorizado de Radar. Deja configurados en el entorno del servicio local `RADAR_RAPID_ACCESS_TOKEN`, `RADAR_RAPID_TRAFFIC_PROFILE` y `RADAR_RAPID_HOST=api.ean.com` antes de iniciar FastAPI. El token y el perfil se cargan en el servidor. El panel solo muestra si está configurado el acceso a producción.

Elige una devolución o un intervalo de devoluciones en VCE y confirma el país de venta. El intervalo requiere la edad real entre 30 y 70 años. En una búsqueda individual, con edad desconocida, el precio queda provisional. Radar consulta disponibilidad y detalles, conserva el informe en el proyecto y aplica transmisión automática, 2 a 5 plazas, pago al recoger y cancelación gratuita. El panel muestra el alcance de la consulta y permite copiar la referencia del informe para este chat. La comparación por duraciones mantiene la recogida fija.

## Buscar en varias fuentes

Abre **Buscar en varias fuentes** y pulsa **Buscar autos** después de indicar el aeropuerto, las fechas, las horas y la moneda. La recogida y la devolución son en el mismo aeropuerto en esta primera fase. La extensión envía la solicitud a FastAPI. Los tres adaptadores procesan la misma solicitud en paralelo y cada uno entrega su estado, incluso cuando otro falla.

- **Ktemia** necesita `KTEMIA_API_KEY` en el entorno de FastAPI y un país de venta explícito. Esta versión revisa la primera página y consulta el detalle de hasta tres vehículos candidatos por búsqueda. Guarda separadamente los precios de cada vendedor.
- **OctoTrip** funciona sin clave. Su muestra está limitada por categoría. Si falta la edad, el valor predeterminado de la fuente queda registrado y los precios son provisionales. La respuesta carece de una fecha límite de cancelación.
- **CheapCarRent** funciona sin clave. La vista previa admite EUR y recogidas y devoluciones a las 12:00. Radar señala la incompatibilidad para otros horarios o monedas y conserva el momento en que la fuente consultó a sus proveedores.

**Copiar referencia para el chat** identifica el registro completo en `04_Logs/AGENT_Radar/FuentesDeAutos/`. Cada dato conserva su fuente, la tarifa, la hora de observación y el enlace de referencia de la API. Radar deja en estado pendiente los resultados informativos cuya disponibilidad, cargos o condiciones de alquiler siguen sin comprobar. Esta fase solo ejecuta búsquedas.

## Importar una exportación de Web Scraper Cloud

La [API de exportación](https://webscraper.io/documentation/web-scraper-cloud/api) requiere una cuenta de Web Scraper Cloud. En Chrome, Web Scraper permite descargar los resultados locales como CSV o XLSX. La API puede entregar el JSON de un trabajo existente en Cloud.

Para preparar una copia estructurada de un CSV local con los selectores de Radar:

```sh
PYTHONPATH=03_Agent python3 -m radar limpiar-csv-expedia exportacion.csv exportacion-limpia.csv
```

La copia incluye el período exacto de cada fila, el precio observado y su valor numérico, los estados de moneda y capacidad, y el texto de la tarjeta. Omite duplicados exactos y deja en blanco los valores ambiguos. Conserva la exportación original para registrar y auditar la captura.

Configura `RADAR_WEBSCRAPER_API_TOKEN` como secreto en el entorno local. Indica el ID numérico de un trabajo cuyos datos se hayan obtenido legítimamente.

```sh
PYTHONPATH=03_Agent python3 -m radar importar-web-scraper ID_TRABAJO --espera 120
```

Radar espera a que termine el trabajo y descarga el resultado en `04_Logs/AGENT_Radar/WebScraper/`. Usa `--espera 0` para consultar una sola vez. El comando solo hace solicitudes GET al servicio de exportación de Cloud. El resultado conserva las filas originales como datos pendientes de revisión. Para Expedia, revisa la evidencia de cada tarifa según el contrato v2 antes de pasársela al verificador.

## Registrar la recepción y las fechas de un CSV local

Radar conserva el CSV original y guarda una copia con `recibido_en`, `recogida`, `devolucion`, `zona_horaria_alquiler` y `dias_alquiler` al principio. El nombre de la copia incluye las fechas del alquiler. La hora de recepción se registra en Santo Domingo al incorporar el archivo. Las fechas y horas del alquiler se leen de `web_scraper_start_url` y los días se calculan dividiendo los segundos transcurridos entre 86.400. Para esta búsqueda en VCE Radar usa `Europe/Rome`. Para otra búsqueda con una sola zona horaria, indícala con `--zona-horaria`.

```sh
PYTHONPATH=03_Agent python3 -m radar registrar-csv-expedia RUTA_AL_CSV
PYTHONPATH=03_Agent python3 -m radar registrar-csv-expedia --vigilar ~/Downloads
```

Mientras está activo, el segundo comando incorpora los nuevos archivos `expedia-com*.csv` descargados desde Web Scraper. Guarda las copias en `04_Logs/AGENT_Radar/WebScraper/CSV/`. Cada CSV corresponde a una búsqueda. Al cambiar las fechas, exporta el CSV de la nueva búsqueda para registrar el nuevo período. La incorporación conserva los precios observados para revisión.

El panel **CSV de Expedia y períodos** de la extensión muestra los registros recientes, incluidos los del monitor. También puedes pulsar **Importar CSV o carpeta** para aplicar la misma regla a un archivo seleccionado. Radar rechaza el archivo si la URL, las fechas o las horas del período faltan o son contradictorias. Al importar de nuevo el mismo archivo con la misma zona, muestra su fecha de recepción original.

Para una carpeta completa, abre **Importar CSV o carpeta**, selecciona **Carpeta de CSV de Web Scraper** y pulsa **Registrar carpeta**. Radar evalúa los CSV de la carpeta y sus subcarpetas, y lista los archivos con errores. En **Carpetas evaluadas**, cada archivo indica su propio período y tiene un botón para consultar sus ofertas. En disco, `WebScraper/CSV/Carpetas/` contiene una carpeta identificada con la recogida más temprana y la devolución más tardía de los CSV válidos, los CSV con sus nombres fechados y un `resumen.json`. El rango describe la cobertura de los archivos y las ofertas se consultan por período exacto.

## Escaneo diario consecutivo y otros rangos en Web Scraper

En Radar AI abre **Preparar búsqueda en Expedia** y selecciona recogida y devolución con los calendarios. **Solo el período** prepara una búsqueda. En **Tipo de búsqueda** puedes elegir **Primer día y tramos hasta la devolución** (por ejemplo, 7–8 ene., 8–27 ene., 9–27 ene. y así hasta 26–27 ene.) o **Todos los pares de fechas**. Radar muestra cuántos intervalos se prepararán y una vista previa.

Pulsa **Copiar sitemap** y pégalo en **Web Scraper → Advanced → Create → Import sitemap**. **Descargar JSON** guarda una copia que puedes volver a importar. La preparación funciona sin iniciar el servidor de Radar y deja la captura a cargo de Web Scraper.

En el Finder, abre **Preparar Expedia.command** en la raíz de Radar. Escribe el inicio y el fin en formato `AAAA-MM-DD` y la hora local de Venecia. Pulsa Enter para usar los valores de [expedia-fechas.json](expedia-fechas.json). El archivo admite los campos `recogida`, `devolucion`, `hora` y `modo`. El intervalo admite de 1 a 31 días. Elige el alcance de la búsqueda:

| Opción | Qué se prepara | Ejemplo del 20 de diciembre al 3 de enero |
| --- | --- | --- |
| 1. Todos los tramos | Cada combinación de recogida y devolución dentro del rango | 105 búsquedas |
| 2. Recogida fija | Recogida el 20 y una devolución por día hasta el 3 | 14 búsquedas |
| 3. Período exacto | Recogida el 20 y devolución el 3 | 1 búsqueda |
| 4. Escaneo diario consecutivo | 20–21 dic., 21–22 dic. y así hasta 2–3 ene. | 14 búsquedas |

Los cuatro modos reutilizan [expedia-vce-exacto.sitemap.json](expedia-vce-exacto.sitemap.json). El selector `tarifa` usa **Load more results** con clic repetido y una espera de 5 segundos por clic mientras el botón esté visible y habilitado. La plantilla conserva los selectores de las tarjetas y su texto original. Cada URL activa **Free cancellation**, **2–5 passengers**, **Automatic** y las arrendadoras **Alamo Rent A Car, Avis, Budget, Dollar Rent A Car, Europcar, Hertz, Sixt y Thrifty Car Rental**. El script actualiza las fechas y horas y asigna un nombre nuevo a cada archivo.

El script guarda el JSON en `output/web-scraper/` y, en modo interactivo, lo copia al portapapeles de macOS. En Chrome, abre **Web Scraper → Advanced → Create → Import sitemap**, pega el JSON y pulsa **Import Sitemap**. Entra al sitemap nuevo y pulsa **Scrape → Start scraping**. Cuando termine, descarga el CSV en **Scraped data → .CSV**.

Desde la raíz de Radar puedes usar el archivo editable con `--usar-configuracion` o pasar las fechas directamente. `--modo` acepta `tramos`, `devoluciones`, `exacto` o `diario`. Para guardar tu modalidad habitual, escribe `"modo": "diario"` en el archivo editable.

```sh
./"Preparar Expedia.command" --usar-configuracion
./"Preparar Expedia.command" 2026-12-20 2027-01-03 --hora 12:30 --modo diario
```

La columna `web_scraper_start_url` identifica el período de cada fila. Para comparar rutas con alquileres de varios días, elige **Todos los tramos**.

Contrasta la exportación con el sitemap usado mediante `PYTHONPATH=03_Agent python3 -m radar auditar-csv-expedia exportacion.csv sitemap.json`. El resultado incluye las tarjetas por intervalo, el recuento tras descontar duplicados exactos y los intervalos pendientes. El CSV permite verificar cobertura de fechas y filas exportadas. Verifica el agotamiento de una búsqueda en la lista de Chrome.

El generador guarda las URLs en orden inverso porque Web Scraper abre primero la última URL de la cola. Así la navegación empieza en la devolución más temprana y avanza por el rango.

```sh
PYTHONPATH=03_Agent python3 -m radar rango-expedia \
  --recogida 2026-12-20 --devolucion-hasta 2027-01-20 --hora 12:30 \
  --sitemap expedia-vce.json
PYTHONPATH=03_Agent python3 -m radar registrar-csv-expedia --lote RUTA_AL_CSV --sitemap expedia-vce.json
PYTHONPATH=03_Agent python3 -m radar auditar-csv-expedia RUTA_AL_CSV expedia-vce.json \
  --pendientes expedia-vce-pendientes.json
```

Radar conserva las filas recibidas y coteja cada URL y sus filtros con el sitemap. Si falta una búsqueda, su precio es ilegible o el CSV no confirma los filtros, el cotejo devuelve estado incompleto (código 3). El sitemap de pendientes conserva las mismas horas y selectores. Una búsqueda sin filas queda pendiente hasta que haya evidencia de su resultado. El resultado del listado se mantiene como observación hasta verificar las condiciones comerciales de la tarifa.

Para comparar cambios de vehículo, añade `--todos-los-tramos`. Radar genera cada par de recogida y devolución entre el inicio y fin indicados, a la misma hora local. El mismo comando admite `--carpeta-csv` y `--exigir-cobertura` para verificar el rango completo sin volver a consultar el sitio.
