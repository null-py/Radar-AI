"""Find continuous journeys through independently priced rental offers."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from .evidence import MAX_AGE
from .model import amount, identifier, instant, label


CHECKS = {
    "automatic", "available", "pay_at_pickup", "mileage", "fuel", "driver_age",
    "return_terms", "pickup_hours", "dropoff_hours", "mandatory_costs",
}
PREFERRED = {"avis", "budget", "sixt", "hertz", "europcar", "alamo rent a car"}
EXPLANATIONS = {
    "ahorro_suficiente": "La ruta por tramos alcanza el ahorro mínimo.",
    "falta_comparacion_continua": "Hay una ruta por tramos. Falta una tarifa continua elegible para medir el ahorro.",
    "falta_cobertura_elegible": "Faltan ofertas o traspasos elegibles para cubrir el viaje.",
    "sin_combinacion_elegible": "El alquiler continuo cubre el viaje con las cotizaciones revisadas disponibles.",
    "ahorro_moderado": "La ruta por tramos ahorra dinero y queda por debajo del mínimo para recomendar un cambio.",
    "ahorro_insuficiente": "La diferencia de precio queda por debajo del ahorro necesario para justificar el cambio.",
}


@dataclass(frozen=True)
class Offer:
    id: str
    start: datetime
    end: datetime
    pickup: str
    dropoff: str
    provider: str
    category: str
    vehicle_name: str | None
    cost: Decimal
    deadline: datetime
    source: str
    deposit: Decimal | None
    deductible: Decimal | None
    terms: dict


@dataclass(frozen=True)
class Change:
    origin: str
    destination: str
    cost: Decimal
    minutes: int
    gap_seconds: float
    source: str


@dataclass(frozen=True)
class Route:
    offers: tuple
    changes: tuple
    cost: Decimal
    transition_minutes: int = 0

    def preference(self):
        return (self.transition_minutes, len(self.changes), self.cost,
                sum(offer.provider.casefold() not in PREFERRED for offer in self.offers),
                tuple(offer.id for offer in self.offers))

    def price_key(self):
        return self.cost, self.preference()


def _object(value, field):
    if not isinstance(value, dict):
        raise ValueError(f"{field} debe ser un objeto")
    return value


def _list(value, field):
    if not isinstance(value, list):
        raise ValueError(f"{field} debe ser una lista")
    return value


def _text(value, field):
    if not label(value):
        raise ValueError(f"Falta {field}")
    return value.strip()


def _minutes(value, field):
    if type(value) is not int or value < 0:
        raise ValueError(f"{field} debe ser un entero no negativo")
    return value


def _time(value):
    return instant(value).astimezone(timezone.utc)


def _indexed(items, field, key):
    result = {}
    for raw in _list(items, field):
        item = _object(raw, field)
        identity = key(item)
        if identity in result and result[identity] != item:
            raise ValueError(f"Datos contradictorios en {field} para {identity}")
        result[identity] = item
    return result


def _offer(raw, currency, as_of, checks, min_seats, max_seats):
    start, end = instant(raw.get("start")), instant(raw.get("end"))
    if start >= end:
        raise ValueError(f"Período inválido para {raw['id']}")
    if raw.get("currency") != currency:
        return None, "moneda_distinta"
    claims = _object(raw.get("checks", {}), "checks")
    if any(claims.get(key) is False for key in checks | {"free_cancellation"}):
        return None, "incumple_requisito"
    seats = raw.get("seats")
    if type(seats) is int and not min_seats <= seats <= max_seats:
        return None, "capacidad_fuera_de_rango"
    if (type(seats) is not int or any(claims.get(key) is not True for key in checks | {"free_cancellation"})
            or any(raw.get(key) is None for key in ("total", "mandatory_extras", "cancellation_deadline", "observed_at"))
            or not label(raw.get("source"))):
        return None, "evidencia_incompleta"
    observed, deadline = instant(raw["observed_at"]), instant(raw["cancellation_deadline"])
    if not 0 <= (as_of - observed).total_seconds() <= MAX_AGE:
        return None, "cotizacion_fuera_de_vigencia"
    if not as_of < deadline <= start:
        return None, "cancelacion_fuera_de_plazo"
    cost = amount(raw["total"]) + amount(raw["mandatory_extras"])
    optional = [amount(raw[key]) if raw.get(key) is not None else None
                for key in ("deposit", "deductible")]
    terms = _object(raw.get("terms", {}), "terms")
    vehicle = raw.get("vehicle_name")
    if vehicle is not None:
        vehicle = _text(vehicle, "vehicle_name")
    return Offer(raw["id"], start, end, _text(raw.get("pickup"), "pickup"),
                 _text(raw.get("dropoff"), "dropoff"), _text(raw.get("provider"), "provider"),
                 _text(raw.get("category"), "category"), vehicle, cost, deadline, raw["source"], *optional,
                 {"seats": seats, "details": terms}), None


def _change(raw, old, new):
    gap = (new.start - old.end).total_seconds()
    if gap > 0:
        return None, "intervalo_sin_auto"
    if raw.get("feasible") is False:
        return None, "transicion_inviable"
    if (raw.get("feasible") is not True or not label(raw.get("source"))
            or any(raw.get(key) is None for key in ("cost", "minutes"))):
        return None, "transicion_pendiente"
    # Advance both instants; an overlap needs a reviewed handoff.
    if not old.start < new.start or not old.end < new.end:
        return None, "transicion_no_avanza"
    minutes = _minutes(raw["minutes"], "minutes")
    if old.dropoff != new.pickup and minutes == 0:
        return None, "tiempo_de_transicion_insuficiente"
    if minutes * 60 > abs(gap):
        return None, "tiempo_de_transicion_insuficiente"
    return Change(old.id, new.id, amount(raw["cost"]), minutes, gap, raw["source"]), None


def _add(frontier, route):
    # Keep a pricier route when it has less transition time or fewer changes.
    # Future transitions from the same offer add the same values to either label.
    if any(other.cost <= route.cost and other.preference() <= route.preference() for other in frontier):
        return
    frontier[:] = [other for other in frontier
                   if not (route.cost <= other.cost and route.preference() <= other.preference())]
    frontier.append(route)


def _summary(route, trip_days):
    if route is None:
        return None
    return {
        "total": str(route.cost),
        "daily_average": str((route.cost / trip_days).quantize(Decimal("0.01"))),
        "change_count": len(route.changes),
        "transition_minutes": route.transition_minutes,
        "segments": [{
            "id": offer.id, "provider": offer.provider, "category": offer.category,
            "vehicle_name": offer.vehicle_name,
            "start": offer.start.isoformat(), "end": offer.end.isoformat(),
            "pickup": offer.pickup, "dropoff": offer.dropoff, "cost": str(offer.cost),
            "cancellation_deadline": offer.deadline.isoformat(), "payment": "at_pickup",
            "deposit": None if offer.deposit is None else str(offer.deposit),
            "deductible": None if offer.deductible is None else str(offer.deductible),
            "terms": offer.terms, "source": offer.source,
        } for offer in route.offers],
        "transitions": [{
            "from": change.origin, "to": change.destination, "cost": str(change.cost),
            "minutes": change.minutes,
            "gap_seconds": change.gap_seconds, "source": change.source,
        } for change in route.changes],
    }


def optimize_itinerary(raw, observations=(), *, include_candidates=False):
    raw = _object(raw, "solicitud")
    trip = _object(raw.get("trip"), "trip")
    config = _object(raw.get("balanced", {}), "balanced")
    mode = raw.get("mode", "reviewed")
    if mode not in ("reviewed", "synthetic"):
        raise ValueError("mode debe ser reviewed o synthetic")
    start, end, as_of = (_time(trip.get(key)) for key in ("start", "end", "as_of"))
    if not as_of < start < end:
        raise ValueError("La evaluación debe preceder a un viaje con inicio anterior al fin")
    if trip.get("state", "planned") != "planned":
        raise ValueError("Un alquiler activo requiere verificar el costo de devolución anticipada")
    currency = _text(trip.get("currency"), "currency")
    if len(currency) != 3 or not currency.isascii() or not currency.isalpha() or not currency.isupper():
        raise ValueError("currency debe ser un código de moneda de tres letras mayúsculas")
    pickup = _text(trip.get("pickup"), "pickup")
    dropoff = _text(trip.get("dropoff"), "dropoff")
    extra = _list(trip.get("additional_requirements", []), "additional_requirements")
    checks = CHECKS | {_text(check, "additional_requirements") for check in extra}
    min_seats = _minutes(trip.get("min_seats", 2), "min_seats")
    max_seats = _minutes(trip.get("max_seats", 5), "max_seats")
    if not 1 <= min_seats <= max_seats:
        raise ValueError("Rango de plazas inválido")
    minimum = amount(config.get("minimum_savings", 20))
    percent = amount(config.get("minimum_savings_percent", 10))
    if percent > 100:
        raise ValueError("minimum_savings_percent debe estar entre 0 y 100")
    tolerance = amount(config.get("savings_tolerance", 5))

    inputs = _indexed(raw.get("offers", []), "offers", lambda item: _text(item.get("id"), "id"))
    results, eligible, observed = Counter(), {}, list(observations)
    for offer_id, item in sorted(inputs.items()):
        if not identifier(offer_id) or offer_id != item["id"]:
            raise ValueError(f"ID de oferta inválido: {offer_id}")
        offer, reason = _offer(item, currency, as_of, checks, min_seats, max_seats)
        if reason in (None, "evidencia_incompleta", "cotizacion_fuera_de_vigencia") and item.get("total") is not None:
            observed.append(item)
        if reason:
            results[reason] += 1
        elif offer.start < start or offer.end > end:
            results["fuera_del_viaje"] += 1
        else:
            eligible[offer_id] = offer

    transitions = _indexed(raw.get("transitions", []), "transitions",
                           lambda item: (_text(item.get("from"), "from"), _text(item.get("to"), "to")))
    outgoing, transition_results = defaultdict(list), Counter()
    for (origin, destination), item in sorted(transitions.items()):
        if origin not in inputs or destination not in inputs:
            raise ValueError(f"La transición {origin} a {destination} usa una oferta inexistente")
        if origin in eligible and destination in eligible:
            change, reason = _change(item, eligible[origin], eligible[destination])
            if reason:
                transition_results[reason] += 1
            else:
                outgoing[origin].append(change)

    direct, split = [], []
    paths = defaultdict(list)
    for offer in sorted(eligible.values(), key=lambda item: (item.end, item.id)):
        if offer.start == start and offer.pickup == pickup:
            initial = Route((offer,), (), offer.cost)
            if offer.end == end and offer.dropoff == dropoff:
                direct.append(initial)
            else:
                _add(paths[offer.id], initial)
        frontier = paths.pop(offer.id, [])
        if offer.end == end and offer.dropoff == dropoff:
            split.extend(route for route in frontier if route.changes)
        for change in outgoing[offer.id]:
            following = eligible[change.destination]
            cost = change.cost + following.cost
            for prior in frontier:
                route = Route(prior.offers + (following,), prior.changes + (change,),
                              prior.cost + cost, prior.transition_minutes + change.minutes)
                _add(paths[following.id], route)

    baseline = min(direct, key=Route.price_key, default=None)
    cheapest = min(split, key=Route.price_key, default=None)
    threshold = max(minimum, baseline.cost * percent / 100) if baseline else None
    candidate = cheapest
    if cheapest:
        similar = [route for route in split if route.cost <= cheapest.cost + tolerance]
        if baseline:
            similar = [route for route in similar if route.cost < baseline.cost
                       and baseline.cost - route.cost >= threshold]
        candidate = min(similar, key=Route.preference, default=cheapest)

    if baseline and candidate and candidate.cost < baseline.cost and baseline.cost - candidate.cost >= threshold:
        decision, reason = "recomendado", "ahorro_suficiente"
    elif not baseline:
        decision = "evaluar"
        reason = "falta_comparacion_continua" if cheapest else "falta_cobertura_elegible"
    elif not cheapest:
        decision, reason = "un_solo_vehiculo", "sin_combinacion_elegible"
    elif cheapest.cost < baseline.cost and baseline.cost - cheapest.cost >= threshold / 2:
        decision, reason = "evaluar", "ahorro_moderado"
    else:
        decision, reason = "un_solo_vehiculo", "ahorro_insuficiente"

    explanation = EXPLANATIONS[reason]
    if cheapest and candidate != cheapest:
        if candidate.transition_minutes < cheapest.transition_minutes:
            explanation += " Entre rutas con ahorros cercanos, esta requiere menos tiempo de traspaso."
        else:
            explanation += " Entre rutas con ahorros cercanos, esta requiere menos cambios."
    savings = baseline.cost - candidate.cost if baseline and candidate else None
    days = Decimal(str((end - start).total_seconds())) / 86400
    from .itinerary_discovery import discover_routes

    return {
        "decision": decision, "reason": reason, "explanation": explanation,
        "currency": currency, "as_of": as_of.isoformat(),
        "trip": {"start": trip["start"], "end": trip["end"], "pickup": pickup, "dropoff": dropoff},
        "mode": mode, "eligible_offers": len(eligible),
        "offer_count": len(inputs), "transition_count": sum(map(len, outgoing.values())),
        "offer_exclusions": dict(results), "transition_exclusions": dict(transition_results),
        "required_savings": None if threshold is None else str(threshold),
        "balanced": {"minimum_savings": str(minimum), "minimum_savings_percent": str(percent),
                     "savings_tolerance": str(tolerance)},
        "single_vehicle": _summary(baseline, days), "cheapest_split": _summary(cheapest, days),
        "balanced_split": _summary(candidate, days),
        "routes_evaluated": len(direct) + len(split),
        "net_savings": None if savings is None else str(savings),
        "maximum_net_savings": str(baseline.cost - cheapest.cost) if baseline and cheapest else None,
        "savings_percent": (str((savings * 100 / baseline.cost).quantize(Decimal("0.01")))
                            if savings is not None and baseline.cost else None),
        "discovery": discover_routes(trip, observed, transitions, bool(candidate)),
        **({
            "eligible_offer_ids": list(eligible),
            "eligible_transitions": [transitions[change.origin, change.destination]
                                     for changes in outgoing.values() for change in changes],
            "route_candidates": [_summary(route, days) for route in sorted([*direct, *split], key=Route.price_key)],
        } if include_candidates else {}),
    }


def daily_intervals(trip, zone):
    """Enumerate every forward pair of local daily boundaries."""
    start, end = (_time(trip.get(key)).astimezone(zone) for key in ("start", "end"))
    count = (end.date() - start.date()).days
    if not 1 <= count <= 31 or start.time() != end.time():
        raise ValueError("La auditoría diaria requiere 1 a 31 fechas y la misma hora local")
    moments = [start + timedelta(days=i) for i in range(count + 1)]
    if any(len({moment.replace(fold=fold).astimezone(timezone.utc) for fold in (0, 1)}) != 1
           for moment in moments):
        raise ValueError("La auditoría diaria requiere horas locales válidas y sin ambigüedad")
    return [(left.isoformat(), right.isoformat()) for index, left in enumerate(moments)
            for right in moments[index+1:]]


def csv_interval_coverage(folder, trip, zone, airport, location_id):
    """Audit daily intervals from registered CSVs; a file alone is only an observation."""
    from .web_scraper_csv import registered_periods

    if not folder.is_dir():
        raise ValueError("La carpeta de CSV no existe")
    expected = set(daily_intervals(trip, zone))
    periods = registered_periods(folder, airport, airport, location_id)
    observed = {(left, right) for left, right, timezone_name in periods if timezone_name == zone.key}
    return {"expected": len(expected), "received": len(expected & observed),
            "missing": [{"start": left, "end": right} for left, right in sorted(expected - observed)]}
