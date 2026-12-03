import re
from datetime import timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .model import identifier, instant, label


def read_request(raw, now):
    if not isinstance(raw, dict):
        raise ValueError("La solicitud debe ser un objeto JSON")
    if raw.get("schema_version") == "2.0.0":
        return read_v2(raw, now)
    if raw.get("schema_version", "1.0.0") != "1.0.0":
        raise ValueError("Versión de solicitud incompatible")
    required = ("pickup_location", "pickup", "return", "timezone", "company", "currency", "category")
    missing = [name for name in required if not label(raw.get(name))]
    if missing:
        raise ValueError("Campos obligatorios faltantes: " + ", ".join(missing))
    request = {name: raw[name].strip() for name in required}
    request["currency"] = request["currency"].upper()
    if not re.fullmatch(r"[A-Z]{3}", request["currency"]):
        raise ValueError("Indique un código de moneda de tres letras")
    if not matches_requirements(raw):
        raise ValueError("Radar requiere transmisión automática, cancelación gratuita y pago al recoger")
    try:
        local = ZoneInfo(request["timezone"])
    except ZoneInfoNotFoundError as exc:
        raise ValueError("Zona horaria IANA desconocida") from exc
    pickup, dropoff = instant(request["pickup"]), instant(request["return"])
    for moment in (pickup, dropoff):
        if moment.astimezone(local).isoformat() != moment.isoformat():
            raise ValueError("La hora o el desplazamiento no corresponde a la zona indicada")
    if not now < pickup.astimezone(timezone.utc) < dropoff.astimezone(timezone.utc):
        raise ValueError("La recogida debe ser futura y la devolución posterior")
    request.update(transmission="automatic", cancellation="free", payment="at_pickup")
    return request


def matches_requirements(raw):
    return all(raw.get(key, value) == value for key, value in (
        ("transmission", "automatic"), ("cancellation", "free"), ("payment", "at_pickup")
    ))


PREFERRED = ("Avis", "Budget", "Sixt", "Hertz", "Europcar", "Alamo Rent a Car")
REQUIREMENTS = {
    "transmission": "automatic", "cancellation": {"required": True, "free": True},
    "payment": {"required": True, "timing": "at_pickup", "mandatory_prepayment": False},
    "availability": True,
}


