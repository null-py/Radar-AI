from collections import Counter
from time import monotonic

from .evidence import MAX_AGE, clean, clean_text, reference, verify_evidence
from .model import identifier, instant, label
from .ranking import priority, rank
from .verify import (NO, UNKNOWN, YES, age, availability, cancellation, card, deposit,
                     exact, payment, price, timestamp_match)


REQUIRED_FIELDS = {"pickup_location", "dropoff_location", "pickup", "return", "company",
                   "transmission", "cancellation", "payment", "price", "availability"}


def extract_rate(raw, request, captured, now):
    if not isinstance(raw, dict) or not all(identifier(raw.get(key)) for key in ("offer_id", "rate_id")):
        raise ValueError("La captura requiere offer_id y rate_id válidos")
    if not reference(raw.get("url")) or not isinstance(raw.get("claims"), dict):
        raise ValueError("La tarifa requiere referencia de Expedia y claims")
    observed = instant(raw.get("observed_at"))
    if observed > captured or observed > now:
        raise ValueError("Observación posterior al cierre de la captura")
    result = {key: raw.get(key) for key in ("offer_id", "rate_id", "observed_at", "claims")}
    result["id"] = raw["offer_id"]
    result["url"] = reference(raw["url"])
    result["search_id"] = request["search_id"]
    for key in ("provider_id", "vehicle_id"):
        result[key] = raw[key] if identifier(raw.get(key)) else None
    if raw.get("uncertainty_code") == "rapid_http_410":
        result["uncertainty_code"] = "rapid_http_410"
    return result


def transmission(value):
    if value == "manual":
        return NO
    return YES if value == "automatic" else UNKNOWN


def capacity(value, bounds):
    if type(value) is not int or value < 1:
        return UNKNOWN
    return YES if bounds is None or bounds["min"] <= value <= bounds["max"] else NO


def eligible(value, driver_age):
    if age(value) != YES:
        return UNKNOWN
    maximum = value.get("maximum")
    if maximum is not None and (type(maximum) is not int or maximum < value["minimum"]):
        return UNKNOWN
    if driver_age is not None and (driver_age < value["minimum"] or
                                   (maximum is not None and driver_age > maximum)):
        return NO
    return YES


def evaluate_rate(offer, request, now):
    itinerary = request["itinerary"]
    pickup, dropoff, driver = (itinerary[key] for key in ("pickup", "dropoff", "driver_age"))
    passenger_range = request["requirements"].get("passengers")
    checks = {
        "pickup_location": lambda value: exact(value, pickup.get("airport_code", pickup["name"])),
        "dropoff_location": lambda value: exact(value, dropoff.get("airport_code", dropoff["name"])),
        "pickup": lambda value: timestamp_match(value, pickup["date_time"]),
        "return": lambda value: timestamp_match(value, dropoff["date_time"]),
        "company": informational,
        "transmission": transmission,
        "cancellation": lambda value: cancellation(value, now),
        "payment": payment,
        "price": lambda value: price(value, request["requirements"]["currency"]),
        "availability": availability,
        "category": informational,
        "vehicle_name": informational,
        "passengers": lambda value: capacity(value, passenger_range),
        "luggage": lambda value: YES if isinstance(value, dict) and value else UNKNOWN,
        "doors": lambda value: YES if isinstance(value, dict) and value else UNKNOWN,
        "restrictions": lambda value: YES if isinstance(value, list) and value else UNKNOWN,
        "deposit": deposit,
        "card": card,
        "age": lambda value: eligible(value, driver),
        "mileage": informational,
        "fuel": informational,
        "insurance": lambda value: YES if value else UNKNOWN,
        "local_charges": informational,
        "mandatory_fees": lambda value: YES if isinstance(value, list) else UNKNOWN,
    }
    expired = (now - instant(offer["observed_at"])).total_seconds() > MAX_AGE
    result = {}
    for field, check in checks.items():
        claim = offer["claims"].get(field)
        proof, reason = (None, "La consulta de la tarifa caducó") if expired else verify_evidence(
            claim, field, offer, request, now)
        if proof is None and offer.get("uncertainty_code") == "rapid_http_410":
            reason = "Expedia devolvió 410 para el detalle. La tarifa puede haber caducado o agotarse."
        value, state = None, UNKNOWN
        if proof is not None:
            value = claim["value"]
            try:
                state = check(value)
            except (ValueError, AttributeError, TypeError):
                state = UNKNOWN
            if state != YES:
                reason = "La condición incumple la búsqueda" if state == NO else "Dato insuficiente o inválido"
            if field == "price" and state == YES and driver is None:
                state, reason = UNKNOWN, "Precio provisional. Falta edad para confirmar cargos y elegibilidad"
        result[field] = {"state": state, "reason": reason, "value": clean(value), "evidence": proof}
    states = {result[key]["state"] for key in REQUIRED_FIELDS}
    if passenger_range is not None:
        states.add(result["passengers"]["state"])
    if request["execution"].get("require_age_evidence"):
        states.add(result["age"]["state"])
    status = ("DESCARTADA" if NO in states or result["age"]["state"] == NO else
              "PENDIENTE" if UNKNOWN in states else "VERIFICADA")
    provider = result["company"]["value"] if result["company"]["state"] == YES else None
    return {**{key: value for key, value in offer.items() if key != "claims"},
            "status": status, "provider": provider,
            "priority": priority(provider, request["preferences"]["preferred_companies"]),
            "checks": result}


