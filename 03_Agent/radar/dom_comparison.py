"""Normalize local DOM samples and compare observed prices without attesting rates."""

import re
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from zoneinfo import ZoneInfoNotFoundError

from .input import PREFERRED
from .providers.expedia_rapid.mapper import local_time
from .ranking import priority

SEARCH_FIELDS = {
    "pickup": ("Recogida",), "dropoff": ("Devolución",),
    "pickup_location": ("Lugar de recogida",), "dropoff_location": ("Lugar de devolución",),
    "currency": ("Moneda",), "duration": ("Duración",),
    "driver_age": ("Edad del conductor",), "point_of_sale": ("País del punto de venta",),
}
OFFER_FIELDS = {
    "provider": ("Proveedor",), "vehicle": ("Vehículo",), "category": ("Categoría",),
    "transmission": ("Transmisión",), "capacity": ("Capacidad", "Pasajeros"), "luggage": ("Equipaje",),
    "air_conditioning": ("Aire acondicionado",), "features": ("Características",),
    "total": ("Precio total",), "daily_displayed": ("Precio diario",),
    "currency": ("Moneda",), "taxes": ("Impuestos",), "fees": ("Cargos",),
    **{key: labels for key, labels in SEARCH_FIELDS.items() if key != "currency"},
    "cancellation": ("Cancelación",), "payment": ("Pago",), "availability": ("Disponibilidad",),
    "deposit": ("Depósito",), "mileage": ("Kilometraje",), "fuel": ("Combustible",),
    "rate_type": ("Tipo de tarifa",), "restrictions": ("Restricciones",), "tags": ("Etiquetas",),
    "insurance": ("Seguro", "Cobertura"), "deductible": ("Franquicia",),
    "age_eligibility": ("Elegibilidad de edad",), "payment_card": ("Tarjeta requerida",),
    "pickup_hours": ("Horario de recogida",), "dropoff_hours": ("Horario de devolución",),
    "transfer": ("Traslado",), "mandatory_extras": ("Cargos obligatorios",),
}
MONEY = re.compile(r"(\d{1,9}(?:[.,]\d{1,2})?) ([A-Z]{3})")
CURRENCY = re.compile(r"[A-Z]{3}")
DAY = Decimal(86400)
CENT = Decimal("0.01")
COMPARABLE_EXTRAS = ("category", "capacity", "deposit", "mileage", "fuel", "insurance",
                     "deductible", "mandatory_extras", "restrictions")
OBSERVED_SOURCES = {"expedia-manual", "rental-screenshot"}
VISIBLE_LABELS = {
    "automático": ("Transmisión", "Automática"),
    "automática": ("Transmisión", "Automática"),
    "cancelación gratuita": ("Cancelación", "Gratuita"),
    "paga al recoger el auto": ("Pago", "Pago al recoger"),
    "paga hoy y ahorra": ("Pago", "Paga hoy y ahorra"),
    "kilometraje ilimitado": ("Kilometraje", "Ilimitado"),
    "impuestos y cargos incluidos": ("Impuestos", "Impuestos y cargos incluidos"),
}


def fields(text, definitions):
    rows = defaultdict(list)
    for line in text.splitlines():
        label, delimiter, value = line.partition(":")
        if delimiter:
            rows[label.strip().casefold()].append((value.strip(), line))
        else:
            visible = line.strip().casefold()
            known = VISIBLE_LABELS.get(visible)
            if known:
                name, found = known
                rows[name.casefold()].append((found, line))
            elif re.fullmatch(r"[0-9]{1,2} (pasajeros|plazas)", visible):
                rows["pasajeros"].append((visible.split()[0], line))
    return {key: field(key, [row for label in labels for row in rows[label.casefold()]])
            for key, labels in definitions.items()}


def field(key, rows):
    if not rows:
        return {"state": "no_encontrado", "value": None, "evidence": []}
    parsed = [parse_value(key, value) for value, _ in rows]
    values = {value for value in parsed if value is not None}
    if key == "cancellation" and any(value.casefold().startswith("gratuita hasta ") for value in values):
        values.discard("Gratuita")
    if key == "payment" and "Pago al recoger, sin prepago obligatorio" in values:
        values.discard("Pago al recoger")
    if len(values) > 1:
        state, value = "contradictorio", None
    elif len(values) == 1 and None not in parsed:
        state, value = "confirmado", next(iter(values))
    else:
        state, value = "ambiguo", None
    return {"state": state, "value": value, "evidence": [line for _, line in rows]}


