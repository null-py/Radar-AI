from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
from time import monotonic
from uuid import uuid4
from zoneinfo import ZoneInfo

from .agent import execute_search, skill_versions
from .evidence import MAX_AGE
from .input import read_request
from .model import amount, instant
from .providers.base import ProviderError

DAY = Decimal(86400)
MAX_COMBINATIONS = 31
VERSION = "0.2.1"


def build_plan(raw, now, *, require_driver_age=True):
    request = read_request(raw, now)
    if request.get("schema_version") != "2.0.0":
        raise ValueError("La optimización requiere una solicitud v2")
    settings = raw.get("optimization", {})
    if not isinstance(settings, dict):
        raise ValueError("Bloque optimization inválido")
    budget = settings.get("max_duration_seconds", 300)
    if type(budget) is not int or not 1 <= budget <= MAX_AGE:
        raise ValueError("El presupuesto global debe estar entre 1 y 1800 segundos")
    days_needed = settings.get("needed_days")
    if days_needed is not None and (type(days_needed) is not int or not 1 <= days_needed <= MAX_COMBINATIONS):
        raise ValueError("needed_days debe indicar entre 1 y 31 días de uso")
    itinerary = request["itinerary"]
    if require_driver_age and (itinerary["driver_age"] is None or not 30 <= itinerary["driver_age"] <= 70):
        raise ValueError("La prueba con recogida fija requiere una edad real entre 30 y 70 años")
    end = itinerary["dropoff"]
    zone = ZoneInfo(end["timezone"])
    pickup = instant(itinerary["pickup"]["date_time"])
    last = instant(end["date_time"])
    first_date = pickup.astimezone(zone).date()
    count = (last.date() - first_date).days
    if not 1 <= count <= MAX_COMBINATIONS:
        raise ValueError("La última devolución debe producir entre 1 y 31 fechas")
    first = first_date + timedelta(days=1)
    if "earliest_dropoff_date" in settings:
        raw_first = settings["earliest_dropoff_date"]
        if not isinstance(raw_first, str):
            raise ValueError("Indica la primera devolución como AAAA-MM-DD")
        first = date.fromisoformat(raw_first)
        if first.isoformat() != raw_first or not first_date < first <= last.date():
            raise ValueError("La primera devolución debe estar entre el día posterior a la recogida y la fecha límite")
    parent_id = request["search_id"]
    prefix = sha256(parent_id.encode()).hexdigest()[:16]
    combinations = []
    for index in range((last.date() - first).days + 1):
        day = first + timedelta(days=index)
        wall = datetime.combine(day, last.time())
        candidates = {wall.replace(tzinfo=zone, fold=fold).astimezone(timezone.utc) for fold in (0, 1)}
        if day == last.date():
            dropoff = last
        elif len(candidates) != 1:
            raise ValueError(f"Hora de devolución ambigua o inexistente en {day}")
        else:
            dropoff = candidates.pop().astimezone(zone)
        if dropoff <= pickup:
            raise ValueError("La devolución generada debe ser posterior a la recogida")
        combination = deepcopy(request)
        identifier = f"OPT-{prefix}-{day:%Y%m%d}"
        combination["search_id"] = identifier
        combination["itinerary"]["dropoff"]["date_time"] = dropoff.isoformat()
        seconds = duration_seconds(pickup, dropoff)
        combinations.append({"combination_id": identifier, "duration_seconds": str(seconds),
                             "request": combination})
    return {"request": request, "combinations": combinations,
            "max_duration_seconds": budget, "needed_days": days_needed}


def duration_seconds(pickup, dropoff):
    interval = dropoff.astimezone(timezone.utc) - pickup.astimezone(timezone.utc)
    return Decimal(interval.days * 86400 + interval.seconds) + Decimal(interval.microseconds) / 1_000_000


def save_optimization(plan, provider_factory, destination, *, demo=False,
                      environment=None, utc_now=lambda: datetime.now(timezone.utc)):
    from .report import save

    def archive_record(execution, record):
        folder = save(record, destination / "Combinaciones" / execution)
        return "../../" + folder.relative_to(destination).as_posix()

    run = run_optimization(plan, provider_factory, archive_record, demo=demo, utc_now=utc_now)
    if environment:
        run["environment"] = environment
    if demo:
        from .optimizer_demo import test_opt_001_passed

        run["evaluation"] = "PASS_SIMULADO" if test_opt_001_passed(run) else "FAIL"
    return run, save(run, destination)


