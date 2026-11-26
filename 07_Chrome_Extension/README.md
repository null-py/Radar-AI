# Instalar y conectar Radar AI para Chrome

Radar lee los campos visibles de una ficha pública de FuelEconomy.gov o las tarjetas de alquiler ficticias de la demo local. La captura se inicia desde el icono de Radar y se guarda en FastAPI en el mismo equipo.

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

## 3. Capturar dos fichas públicas

1. Abre [Toyota Corolla 2025](https://www.fueleconomy.gov/feg/noframes/48494.shtml) directamente en Chrome. Con esa pestaña activa, pulsa el icono de Radar AI y después **Enviar página**. Debe aparecer **Captura recibida**.
2. Repite con [Toyota Corolla FX 2025](https://www.fueleconomy.gov/feg/noframes/48496.shtml). El panel debe indicar **2 fichas públicas**.
3. Pulsa **Finalizar recopilación y analizar**. En estas fichas, el resultado esperado es 34 MPG combinados para ambos vehículos. El informe muestra las especificaciones que Radar pudo leer. Pulsa **Nueva sesión** para empezar otra recopilación.

Las fichas de FuelEconomy.gov contienen especificaciones técnicas. Para ensayar la comparación de **precios de alquiler** usa la [demo local](http://127.0.0.1:8766/radar-demo), envía los períodos de 10, 21 y 31 días y pulsa **Finalizar recopilación y analizar**. Sus importes ficticios comparables son USD 90, USD 95 y USD 160. La integración con Expedia queda pendiente de autorización.

## Si la conexión falla

| Lo que ves | Qué comprobar |
| --- | --- |
| **Sin conexión** | Abre la comprobación de FastAPI. Si falla, revisa que Uvicorn siga abierto y escuche en `127.0.0.1:8766`. Vuelve a abrir el panel después. |
| Error al cargar la extensión | Selecciona la carpeta que contiene `manifest.json`. Para una actualización, recarga Radar desde `chrome://extensions`. |
| Se solicita una ficha pública o la demo | Abre uno de los enlaces admitidos en Google Chrome y abre el panel desde el icono con esa ficha activa. |
| **Enviar página** desactivado tras el análisis | Pulsa **Nueva sesión**. |

FastAPI conserva las sesiones en `04_Logs/AGENT_Radar/extension-local.sqlite3`. El navegador envía a ese servicio local los campos visibles, su URL de origen y la hora de captura. Reenviar la misma ficha agrega una captura y mantiene el recuento de fichas únicas.

## Importar una búsqueda de Expedia

Abre Expedia y consulta manualmente los resultados y el detalle de cada tarifa. Copia el texto visible. En el panel de Radar, abre **Importar texto de Expedia**. Pega los datos de una búsqueda en el primer cuadro y el texto de sus tarifas en el segundo. Separa cada tarifa con una línea `---`. Si Expedia carga más resultados, puedes copiarlos y guardar otra captura de la misma búsqueda.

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