def parse_value(key, value):
    if not value:
        return None
    if key in ("pickup", "dropoff"):
        try:
            instant = datetime.fromisoformat(value)
            return instant.isoformat() if instant.utcoffset() is not None else None
        except ValueError:
            return None
    if key in ("total", "daily_displayed"):
        match = MONEY.fullmatch(value)
        return f"{Decimal(match[1].replace(',', '.')):.2f} {match[2]}" if match else None
    if key in ("currency", "point_of_sale"):
        if key == "point_of_sale":
            return value if re.fullmatch(r"[A-Z]{2}", value) else None
        return value if CURRENCY.fullmatch(value) else None
    if key == "driver_age":
        return value if re.fullmatch(r"[0-9]{1,3}", value) and 1 <= int(value) <= 120 else None
    if key == "capacity":
        match = re.fullmatch(r"([0-9]{1,2})(?: (?:pasajeros|plazas))?", value.casefold())
        return match[1] if match else None
    if key == "cancellation" and value.casefold().startswith("gratuita hasta "):
        return value if parse_value("pickup", value.split(maxsplit=2)[-1]) else None
    return value


def signature(parts):
    return sha256("\0".join(parts).encode()).hexdigest()


def normalize(capture):
    search_text = capture["search_text"]
    search = fields(search_text, SEARCH_FIELDS)
    review = capture.get("review", {})
    if review:
        reviewed_search = {key: review[key] for key in ("currency", "pickup_location", "dropoff_location")
                           if review.get(key)}
        for key in ("pickup", "dropoff"):
            if review.get(key):
                try:
                    reviewed_search[key] = local_time(review[key], review.get("timezone"))
                except (ValueError, TypeError, ZoneInfoNotFoundError) as exc:
                    raise ValueError("Revisa la fecha, la hora y la zona del alquiler.") from exc
        search.update({key: field(key, [(value, value)]) for key, value in reviewed_search.items()})
    values = {key: record["value"] for key, record in search.items()}
    required = ("pickup", "dropoff", "pickup_location", "dropoff_location", "currency")
    context = [values[key] or "" for key in ("driver_age", "point_of_sale")] if capture["source"] in OBSERVED_SOURCES else []
    # Incomplete searches can be stored, but must never deduplicate across captures.
    complete = all(values[key] for key in required)
    search_key = signature([capture["source"], *(values[key] for key in required), *context]) if complete else capture["capture_id"]
    offers = []
    for text in capture["offers"]:
        offer = fields(text, OFFER_FIELDS)
        corrections = {key: review[key] for key in ("provider", "vehicle") if review.get(key)}
        if review.get("total") and values["currency"]:
            corrections["total"] = f'{review["total"]} {values["currency"]}'
        offer.update({key: field(key, [(value, value)]) for key, value in corrections.items()})
        identity = [search_key, text]
        if corrections:
            identity.extend(f"{key}={value}" for key, value in sorted(corrections.items()))
        offers.append({"id": signature(identity), "fields": offer, "visible_text": text})
    return {"search": search, "search_key": search_key, "offers": offers}


def normalize_vehicle(capture):
    raw = capture["vehicle"]
    fields_ = {key: field(key, [(value, value)] if value else []) for key, value in raw.items()}
    match = re.fullmatch(r"[0-9]{1,3}", raw["combined"])
    unit = raw["unit"]
    if match and unit in {"MPG", "MPGe"}:
        fields_["combined"]["value"] = int(match[0])
    elif raw["combined"]:
        fields_["combined"].update(state="ambiguo", value=None)
    return {"id": capture["source_url"].rsplit("/", 1)[1], "fields": fields_}


def build_analysis(captures):
    offers = {}
    vehicles = {}
    for capture in captures:
        if capture["source"] == "fuel-economy":
            record = capture["normalized"]
            vehicles[record["id"]] = {**record, "source_url": capture["source_url"],
                                      "captured_at": capture["captured_at"]}
            continue
        for offer in capture["normalized"]["offers"]:
            item = offers.setdefault(offer["id"], {
                **offer, "search": capture["normalized"]["search"], "capture_ids": [],
                "source": capture["source"], "source_url": capture["source_url"],
            })
            if capture["capture_id"] not in item["capture_ids"]:
                item["capture_ids"].append(capture["capture_id"])

    groups, pending = defaultdict(list), []
    for item in offers.values():
        result, key = comparison_row(item)
        if key is None:
            pending.append(result)
        else:
            groups[key].append(result)

    return {
        "scope": "Tarjetas únicas observadas en las capturas locales. Cobertura parcial.",
        "groups": [rankings(rows) for rows in groups.values()],
        "pending": pending,
        "unique_offers": len(offers),
        "vehicles": list(vehicles.values()),
    }