def search_summary(combination, record, location):
    checkout = combination["request"]["itinerary"]["dropoff"]["date_time"]
    return {
        "combination_id": combination["combination_id"], "search_id": combination["request"]["search_id"],
        "dropoff": checkout, "duration_seconds": combination["duration_seconds"],
        "status": record["status"], "coverage": record["coverage"],
        "requests": record.get("requests", {"availability": 0, "details": 0, "retries": 0}),
        "counts": record["counts"], "offers_found": record["offers_found"], "errors": record["errors"],
        "duplicates_skipped": record.get("duplicates_skipped", 0),
        "captured_at": record.get("captured_at"), "source_search_url": record.get("source_search_url"),
        "execution_id": record["execution_id"], "record": location,
    }


def run_optimization(plan, provider_factory, archive_record, *, demo=False,
                     utc_now=lambda: datetime.now(timezone.utc), clock=monotonic):
    start = clock()
    now = utc_now()
    deadline = start + plan["max_duration_seconds"]
    run = {"agent": "Radar AI", "execution_id": f"RAD-{uuid4().hex}", "task": "rental_value_optimization",
           "version": VERSION, "date": now.astimezone(ZoneInfo("America/Santo_Domingo")).date().isoformat(),
           "started_at": now.isoformat(), "mode": "simulación" if demo else "api_autorizada",
           "input": plan["request"], "skill_versions": skill_versions(v2=True),
           "max_duration_seconds": plan["max_duration_seconds"], "needed_days": plan["needed_days"],
           "periods": [], "errors": [], "status": "completed"}
    verified = []
    for combination in plan["combinations"]:
        checkout = combination["request"]["itinerary"]["dropoff"]["date_time"]
        result = {"combination_id": combination["combination_id"], "search_id": combination["request"]["search_id"],
                  "dropoff": checkout, "duration_seconds": combination["duration_seconds"],
                  "status": "not_run"}
        run["periods"].append(result)
    if not demo and plan["request"]["source"]["mode"] != "authorized_api":
        raise ValueError("La optimización en directo requiere el modo authorized_api")
    try:
        provider = provider_factory()
    except ProviderError as exc:
        provider = None
        run["status"] = "incident"
        run["errors"].append({"stage": "expedia_adapter", "detail": exc.code})
    if provider is not None:
        for index, combination in enumerate(plan["combinations"]):
            remaining = deadline - clock()
            if remaining < 1:
                run["status"] = "partial"
                run["errors"].append({"stage": "optimizer", "detail": "Presupuesto global agotado"})
                break
            request = combination["request"]
            # Shorten the operational budget for each search without changing commercial filters.
            effective = {**request, "execution": {**request["execution"], "require_age_evidence": True,
                         "max_duration_seconds": min(request["execution"]["max_duration_seconds"], int(remaining))}}
            record = execute_search(lambda: effective, None, utc_now(), demo=demo,
                                    provider_factory=lambda: provider, utc_now=utc_now)
            location = archive_record(run["execution_id"], record)
            run["periods"][index] = search_summary(combination, record, location)
            if record["status"] in ("incident", "failed"):
                run["status"] = record["status"]
                run["errors"].extend({**item, "combination_id": combination["combination_id"]}
                                     for item in record["errors"])
                break
            if record["status"] == "partial":
                run["status"] = "partial"
            verified.extend((combination, offer) for offer in record["offers"]
                            if offer["status"] == "VERIFICADA")
    finished = utc_now()
    passenger_filter = "passengers" in plan["request"]["requirements"]
    comparable = [(combination, offer) for combination, offer in verified
                  if still_current(offer, finished, passenger_filter=passenger_filter)]
    run["excluded_after_expiry"] = len(verified) - len(comparable)
    if run["excluded_after_expiry"] and run["status"] == "completed":
        run["status"] = "partial"
    run["rankings"] = compare_values(comparable, plan["needed_days"])
    run["duration_seconds"] = round(clock() - start, 4)
    run["counts"] = {status: sum(period.get("counts", {}).get(status, 0) for period in run["periods"])
                     for status in ("VERIFICADA", "PENDIENTE", "DESCARTADA")}
    run["queries"] = {key: sum(period.get("requests", {}).get(key, 0) for period in run["periods"])
                      for key in ("availability", "details", "retries")}
    run["duplicates_skipped"] = sum(period.get("duplicates_skipped", 0) for period in run["periods"])
    run["coverage"] = {"planned": len(run["periods"]), "processed":
                       sum(period["status"] != "not_run" for period in run["periods"]),
                       "complete": sum(period["status"] == "completed" for period in run["periods"])}
    run["evaluation"] = "PENDIENTE_REVISION" if run["status"] == "completed" else "FAIL"
    return run


