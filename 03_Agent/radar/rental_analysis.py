"""Run and archive deterministic analysis without changing the source CSVs."""

import csv
import hashlib
import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
from zoneinfo import ZoneInfo

from .evidence import MAX_AGE
from .itinerary_discovery import discover_routes
from .itinerary_optimizer import daily_intervals, optimize_itinerary
from .itinerary_report import render_itinerary
from .model import instant
from .rental_evidence import AUTO, FREE, PICKUP, normalize_capture
from .rental_price_history import price_history
from .rental_replacement import evaluate_replacement


def _json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")


def _csv(path, rows):
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields or ["estado"])
        writer.writeheader()
        for row in rows:
            writer.writerow({key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list, tuple))
                             else value for key, value in row.items()})


def _trip_rows(rows, trip):
    start, end = (instant(trip[key]) for key in ("start", "end"))
    return [row for row in rows
            if start <= instant(row["recogida"]) < instant(row["devolucion"]) <= end
            and (row["sucursal_recogida"] or row["lugar_recogida"]) == trip["pickup"]
            and (row["sucursal_devolucion"] or row["lugar_devolucion"]) == trip["dropoff"]]


def _analysis_result(plan, rows, validations, replacements, history, executed_at):
    trip = plan["trip"]
    scoped = _trip_rows(rows, trip)
    matches = [row for row in scoped if row["total"] is not None and row["arrendadora"]
               and row["plazas"] is not None and trip.get("min_seats", 2) <= row["plazas"] <= trip.get("max_seats", 5)
               and (row["transmision"] or "").casefold() in AUTO
               and (row["cancelacion"] or "").casefold() in FREE
               and (row["pago"] or "").casefold() in PICKUP]
    def observation(row):
        return {
            "id": f'{row["captura_id"]}:{row["fila"]}', "start": row["recogida"], "end": row["devolucion"],
            "pickup": trip["pickup"], "dropoff": trip["dropoff"], "total": row["total"],
            "provider": row["arrendadora"], "vehicle_name": row["vehiculo"], "source": row["archivo"],
            "source_row": row["fila"], "currency_pending": row["moneda"] is None,
        }

    observations = [observation(row) for row in matches if row["moneda"] == trip["currency"]]
    result = optimize_itinerary(plan, observations, include_candidates=True)
    groups = defaultdict(list)
    for row in matches:
        unit = row["moneda"] or row["simbolo"]
        if unit in (trip["currency"], "$"):
            groups[row["captura_id"], unit].append(observation(row))
    observed_comparisons = []
    for (capture, unit), quotes in sorted(groups.items()):
        discovery = discover_routes(trip, quotes, {}, False, by_segment_count=True)
        routes = discovery["observed_by_segment_count"]
        baseline = discovery["observed_continuous"]
        if baseline:
            base_cost = Decimal(baseline["observed_subtotal"])
            for route in routes:
                delta = base_cost - Decimal(route["observed_subtotal"])
                route["diferencia_frente_a_continuo"] = str(delta)
                route["diferencia_pct"] = str((100 * delta / base_cost).quantize(Decimal("0.01"))) if base_cost else None
        if routes:
            observed_comparisons.append({"captura_id": capture, "unidad": unit, "rutas": routes})
    direct = [row for row in matches if (instant(row["recogida"]), instant(row["devolucion"])) ==
              (instant(trip["start"]), instant(trip["end"]))]
    leaders = {}
    for row in sorted(direct, key=lambda row: (Decimal(row["total"]), row["captura_id"], row["fila"])):
        unit = row["moneda"] or row["simbolo"]
        # An unqualified symbol is comparable only as a displayed amount within one capture.
        key = (unit, None if row["moneda"] else row["captura_id"])
        leaders.setdefault(key, {key: row[key] for key in (
            "archivo", "fila", "arrendadora", "vehiculo", "total", "moneda", "simbolo", "dias",
            "promedio_diario", "capturado_en", "cancelacion", "pago", "evidencia_total")})
    periods = {(row["recogida"], row["devolucion"]) for row in scoped}
    zones = {row["zona_horaria"] for row in scoped}
    coverage = None
    if len(zones) == 1:
        try:
            expected = set(daily_intervals(trip, ZoneInfo(next(iter(zones)))))
        except ValueError:
            pass  # Irregular schedules do not define a daily search grid.
        else:
            coverage = {"previstos": len(expected), "observados": len(expected & periods),
                        "faltantes": sorted(expected - periods)}
    pending = set()
    if any(not row["moneda"] for row in matches):
        pending.add("moneda_sin_confirmar")
    if any(not row["capturado_en"] for row in matches):
        pending.add("hora_de_captura_sin_confirmar")
    if any(not row["cancelacion_limite"] for row in matches):
        pending.add("plazo_cancelacion_sin_confirmar")
    if matches and not result["single_vehicle"]:
        pending.add("disponibilidad_y_cargos_sin_verificar")
    if not result["balanced_split"]:
        found = result["discovery"]["split_status"] == "encontrada"
        result["decision"] = "evaluar" if found else "sin_datos_suficientes"
        if found:
            result.update(reason="ruta_observada_sin_verificar",
                          explanation="Hay una combinación observada. Faltan validaciones para demostrar el ahorro.")
        elif result["single_vehicle"]:
            result.update(reason="sin_comparacion_de_rutas",
                          explanation="Hay un alquiler continuo verificado. Faltan alternativas verificadas para compararlo.")
    if not result["single_vehicle"]:
        pending.add("tarifa_continua_sin_verificar")
    if not result["balanced_split"]:
        pending.add("ruta_por_tramos_sin_verificar")
        if len(periods) <= 1:
            pending.add("cotizaciones_para_tramos")
    return result, {
        "ejecutado_en": executed_at, "parametros": trip, "fuentes": validations, "periodos_observados": sorted(periods),
        "cobertura_de_tramos": coverage,
        "ofertas_normalizadas": len(rows), "ofertas_con_condiciones_visibles": len(matches),
        "comparaciones_observadas": observed_comparisons,
        "mejores_continuas_observadas": list(leaders.values()), "cambios_de_precio": history["variaciones"],
        "costos_marginales": history["marginales"], "sustituciones": replacements,
        "sustituciones_estado": "evaluadas" if replacements else "sin_reservas_para_evaluar",
        "pendientes": sorted(pending),
    }


