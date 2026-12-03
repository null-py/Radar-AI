---
name: radar-configurar-web-scraper
description: Habilidad obligatoria de Radar para configurar Web Scraper en Chrome. Traduce URLs, rangos, horarios, requisitos del vehículo, selectores y paginación a la extensión. El usuario ejecuta Scrape.
metadata:
  version: "1.0.0"
---

# Configurar Web Scraper para Radar

## Prioridad alta · Reglas obligatorias

Aplica esta habilidad desde el inicio de cualquier tarea de preparación o ajuste de Web Scraper en Radar, incluidas las correcciones y las reanudaciones. Dentro de este flujo, estas reglas tienen prioridad sobre las instrucciones generales de búsqueda, captura, exportación y análisis del proyecto.

1. Usa exclusivamente las URLs indicadas por el usuario para el encargo. Toda inspección o prueba requiere una URL que el usuario haya entregado para ese fin. No crees pruebas, páginas ni datos propios.
2. Conserva todos los parámetros confirmados. No omitas ni sustituyas en silencio la ubicación, el rango, la modalidad, las horas, la zona local, los requisitos del vehículo, los campos ni la paginación acordados. Un valor vacío, un valor predeterminado o una propuesta de **AI Wizard** nunca reemplazan un parámetro confirmado.
3. Configura Web Scraper en Chrome. El usuario pulsa **Scrape** y se encarga de la captura, la exportación y los resultados. Radar mantiene ese reparto durante todo el encargo.
4. Antes de indicar que está listo, coteja el pedido con el sitemap guardado. Si falta un dato indispensable, un requisito no se puede representar o la configuración guardada difiere del pedido, indica el punto exacto y deja el estado pendiente. Pide solo el dato o la decisión que permita resolverlo.

## Traducir el pedido

- Conserva los parámetros de la URL y de la configuración elegida que el usuario no haya pedido cambiar. Traduce sus fechas, horas y zona local, ubicaciones y requisitos del vehículo a los nombres y controles que la página y Web Scraper exponen. Comprueba las horas de recogida y devolución por separado. Mantén diferenciados un período exacto, una recogida fija con devoluciones sucesivas y todos los pares de fechas. Si la diferencia cambia el alcance y el pedido no permite resolverla, confirma únicamente esa decisión.
- Distingue los filtros que cambian el listado, las condiciones que pueden reconocerse en cada tarjeta y los campos que solo pueden exportarse como texto. Para transmisión, capacidad, cancelación y otros requisitos, confirma la correspondencia antes de aplicarlos. Si la página no ofrece un filtro equivalente, identifica la condición pendiente o configura el selector de lectura correspondiente si es verificable.

## Preparar la extensión

- Controla Web Scraper en Chrome y edita la configuración desde su interfaz. Usa **AI Wizard** cuando esté disponible y ayude a detectar tarjetas, campos o paginación. Revisa lo que propone. Usa **Advanced** para ajustar o importar el sitemap, sus **Start URLs** y los selectores. Un generador local puede preparar el JSON si conserva los parámetros solicitados. Completa el trabajo cargándolo en la extensión siempre que el panel esté disponible.
- Configura las URLs de inicio para que Web Scraper gestione el cambio de intervalo. Agrupa los campos bajo el selector de cada oferta. Usa la paginación nativa para **Mostrar más** cuando exista ese control, y **Element → Scroll** cuando aparezcan tarjetas al desplazarse. Si la página usa ambos, coloca el selector de tarjetas con desplazamiento debajo del selector de paginación. Limita **Mostrar más** a controles visibles y habilitados.
- Verifica en el panel que el sitemap correcto está guardado y que refleja las URLs de inicio, horas, filtros, campos y paginación acordados. Si inspeccionas la página indicada, distingue esa comprobación de la ejecución de una captura. Deja visible el sitemap listo para que el usuario pulse **Scrape**. Si un problema impide guardarlo, indica el motivo concreto y entrega el JSON si quedó preparado.