def still_current(offer, now, *, passenger_filter=False):
    from .v2 import REQUIRED_FIELDS

    cancellation = offer["checks"]["cancellation"]["value"]
    fields = REQUIRED_FIELDS | {"age"}
    if passenger_filter:
        fields.add("passengers")
    evidence_dates = (instant(offer["checks"][key]["evidence"]["observed_at"]) for key in fields)
    return (now < instant(cancellation["deadline"])
            and all(0 <= (now - seen).total_seconds() <= MAX_AGE for seen in evidence_dates))


def compare_values(verified, needed_days=None):
    candidates = []
    for combination, offer in verified:
        price = offer["checks"]["price"]["value"]
        category = offer["checks"]["category"]
        vehicle_code = (category["evidence"] or {}).get("source_data")
        days = Decimal(combination["duration_seconds"]) / DAY
        total = amount(price["total"])
        candidates.append((total, days, offer["priority"] != "PREFERIDA", {
            "combination_id": combination["combination_id"], "rate_id": offer["rate_id"],
            "dropoff": combination["request"]["itinerary"]["dropoff"]["date_time"],
            "provider": offer["provider"], "priority": offer["priority"], "currency": price["currency"],
            "category": category["value"], "vehicle_code": vehicle_code if isinstance(vehicle_code, str) else None,
            "vehicle_name": offer["checks"]["vehicle_name"]["value"],
            "passengers": offer["checks"]["passengers"]["value"],
            "deposit": offer["checks"]["deposit"]["value"], "local_charges": offer["checks"]["local_charges"]["value"],
            "mandatory_fees": offer["checks"]["mandatory_fees"]["value"],
            "cancellation_deadline": offer["checks"]["cancellation"]["value"]["deadline"],
            "payment": offer["checks"]["payment"]["value"]["method"],
        }))
    result = {"by_total": [], "by_daily": [], "by_increment": [], "context": None}
    if not candidates:
        return result
    if len({row[3]["currency"] for row in candidates}) != 1:
        raise ValueError("Las tarifas comparadas deben compartir moneda")

    def total_key(row):
        return row[0], row[2], row[1], row[3]["rate_id"]

    candidates.sort(key=total_key)
    baseline_price, baseline_days = candidates[0][:2]
    by_duration = {}
    for total, days, preferred, row in candidates:
        row.update(total=str(total), days=precision(days), average_daily=precision(total / days),
                   price_difference=str(total - baseline_price), additional_days=precision(days - baseline_days),
                   marginal_from_cheapest=(precision((total - baseline_price) / (days - baseline_days))
                                           if days > baseline_days else None))
        by_duration.setdefault(days, (total, row))
    result["by_total"] = [row for _, _, _, row in candidates]
    result["by_daily"] = [row[3] for row in sorted(candidates, key=lambda row: (row[0] / row[1], total_key(row)))]
    durations = sorted(by_duration)
    increments = []
    for start, end in zip(durations, durations[1:]):
        old, origin = by_duration[start]
        new, target = by_duration[end]
        difference, added = new - old, end - start
        increments.append((difference / added, {
            "from": origin, "to": target, "price_difference": str(difference),
            "additional_days": precision(added), "marginal_daily": precision(difference / added),
        }))
    increments.sort(key=lambda item: item[0])
    result["by_increment"] = [item for _, item in increments]
    if needed_days is not None:
        result["context"] = next((row for _, days, _, row in candidates if days >= needed_days), None)
    return result


def precision(number):
    return str(number.quantize(Decimal("0.0001")))