def _render_report(result, routes):
    lines = [render_itinerary(routes), "## Evidencia de los CSV", "",
             f"{result['ofertas_normalizadas']} ofertas normalizadas. "
             f"{result['ofertas_con_condiciones_visibles']} coinciden con las condiciones visibles de búsqueda.", ""]
    coverage = result["cobertura_de_tramos"]
    if coverage:
        lines.extend([f"Se observaron {coverage['observados']} de {coverage['previstos']} intervalos posibles.", ""])
    if result["mejores_continuas_observadas"]:
        lines.extend(["### Tarifas continuas observadas", ""])
        for row in result["mejores_continuas_observadas"]:
            unit = row["moneda"] or row["simbolo"]
            suffix = "" if row["moneda"] else " · moneda por confirmar"
            lines.append(f"- {row['arrendadora']} · {row['vehiculo'] or 'Modelo sin identificar'} · "
                         f"{unit} {row['total']} en {row['dias']} días · "
                         f"{unit} {row['promedio_diario']} por día{suffix} · fila {row['fila']}.")
    for comparison in result["comparaciones_observadas"]:
        unit = comparison["unidad"]
        lines.extend(["", "### Mínimo observado por número de alquileres", "",
                      f"Captura `{comparison['captura_id'][:16]}` · unidad {unit}.",
                      "Los subtotales suman los precios anunciados de los alquileres. "
                      "Las fechas son contiguas y los costos y la logística de los traspasos requieren verificación.", "",
                      "| Alquileres | Subtotal | Ahorro frente al continuo | Tramos en hora local |",
                      "| ---: | ---: | ---: | --- |"])
        for route in comparison["rutas"]:
            segments = route["segments"]
            details = []
            for segment in segments:
                name = escape(" ".join(filter(None, (segment["provider"], segment["vehicle_name"])))).replace("|", "&#124;")
                start, end = (instant(segment[key]).strftime("%d/%m %H:%M") for key in ("start", "end"))
                details.append(f"{start} a {end} · {name} · {unit}{segment['total']} · fila {segment['source_row']}")
            delta = route.get("diferencia_frente_a_continuo")
            saving = f"{'−' if Decimal(delta) < 0 else ''}{unit}{abs(Decimal(delta))}" if delta is not None else "Pendiente"
            lines.append(f"| {len(segments)} | {unit}{route['observed_subtotal']} | {saving} | "
                         + "<br>".join(details) + " |")
    lines.extend(["", f"Variaciones equivalentes calculadas · {len(result['cambios_de_precio'])}",
                  f"Costos marginales calculados · {len(result['costos_marginales'])}",
                  f"Sustituciones evaluadas · {len(result['sustituciones'])}", ""])
    if result["pendientes"]:
        labels = {
            "cotizaciones_para_tramos": "Cotizaciones de los tramos intermedios.",
            "disponibilidad_y_cargos_sin_verificar": "Disponibilidad y cargos obligatorios.",
            "hora_de_captura_sin_confirmar": "Fecha y hora exactas de captura.",
            "moneda_sin_confirmar": "Código de moneda de las tarifas anunciadas con $.",
            "plazo_cancelacion_sin_confirmar": "Plazo de cancelación de la tarifa.",
            "ruta_por_tramos_sin_verificar": "Ruta por tramos y sus traspasos.",
            "tarifa_continua_sin_verificar": "Verificación de la tarifa continua.",
        }
        lines.extend(["### Pendiente de verificar", "", *(f"- {labels[key]}" for key in result["pendientes"]), ""])
    return "\n".join(lines)


