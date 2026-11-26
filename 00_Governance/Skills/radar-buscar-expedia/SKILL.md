---
name: radar-buscar-expedia
description: Prepara, ejecuta o verifica búsquedas de autos de alquiler en Expedia para Radar AI. Úsala para repetir el flujo demostrado en VCE o aplicar los mismos criterios a otro itinerario.
metadata:
  version: "1.1.0"
---

# Buscar autos en Expedia con Radar

Trabaja desde la raíz del proyecto Radar-AGENT. Lee `AGENTS.md`, `02_Project_Definition/Contrato_v2.md` y `00_Governance/Skills/expedia-adapter/SKILL.md`.

1. Prepara una solicitud v2 a partir de `03_Agent/fixtures/expedia-solicitud.json`. Usa los lugares de recogida y devolución, sus fechas y horas locales con zona IANA, la moneda, el país del punto de venta y la edad del conductor si se conoce. Conserva todas las categorías y todos los proveedores. Exige transmisión automática, disponibilidad, cancelación gratuita y pago al recoger sin prepago obligatorio.
2. Valida con `PYTHONPATH=03_Agent python3 -m radar validar SOLICITUD.json`. Para una consulta real usa `PYTHONPATH=03_Agent python3 -m radar buscar-expedia SOLICITUD.json` con Rapid autorizado y el país de venta confirmado. Con edad desconocida, aplica la regla de precio provisional del contrato. Si el usuario proporciona una captura legítima, usa el modo `reviewed_capture` y ejecuta `PYTHONPATH=03_Agent python3 -m radar verificar SOLICITUD.json CAPTURA.json` después de la revisión independiente. El usuario puede navegar manualmente en Expedia. Radar usa las vías de lectura anteriores y no automatiza su interfaz pública.
3. Comprueba cada tarifa con evidencia específica. Si se solicita el filtro de 2 a 5 pasajeros, comprueba la capacidad con evidencia del vehículo asociado y señala cuáles siguen pendientes de esa comprobación. El contrato v2 carece de un campo de capacidad. En una revisión manual puede usarse «Mostrar más autos» para ampliar la captura. Registra cuánto se revisó y si quedaron resultados sin recorrer.
4. Ordena las tarifas verificadas por precio total ascendente y aplica la preferencia de proveedor al desempatar. Informa el precio y la moneda, la fecha límite de cancelación, el pago al recoger, las restricciones complementarias, las fuentes y el alcance real. Detén la ejecución y conserva el registro si surge un incidente.

Con la extensión local, importa el texto copiado manualmente de la búsqueda y del detalle de cada tarifa. Sigue `07_Chrome_Extension/README.md` y conserva por tarifa el texto, el precio total y moneda, horarios y sucursales, disponibilidad, cancelación con fecha límite, modalidad de pago, capacidad, transmisión, restricciones, depósito, cargos, seguro, franquicia, combustible, kilometraje y equipaje cuando aparezcan. Usa una línea `---` entre tarifas. Mantén las capturas como observaciones hasta completar la revisión independiente exigida por el contrato. Para calcular y comparar períodos usa la habilidad `radar-calcular-alquiler`.

La demostración fue una búsqueda de un solo período, con recogida y devolución en Venecia Marco Polo (VCE), del 20 al 23 de diciembre de 2026 a las 12:30 hora de Italia. El usuario aplicó «Automático» y «2-5 pasajeros» y amplió la lista dos veces. Usa esos datos como ejemplo y toma las fechas, las horas y la capacidad de cada solicitud. Si se comparan duraciones, aplica `02_Project_Definition/TEST-OPT-001.md` con su propio itinerario y sus criterios de ejecución real.
