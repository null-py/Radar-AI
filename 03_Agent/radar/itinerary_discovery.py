"""Find dated candidate routes and identify the searches needed to complete them."""

from collections import defaultdict
from decimal import Decimal

from .model import amount, instant, label


def csv_observations(folder, trip, zone, airport, location_id):
    from .web_scraper_csv import _priced_rows, registered_periods

    periods = registered_periods(folder, airport, airport, location_id)
    currency = trip["currency"]
    # CSVs identify the search area. Exact offices and handoff details still need review.
    if {trip["pickup"], trip["dropoff"]} - {airport, location_id}:
        raise ValueError("La carpeta de CSV debe corresponder a las sucursales del itinerario")
    for (start, end, timezone_name), files in sorted(periods.items()):
        if timezone_name != zone.key or not instant(trip["start"]) <= instant(start) < instant(end) <= instant(trip["end"]):
            continue
        for name in files:
            path = folder / name
            for index, row in enumerate(_priced_rows(path), 1):
                seats = row["plazas"]
                if (row["moneda"] != currency
                        or row["transmision"].casefold() not in {"automático", "automatic"}
                        or row["cancelacion"].casefold() not in {"cancelación gratuita", "free cancellation"}
                        or row["pago"].casefold() not in {"paga al recoger el auto", "pay at pick-up", "pay at pickup"}
                        or not seats.isdecimal()
                        or not trip.get("min_seats", 2) <= int(seats) <= trip.get("max_seats", 5)
                        or not row["arrendadora"]):
                    continue
                yield {
                    "id": f"{name}:{row['fila'] or index}", "start": start, "end": end,
                    "pickup": trip["pickup"], "dropoff": trip["dropoff"],
                    "total": row["total"], "provider": row["arrendadora"].removeprefix("Arrendadora "),
                    "vehicle_name": row["modelo"], "source": name, "source_row": row["fila"],
                    "currency_pending": row["moneda"] == "$",
                }


def _total(offers):
    return sum((offer["total"] for offer in offers), Decimal(0))


def _order(offers):
    return _total(offers), len(offers), tuple(offer["id"] for offer in offers)


def _display(offers):
    return {
        "observed_subtotal": str(_total(offers)),
        "segments": [{**{key: offer.get(key) for key in
                        ("id", "provider", "vehicle_name", "pickup", "dropoff", "source", "source_row", "currency_pending")},
                      "start": offer["start"].isoformat(), "end": offer["end"].isoformat(),
                      "total": str(offer["total"])} for offer in offers],
    }


def _can_join(old, new, transitions):
    if not old["start"] < new["start"] <= old["end"] < new["end"]:
        return False
    evidence = transitions.get((old["id"], new["id"]), {})
    if evidence.get("feasible") is False:
        return False
    window = (old["end"] - new["start"]).total_seconds()
    minutes = evidence.get("minutes")
    if type(minutes) is int and (minutes < 0 or minutes * 60 > window):
        return False
    # Exact adjoining quotes show date coverage. Overlaps require supporting evidence.
    return window == 0 or (evidence.get("feasible") is True and label(evidence.get("source"))
                           and type(minutes) is int)


def _best_by_segment_count(paths):
    best = {}
    for path in paths:
        count = len(path)
        if count not in best or _order(path) < _order(best[count]):
            best[count] = path
    return list(best.values())


def discover_routes(trip, inputs, transitions, verified_split, *, by_segment_count=False):
    start, end = (instant(trip[key]) for key in ("start", "end"))
    quotes = []
    # For CSV observations, use the cheapest row per dated search. The whole
    # verified pool remains separate, including providers with distinct handoffs.
    csv_best = {}
    for raw in inputs:
        first, last = (instant(raw[key]) for key in ("start", "end"))
        if not start <= first < last <= end or not all(label(raw.get(key)) for key in ("pickup", "dropoff", "source", "provider")):
            continue
        quote = {**raw, "start": first, "end": last,
                 "total": amount(raw["total"]) + amount(raw.get("mandatory_extras") or 0)}
        if raw.get("source_row") is None:
            quotes.append(quote)
        else:
            key = first, last, raw["pickup"], raw["dropoff"]
            current = csv_best.get(key)
            if current is None or _order((quote,)) < _order((current,)):
                csv_best[key] = quote
    quotes.extend(csv_best.values())
    known = {(q["start"], q["end"], q["pickup"], q["dropoff"]) for q in quotes}

    prefixes, complete = [], []
    direct = None
    for quote in sorted(quotes, key=lambda q: (q["end"], q["start"], q["id"])):
        last = quote["end"]
        covers_end = last == end and quote["dropoff"] == trip["dropoff"]
        paths = [(*path, quote) for path in prefixes if _can_join(path[-1], quote, transitions)]
        if quote["start"] == start and quote["pickup"] == trip["pickup"]:
            if covers_end:
                direct = min([p for p in (direct, (quote,)) if p], key=_order)
            elif last < end:
                paths.append((quote,))
        if paths:
            best = _best_by_segment_count(paths) if by_segment_count else [min(paths, key=_order)]
            if covers_end:
                complete.extend(best)
            elif last < end:
                prefixes.extend(best)

    missing = {}
    for path in sorted(prefixes, key=_order):
        last = path[-1]
        key = (last["end"], end, last["dropoff"], trip["dropoff"])
        if key not in known and key not in missing:
            missing[key] = {
                "start": key[0].isoformat(), "end": trip["end"],
                "pickup": key[2], "dropoff": key[3], "partial_route": _display(path),
            }
    if verified_split:
        state = "verificada"
    elif complete:
        state = "encontrada"
    elif prefixes:
        state = "parcialmente_encontrada"
    else:
        state = "sin_ruta_por_tramos"
    return {
        "split_status": state,
        "observed_continuous": _display(direct) if direct else None,
        "observed_split": _display(min(complete, key=_order)) if complete else None,
        "missing_continuations": list(missing.values()),
        **({"observed_by_segment_count": [
            _display(path) for path in sorted(_best_by_segment_count(complete + ([direct] if direct else [])), key=len)
        ]} if by_segment_count else {}),
    }
