"""Compute price changes and marginal costs only for equivalent observations."""

from collections import defaultdict
from decimal import Decimal

TERMS = ("arrendadora", "categoria", "vehiculo", "transmision", "plazas", "sucursal_recogida",
         "sucursal_devolucion", "moneda", "impuestos", "cargos", "pago", "cancelacion",
         "kilometraje", "combustible", "proteccion", "tarifa_id")


def _key(offer, marginal=False):
    fields = (*TERMS, "busqueda_id", "recogida", "devolucion", "cancelacion_limite")
    if marginal:
        # Match the same rate and search settings, with the same return hour.
        fields = (*TERMS, "busqueda_sin_devolucion_id", "recogida", "hora_devolucion", "anticipo_cancelacion")
    values = [offer.get(field) for field in fields]
    return (tuple(value.strip().casefold() if isinstance(value, str) else value for value in values)
            if all(value is not None and value != "" for value in values) else None)


def _ref(offer):
    return {key: offer[key] for key in ("captura_id", "archivo", "fila", "capturado_en")}


def price_history(offers):
    temporal, durations = defaultdict(list), defaultdict(list)
    pending = []
    for row in offers:
        key = _key(row)
        if not key or row["total"] is None or not row["capturado_en"]:
            pending.append({**_ref(row), "estado": "parcial",
                            "faltan": [f for f in (*TERMS, "busqueda_id", "recogida", "devolucion",
                                                   "cancelacion_limite", "total", "capturado_en")
                                       if row.get(f) in (None, "")]})
            continue
        temporal[key].append(row)
        duration_key = _key(row, marginal=True)
        if duration_key:
            durations[(row["capturado_en"], duration_key)].append(row)

    def unambiguous(rows, dimension):
        groups = defaultdict(list)
        for row in rows:
            groups[row[dimension]].append(row)
        result = []
        for key, group in sorted(groups.items()):
            if len({Decimal(r["total"]) for r in group}) == 1 and (
                    dimension != "capturado_en" or len({r["captura_id"] for r in group}) == 1):
                result.append((key, group[0]))
            else:
                pending.extend({**_ref(row), "estado": "ambiguo", "faltan": [],
                                "motivo": "observaciones_simultaneas_no_univocas"} for row in group)
                result.append((key, None))
        return result

    changes, marginal = [], []
    for rows in temporal.values():
        if len({row["captura_id"] for row in rows}) < 2:
            pending.extend({**_ref(row), "estado": "sin_par_equivalente", "faltan": []} for row in rows)
        ordered = unambiguous(rows, "capturado_en")
        for (_, before), (_, after) in zip(ordered, ordered[1:]):
            if before is None or after is None or before["captura_id"] == after["captura_id"]:
                continue
            previous, current = Decimal(before["total"]), Decimal(after["total"])
            delta = current - previous
            changes.append({"estado": "equivalente_observado", "anterior": _ref(before), "nuevo": _ref(after),
                            "moneda": after["moneda"], "total_anterior": str(previous), "total_nuevo": str(current),
                            "diferencia": str(delta), "ahorro_observado": str(-delta) if delta < 0 else "0",
                            "variacion_pct": str((delta * 100 / previous).quantize(Decimal("0.01"))) if previous else None,
                            "disponibilidad_anterior": before.get("disponibilidad"),
                            "disponibilidad_nueva": after.get("disponibilidad"),
                            "disponibilidad_estado": "no_verificado"})
    for rows in durations.values():
        ordered = unambiguous([{**row, "dias": Decimal(row["dias"])} for row in rows], "dias")
        for (short, before), (long, after) in zip(ordered, ordered[1:]):
            if before is not None and after is not None:
                delta = Decimal(after["total"]) - Decimal(before["total"])
                marginal.append({"estado": "equivalente_observado", "anterior": _ref(before), "nuevo": _ref(after),
                                 "moneda": after["moneda"], "dias_adicionales": str(long - short),
                                 "costo_marginal_diario": str((delta / (long - short)).quantize(Decimal("0.01")))})
    return {"variaciones": changes, "marginales": marginal, "pendientes": pending,
            "grupos_equivalentes": sum(len({r["captura_id"] for r in rows}) > 1 for rows in temporal.values()),
            "estado": "observado" if changes or marginal else "sin_comparacion_equivalente"}
