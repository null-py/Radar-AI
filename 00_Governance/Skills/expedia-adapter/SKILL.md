---
name: expedia-adapter
description: Consulta la disponibilidad y el detalle de tarifas de alquiler mediante el acceso autorizado a Expedia Rapid.
metadata:
  version: "1.0.0"
---

# Adaptador Expedia

Activa esta skill al recibir una búsqueda Expedia v2. Usa la solicitud validada, el perfil de socio y el token de corta duración disponible para `radar buscar-expedia`. Devuelve una captura normalizada, alcance y códigos de incidencia. Comprueba parámetros de ambas sucursales, horarios y moneda. Entrega cada tarifa al motor de verificación para confirmar condiciones y ordenar precios.

- Lee [preparación](search-builder.md) para convertir el itinerario.
- Lee [navegación](navigation-rules.md) para determinar qué operaciones puede usar Radar.
- Lee [resultados](result-extraction.md) y [detalle](offer-detail-extraction.md) para identificar la tarifa y sus condiciones.
- Lee [fallos](failure-handling.md) y [evidencias](evidence-mapping.md) si el lote está incompleto o contiene señales contradictorias.

Prueba una consulta sintética completa y otra con un enlace externo, una tarifa caducada y pérdida de conexión. La prueba autenticada se ejecuta exclusivamente con acceso aprobado.