def run_csv_analysis(paths, plan, destination, *, zone=None, now=None):
    execution = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    as_of = instant(plan["trip"]["as_of"])
    destination.mkdir(parents=True, exist_ok=True)
    identifier = f"{execution:%Y%m%dT%H%M%S}-{uuid4().hex[:8]}"
    target = destination / identifier
    with TemporaryDirectory(dir=destination, prefix=".analisis-") as temporary:
        stage = Path(temporary) / identifier
        raw_dir, normalized, history_dir, cancellation, optimization, reports = [
            stage / name for name in ("01_RAW", "02_NORMALIZED", "03_PRICE_HISTORY", "04_CANCELLATION",
                                      "05_OPTIMIZATION", "06_REPORTS")]
        for folder in (raw_dir, normalized, history_dir, cancellation, optimization, reports):
            folder.mkdir(parents=True)
        rows, validations, seen = [], [], set()
        for path in paths:
            content = path.read_bytes()
            digest = hashlib.sha256(content).hexdigest()
            if digest in seen:
                validations.append({"archivo": str(path), "sha256": digest, "estado": "archivo_duplicado"})
                continue
            seen.add(digest)
            archive = raw_dir / f"{digest[:16]}-{path.name}"
            archive.write_bytes(content)
            captured = plan.get("capturas", {}).get(digest)
            offers, validation = normalize_capture(content, source=str(path), captured_at=captured, zone=zone)
            for offer in offers:
                timestamp = offer["capturado_en"]
                offer["estados"]["vigencia"] = ("no_verificado" if not timestamp else
                    "contradictorio" if instant(timestamp) > as_of else
                    "caducado" if as_of - instant(timestamp) > timedelta(seconds=MAX_AGE) else "observado")
            rows.extend(offers)
            validations.append({**validation, "original_archivado": str(archive.relative_to(stage))})
        history = price_history(rows)
        replacements = [evaluate_replacement(item, as_of) for item in plan.get("sustituciones", [])]
        routes, result = _analysis_result(plan, rows, validations, replacements, history, execution.isoformat())
        eligible_ids = set(routes.pop("eligible_offer_ids"))
        transitions = routes.pop("eligible_transitions")
        candidates = routes.pop("route_candidates")
        _json(stage / "parametros.json", plan)
        _csv(normalized / "ofertas_normalizadas.csv", rows)
        _json(normalized / "validacion_datos.json", validations)
        _csv(history_dir / "variaciones.csv", history["variaciones"])
        _csv(history_dir / "historial_precios.csv", [
            {key: row[key] for key in ("captura_id", "archivo", "fila", "capturado_en", "busqueda_id",
                                       "tarifa_id", "moneda", "simbolo", "total", "promedio_diario")} for row in rows
        ])
        _json(history_dir / "comparacion.json", history)
        _json(cancellation / "analisis_sustituciones.json", replacements)
        _csv(optimization / "ofertas_elegibles.csv", [row for row in plan.get("offers", []) if row["id"] in eligible_ids])
        _csv(optimization / "transiciones.csv", transitions)
        _json(optimization / "rutas_candidatas.json", candidates)
        _json(optimization / "mejor_ruta.json", routes)
        _json(reports / "informe_final.json", {**result, "optimizacion": routes})
        (reports / "informe_final.md").write_text(_render_report(result, routes), encoding="utf-8")
        stage.rename(target)
    return target, {**result, "optimizacion": routes}
