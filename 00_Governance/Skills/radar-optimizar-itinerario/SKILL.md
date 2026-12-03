---
name: radar-optimizar-itinerario
description: Ejecuta el motor matemático de Radar sobre cotizaciones de alquiler para cubrir un viaje completo. Úsala al comparar una reserva continua con rutas de varios vehículos, auditar subtotales observados o demostrar ahorro con cargos y traspasos verificados.
metadata:
  version: "1.0.0"
---

# Optimizar itinerarios de alquiler

## Ejecutar y verificar

1. Define `trip.start`, `trip.end` y `trip.as_of` con instantes ISO 8601, además de `trip.pickup`, `trip.dropoff` y `trip.currency`. Conserva las horas locales, filtros y requisitos del viaje. El rango predeterminado de capacidad es de 2 a 5 plazas.
2. Desde la raíz, ejecuta `PYTHONPATH=03_Agent python3 -m radar analizar-csv-alquiler CAPTURA.csv --plan PLAN.json --zona-horaria ZONA_IANA`. Usa como referencia de estructura [el plan sintético](../../../03_Agent/fixtures/itinerario-sintetico.json). El plan aporta en `offers` y `transitions` únicamente evidencia revisada. Para capturas observadas basta `trip`. La evidencia de fecha de captura puede venir de una columna explícita o del mapa `capturas` indexado por SHA-256.
3. Lee `06_REPORTS/informe_final.json` o `informe_final.md` de la ejecución. Coteja los intervalos del CSV con el plan y revisa las filas de los tramos ganadores en el original archivado. Para una cuadrícula diaria con `n` días y la misma hora local, el número previsto es `n(n+1)/2`. Los intervalos sin filas quedan pendientes. Comprueba el total anunciado de cada alquiler y la continuidad de extremo a extremo.
4. Compara la mejor continua y la mejor ruta con cambios, y muestra los mínimos por número de alquileres de cada captura. Informa proveedor, modelo anunciado, fechas y horas, filas fuente, precios por tramo, cambios, tiempo y cargos de traspaso, además de cobertura y pendientes. Distingue el resultado observado de la decisión verificada. El símbolo `$` permite ordenar subtotales dentro de una misma captura y deja el código monetario pendiente. La disponibilidad, los cargos y los traspasos requieren evidencia de oferta.

## Ecuaciones del motor

Usa `Decimal` para importes y compara instantes en UTC. Cada oferta `i` es un intervalo `[s_i,e_i)`, con precio total publicado `p_i`, extras obligatorios verificados `x_i` y costo verificado `c_i=p_i+x_i`.

- Duración de la oferta en días de 24 horas: `d_i=(UTC(e_i)-UTC(s_i)).total_seconds()/86400`.
- Precio diario de la oferta: `p_i/d_i`. Costo diario verificado de la ruta: `C(R)/d_viaje`.
- Adyacencia observada en CSV: `e_i=s_j`. Para el subtotal observado, conserva la tarifa más barata por intervalo y ubicaciones dentro de la captura y unidad comparables. La coincidencia horaria aporta cobertura temporal.
- Transición verificada: `s_i<s_j<=e_i<e_j`, evidencia de viabilidad, costo `g_ij` y minutos `m_ij`. El traspaso debe satisfacer `60*m_ij<=UTC(e_i)-UTC(s_j)` en segundos. Sucursales distintas requieren minutos positivos. El solapamiento requiere un traspaso revisado.
- Recurrencia observada: `D_1(j)=p_j` para ofertas que empiezan en el origen del viaje. `D_k(j)=p_j+min(D_(k-1)(i))` entre predecesores admisibles. Los estados inalcanzables cuestan infinito. El mínimo de cada `k` termina exactamente en el destino y fin del viaje. El mínimo global prioriza subtotal, después cantidad de alquileres e identificadores para desempatar.
- Recurrencia verificada: `V(j)=min(V(i)+g_ij+c_j)` entre traspasos admisibles, con `V(j)=c_j` como opción inicial si `j` empieza en el origen del viaje. El motor conserva alternativas por costo y preferencia hasta decidir. El costo completo es `C(R)=Σ_i c_i+Σ_(i,j) g_ij`. Cambios `=k-1`. Tiempo total de traspaso `=Σ_(i,j)m_ij`. Depósito y franquicia se reportan por separado.
- Sea `B` el costo de la mejor reserva continua y `S` el costo de la ruta por tramos. Ahorro `A=B-S`; porcentaje `100*A/B` si `B>0`. Al usar importes observados, ambas magnitudes son diferencias de subtotales. El umbral verificado es `U=max(minimum_savings, B*minimum_savings_percent/100)`, con valores predeterminados de 20 y 10 %. Entre rutas que satisfacen `S<B`, `A>=U` y `S<=S_mínimo+savings_tolerance`, se priorizan menos minutos, menos cambios y menor costo, en ese orden. La tolerancia predeterminada es 5 unidades. La comodidad se mide en minutos y cantidad de cambios.
- Comparación equivalente entre capturas: `Δp=p_nuevo-p_anterior`, `Δ%=100*Δp/p_anterior` si el precio anterior es positivo. Costo marginal de duración: `(p_largo-p_corto)/(d_largo-d_corto)` para dos duraciones consecutivas comparables y `d_largo>d_corto`. Conserva el signo. Sigue [la skill de tarifas](../radar-calcular-alquiler/SKILL.md) para revisar equivalencia y presentar rankings de duración.
- Sustitución de reserva: `A_sust=p_actual-p_nuevo-c_retenido-c_adicional`. El retenido es cero con cancelación gratuita vigente, la penalización confirmada en otros casos de cancelación, o el costo retenido confirmado si el alquiler ya empezó. Si hubo prepago, exige evidencia del reembolso y coteja `0<=reembolso<=prepago` y `prepago-reembolso<=c_retenido`.

## Código y comprobación

- Normalización y procedencia en `rental_evidence.py`. Equivalencia y variaciones en `rental_price_history.py`. Sustituciones en `rental_replacement.py`.
- Programación dinámica observada en `itinerary_discovery.py`, verificada en `itinerary_optimizer.py` y archivo reproducible en `rental_analysis.py`.
- Ejecuta `PYTHONPATH=03_Agent python3 -m unittest discover -s 03_Agent/tests` después de cambiar el cálculo. Comprueba al menos un caso en que dividir ahorra, uno sin cobertura o con traspaso incompatible y uno donde la reserva continua gana.
