"""Query missing itinerary intervals via the authorized Expedia adapter."""

from copy import deepcopy
from hashlib import sha256
from zoneinfo import ZoneInfo

from .input import read_request
from .model import instant
from .optimizer import MAX_COMBINATIONS, build_plan, duration_seconds, save_optimization


def interval_plan(trip, discovery, missing_intervals, raw_request, now, limit):
    if not 1 <= limit <= MAX_COMBINATIONS:
        raise ValueError("El límite de tramos debe estar entre 1 y 31")
    template = deepcopy(raw_request)
    template["requirements"] = {
        **template.get("requirements", {}),
        "passengers": {"min": trip.get("min_seats", 2), "max": trip.get("max_seats", 5)},
    }
    ready = build_plan(template, now)
    request = ready["request"]
    if request["source"]["mode"] != "authorized_api" or not request["source"]["country_code"]:
        raise ValueError("La consulta requiere Rapid autorizado y un país de venta confirmado")
    if trip["currency"] != request["source"]["currency"]:
        raise ValueError("La moneda del viaje debe coincidir con la solicitud de Rapid")

    pickup, dropoff = (request["itinerary"][key] for key in ("pickup", "dropoff"))
    def places(stop):
        return {stop.get("airport_code"), stop.get("location_id"), stop.get("name")} - {None, ""}

    if (not pickup.get("location_id") or pickup["location_id"] != dropoff.get("location_id")
            or trip["pickup"] not in places(pickup)
            or trip["dropoff"] not in places(dropoff)
            or instant(trip["start"]) != instant(pickup["date_time"])
            or instant(trip["end"]) != instant(dropoff["date_time"])):
        raise ValueError("Rapid debe usar las fechas y la misma sucursal del itinerario solicitado")

    queue = []
    if not discovery["observed_continuous"]:
        queue.append({"start": trip["start"], "end": trip["end"]})
    queue.extend(item for item in discovery["missing_continuations"]
                 if item["pickup"] in places(pickup) and item["dropoff"] in places(dropoff))
    queue.extend(missing_intervals)
    combinations, used = [], set()
    for item in queue:
        start, end = (instant(item[key]) for key in ("start", "end"))
        if not instant(trip["start"]) <= start < end <= instant(trip["end"]) or (start, end) in used:
            continue
        used.add((start, end))
        search = deepcopy(request)
        for stop, date in (("pickup", start), ("dropoff", end)):
            data = search["itinerary"][stop]
            data["date_time"] = date.astimezone(ZoneInfo(data["timezone"])).isoformat()
        pickup_at, dropoff_at = (search["itinerary"][key]["date_time"] for key in ("pickup", "dropoff"))
        digest = sha256(f"{request['search_id']}|{pickup_at}|{dropoff_at}".encode()).hexdigest()[:24]
        search["search_id"] = f"TRAMO-{digest}"
        read_request(search, now)
        combinations.append({"combination_id": search["search_id"], "request": search,
                             "duration_seconds": str(duration_seconds(start, end))})
        if len(combinations) == limit:
            break
    return {**ready, "combinations": combinations}


def fetch_intervals(plan, trip, provider_factory, destination):
    run, folder = save_optimization(plan, provider_factory, destination, environment="api.ean.com")
    by_id = {item["combination_id"]: item["request"]["itinerary"] for item in plan["combinations"]}
    observations = []
    for offer in run["rankings"]["by_total"]:
        itinerary = by_id[offer["combination_id"]]
        observations.append({
            "id": f"{offer['combination_id']}-{offer['rate_id']}",
            "start": itinerary["pickup"]["date_time"], "end": itinerary["dropoff"]["date_time"],
            "pickup": trip["pickup"], "dropoff": trip["dropoff"], "source": str(folder),
            "provider": offer["provider"], "vehicle_name": offer["vehicle_name"], "source_row": offer["rate_id"],
            "total": offer["total"],
        })
    return {"status": run["status"], "coverage": run["coverage"], "record": str(folder)}, observations