def informational(value):
    return YES if label(value) else UNKNOWN


def process_capture(run, batch, now, began):
    request = run["input"]
    if (not isinstance(batch, dict) or batch.get("schema_version") != "2.0.0"
            or batch.get("search_id") != request["search_id"] or batch.get("source") != "expedia"):
        raise ValueError("La captura no corresponde a la búsqueda Expedia v2")
    captured = instant(batch.get("captured_at"))
    if captured > now:
        raise ValueError("Fecha de captura futura")
    run["source_search_url"] = reference(batch.get("source_search_url"))
    run["captured_at"] = batch["captured_at"]
    duplicates = batch.get("duplicates_skipped")
    if type(duplicates) is int and duplicates >= 0:
        run["duplicates_skipped"] = duplicates
    requests = batch.get("requests")
    if isinstance(requests, dict) and all(type(requests.get(key)) is int and requests[key] >= 0
                                         for key in ("availability", "details", "retries")):
        run["requests"] = {key: requests[key] for key in ("availability", "details", "retries")}
    coverage = batch.get("coverage")
    if not isinstance(coverage, dict) or coverage.get("status") not in ("completed", "partial"):
        raise ValueError("Indique el alcance de la captura")
    run["coverage"] = {"status": coverage["status"],
                       "reason": clean_text(coverage["reason"]) if label(coverage.get("reason")) else ""}
    if run["coverage"]["status"] == "partial":
        run["status"] = "partial"
    run["human_intervention"] = batch.get("human_intervention") is True
    for error in batch.get("provider_errors", []) if isinstance(batch.get("provider_errors"), list) else []:
        if label(error):
            run["errors"].append({"stage": "expedia_adapter", "detail": clean_text(error)})
    if run["errors"] and run["coverage"]["status"] == "completed":
        run["status"] = "partial"
        run["coverage"] = {"status": "partial", "reason": "rapid_detail_errors"}
    candidates = batch.get("offers")
    if not isinstance(candidates, list):
        raise ValueError("Falta la lista offers")
    run["offers_found"] = len(candidates)
    execution = request["execution"]
    if len(candidates) > execution["max_offers"]:
        incident(run, "Límite de tarifas superado", "offer_extractor")
        return
    seen = set()
    consecutive = 0
    for candidate in candidates:
        if monotonic() - began >= execution["max_duration_seconds"] and not label(batch.get("incident")):
            incident(run, "Límite de tiempo agotado", "offer_extractor")
            break
        try:
            rate = extract_rate(candidate, request, captured, now)
            if rate["rate_id"] in seen:
                raise ValueError("Tarifa duplicada")
        except (ValueError, RecursionError) as exc:
            consecutive += 1
            run["errors"].append({"stage": "offer_extractor", "detail": str(exc)})
            if consecutive >= execution["max_consecutive_errors"]:
                incident(run, "Errores consecutivos de extracción", "offer_extractor")
                break
            run["status"] = "partial"
            run["coverage"] = {"status": "partial", "reason": "capture_extraction_errors"}
            continue
        seen.add(rate["rate_id"])
        consecutive = 0
        run["offers"].append(evaluate_rate(rate, request, now))
    if label(batch.get("incident")):
        incident(run, clean_text(batch["incident"]), "expedia_adapter")


def incident(run, reason, stage):
    run["status"] = "incident"
    run["coverage"] = {"status": "partial", "reason": reason}
    run["errors"].append({"stage": stage, "detail": reason})


def finalize(run):
    run["offers"] = rank(run["offers"])
    counts = Counter(item["status"] for item in run["offers"])
    run["counts"] = {state: counts[state] for state in ("VERIFICADA", "PENDIENTE", "DESCARTADA")}
    run["verification_rate"] = counts["VERIFICADA"] / run["offers_found"] if run["offers_found"] else 0