def read_v2(raw, now):
    if not identifier(raw.get("search_id")):
        raise ValueError("search_id inválido")
    source = block(raw, "source")
    if source.get("provider") != "expedia" or source.get("mode") not in ("authorized_api", "reviewed_capture"):
        raise ValueError("Indique Expedia y un modo de acceso admitido")
    currency = code(source, "currency", r"[A-Z]{3}")
    language = code(source, "language", r"[a-z]{2}-[A-Z]{2}")
    country = source.get("country_code")
    if country is not None:
        country = code(source, "country_code", r"[A-Z]{2}")

    itinerary = block(raw, "itinerary")
    pickup, dropoff = (stop(block(itinerary, key)) for key in ("pickup", "dropoff"))
    if not now < instant(pickup["date_time"]) < instant(dropoff["date_time"]):
        raise ValueError("La recogida debe ser futura y la devolución posterior")
    driver_age = itinerary.get("driver_age")
    if driver_age is not None and (type(driver_age) is not int or not 1 <= driver_age <= 120):
        raise ValueError("driver_age debe ser una edad entera válida o null")

    expected = {key: value.copy() if isinstance(value, dict) else value
                for key, value in REQUIREMENTS.items()}
    expected["currency"] = currency
    supplied = block(raw, "requirements")
    if "passengers" in supplied:
        bounds = supplied["passengers"]
        if (not isinstance(bounds, dict) or set(bounds) != {"min", "max"}
                or any(type(bounds[key]) is not int for key in bounds)
                or not 1 <= bounds["min"] <= bounds["max"] <= 99):
            raise ValueError("Indica un intervalo de pasajeros válido")
        expected["passengers"] = bounds.copy()
    for key in REQUIREMENTS.keys() | {"currency"}:
        default = expected[key]
        if type(supplied.get(key, default)) is not type(default) or supplied.get(key, default) != default:
            raise ValueError("Los requisitos comerciales y la moneda son fijos")
    for key in ("cancellation", "payment"):
        if any(type(supplied.get(key, expected[key])[field]) is not type(value)
               for field, value in expected[key].items()):
            raise ValueError("Las reglas comerciales requieren booleanos explícitos")

    preferences = block(raw, "preferences")
    companies = preferences.get("preferred_companies", list(PREFERRED))
    categories = preferences.get("vehicle_categories", ["any"])
    for items in (companies, categories):
        if not isinstance(items, list) or not all(label(item) for item in items):
            raise ValueError("Las preferencias deben ser listas de nombres")
    if preferences.get("allow_other_companies", True) is not True:
        raise ValueError("La búsqueda admite proveedores alternativos")
    execution = block(raw, "execution")
    limits = {}
    for key, cap in (("max_offers", 100), ("max_duration_seconds", 300), ("max_consecutive_errors", 3)):
        value = execution.get(key, cap)
        if type(value) is not int or not 1 <= value <= cap:
            raise ValueError(f"{key} debe estar entre 1 y {cap}")
        limits[key] = value
    for key in ("require_evidence", "human_approval_required_for_changes"):
        if execution.get(key, True) is not True:
            raise ValueError(f"{key} es obligatorio")
        limits[key] = True
    if "require_age_evidence" in execution:
        if type(execution["require_age_evidence"]) is not bool:
            raise ValueError("require_age_evidence debe ser booleano")
        limits["require_age_evidence"] = execution["require_age_evidence"]
    return {
        "schema_version": "2.0.0", "search_id": raw["search_id"],
        "source": {"provider": "expedia", "mode": source["mode"], "currency": currency,
                   "language": language, "country_code": country},
        "itinerary": {"pickup": pickup, "dropoff": dropoff, "driver_age": driver_age},
        "requirements": expected,
        "preferences": {"preferred_companies": [item.strip() for item in companies],
                        "vehicle_categories": [item.strip() for item in categories],
                        "allow_other_companies": True, "sort_by": "total_price_ascending",
                        "company_priority": "price_tiebreak"},
        "execution": limits,
    }


def block(raw, key):
    value = raw.get(key)
    if not isinstance(value, dict):
        raise ValueError(f"Falta el bloque {key}")
    return value


def code(raw, key, pattern):
    value = raw.get(key)
    if not isinstance(value, str) or not re.fullmatch(pattern, value):
        raise ValueError(f"Código inválido: {key}")
    return value


def stop(raw):
    if not label(raw.get("name")) or not label(raw.get("timezone")):
        raise ValueError("Cada tramo requiere nombre y zona horaria")
    date = instant(raw.get("date_time"))
    try:
        local = ZoneInfo(raw["timezone"])
    except ZoneInfoNotFoundError as exc:
        raise ValueError("Zona horaria IANA desconocida") from exc
    if date.astimezone(local).isoformat() != date.isoformat():
        raise ValueError("Hora o desplazamiento incompatible con la zona")
    location = {"name": raw["name"].strip(), "timezone": raw["timezone"], "date_time": date.isoformat()}
    if raw.get("airport_code") is not None:
        location["airport_code"] = code(raw, "airport_code", r"[A-Z]{3}")
    if raw.get("location_id") is not None:
        location["location_id"] = code(raw, "location_id", r"[0-9]{1,16}")
    if "coordinates" in raw:
        coords = raw["coordinates"]
        if (not isinstance(coords, list) or len(coords) != 2
                or any(type(v) not in (int, float) or not -cap <= v <= cap
                       for v, cap in zip(coords, (90, 180)))):
            raise ValueError("Coordenadas inválidas")
        location["coordinates"] = coords
    return location