def comparison_row(item):
    fields_ = item["fields"]
    details = {key: record["value"] for key, record in fields_.items()}
    search = {key: record["value"] for key, record in item["search"].items()}
    row = {**item, "provider": details["provider"], "vehicle": details["vehicle"]}
    conditions = ("transmission", "cancellation", "payment", "availability")
    reasons = [key for key in ("provider", "vehicle", "total", *conditions) if not details[key]]
    expected = {
        "transmission": "automática",
        "payment": "pago al recoger, sin prepago obligatorio",
        "availability": "disponible",
    }
    reasons.extend(key for key, value in expected.items() if details[key] and details[key].casefold() != value)
    if details["cancellation"] and not details["cancellation"].casefold().startswith("gratuita hasta "):
        reasons.append("cancellation")

    for key in ("pickup", "dropoff", "pickup_location", "dropoff_location", "currency"):
        recorded = fields_[key]
        if recorded["state"] != "no_encontrado" and recorded["value"] != search[key]:
            reasons.append(key)
        if not search[key]:
            reasons.append(key)

    total, _, currency = (details["total"] or "").partition(" ")
    if currency != search["currency"]:
        reasons.append("currency")
    if search["pickup"] and search["dropoff"]:
        seconds = (datetime.fromisoformat(search["dropoff"]) - datetime.fromisoformat(search["pickup"])).total_seconds()
        if seconds <= 0:
            reasons.append("duration")
    else:
        seconds = 0
    if item["source"] in OBSERVED_SOURCES:
        for key in ("driver_age", "point_of_sale"):
            if not search.get(key):
                reasons.append(key)
        if (details.get("age_eligibility") or "").casefold() != "apta":
            reasons.append("age_eligibility")
        if not re.fullmatch(r"[2-5](?: (?:pasajeros|plazas))?", (details["capacity"] or "").casefold()):
            reasons.append("capacity")
        reasons.extend(key for key in COMPARABLE_EXTRAS
                       if fields_[key]["state"] in ("ambiguo", "contradictorio"))
    dates_match = not set(reasons).intersection({"pickup", "dropoff", "currency"})
    if seconds > 0 and total and currency == search["currency"] and dates_match:
        days = Decimal(str(seconds)) / DAY
        row.update(total=total, currency=currency, days=str(days.quantize(Decimal("0.0001"))),
                   daily=str((Decimal(total) / days).quantize(CENT)))
    if reasons:
        return {**row, "pending_fields": list(dict.fromkeys(reasons))}, None

    row.update(duration_seconds=seconds, pickup=search["pickup"], dropoff=search["dropoff"])
    end = datetime.fromisoformat(search["dropoff"])
    key = (item["source"], currency, search["pickup"], end.time(), search["pickup_location"],
           search["dropoff_location"], *(details[key].casefold() for key in conditions))
    if item["source"] in OBSERVED_SOURCES:
        key += (search.get("driver_age"), search.get("point_of_sale"),
                *((details[key] or "").casefold() for key in COMPARABLE_EXTRAS))
    return row, key


def rankings(rows):
    def preference(row):
        return priority(row["provider"], PREFERRED) != "PREFERIDA", row["id"]

    by_total = sorted(rows, key=lambda row: (Decimal(row["total"]), *preference(row)))
    by_daily = sorted(rows, key=lambda row: (Decimal(row["total"]) / Decimal(str(row["duration_seconds"])), *preference(row)))
    by_duration = {}
    for row in by_total:
        by_duration.setdefault(row["duration_seconds"], row)
    durations = sorted(by_duration)
    incremental = []
    for previous, current in zip(durations, durations[1:]):
        before, after = by_duration[previous], by_duration[current]
        delta = Decimal(after["total"]) - Decimal(before["total"])
        days = Decimal(str(current - previous)) / DAY
        incremental.append({
            "from": before["id"], "to": after["id"], "extra_days": str(days.quantize(Decimal("0.0001"))),
            "extra_total": str(delta), "per_extra_day": str((delta / days).quantize(CENT)),
            "currency": after["currency"],
        })
    incremental.sort(key=lambda entry: Decimal(entry["per_extra_day"]))
    return {"offers": by_total, "by_total": [row["id"] for row in by_total],
            "by_daily": [row["id"] for row in by_daily], "incremental": incremental}
