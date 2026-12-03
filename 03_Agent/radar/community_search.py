"""Search independent car sources concurrently and archive rate-scoped evidence."""

import json
import os
import re
import tempfile
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from time import monotonic
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .providers.community_cars import (
    CHEAPCARRENT, KTEMIA, OCTOTRIP, SourceError, cheapcarrent, ktemia, now, octotrip,
)

SOURCES = {"ktemia": ktemia, "octotrip": octotrip, "cheapcarrent": cheapcarrent}
REFERENCES = {"ktemia": KTEMIA + "/cars/results", "octotrip": OCTOTRIP, "cheapcarrent": CHEAPCARRENT}
DEFAULT_RECORDS = Path(__file__).resolve().parents[2] / "04_Logs" / "AGENT_Radar" / "FuentesDeAutos"
HOURS_IN_TERMS = re.compile(r"cancel for free up to (\d{1,4}) hours before pick-up\.?", re.IGNORECASE)


@dataclass(frozen=True)
class RentalSearch:
    airport: str
    pickup_date: str
    dropoff_date: str
    pickup_time: str
    dropoff_time: str
    currency: str
    market: str | None = None
    driver_age: int | None = None
    timezone: str | None = None

    def __post_init__(self):
        for value, pattern in ((self.airport, r"[A-Z]{3}"), (self.currency, r"[A-Z]{3}"),
                               (self.pickup_date, r"[0-9]{4}-[0-9]{2}-[0-9]{2}"),
                               (self.dropoff_date, r"[0-9]{4}-[0-9]{2}-[0-9]{2}"),
                               (self.pickup_time, r"[0-9]{2}:[0-9]{2}"),
                               (self.dropoff_time, r"[0-9]{2}:[0-9]{2}")):
            if not isinstance(value, str) or not re.fullmatch(pattern, value):
                raise ValueError("Revisa aeropuerto IATA, moneda, fechas y horas.")
        if self.market is not None and (
            not isinstance(self.market, str) or not re.fullmatch(r"[A-Z]{2}", self.market)
        ):
            raise ValueError("El mercado debe ser un código de país de dos letras.")
        if self.driver_age is not None and (type(self.driver_age) is not int or not 1 <= self.driver_age <= 120):
            raise ValueError("La edad debe estar entre 1 y 120 años.")
        pickup, dropoff = self.moment("pickup"), self.moment("dropoff")
        if pickup.date() < datetime.now(ZoneInfo("America/Santo_Domingo")).date() or dropoff <= pickup:
            raise ValueError("La recogida debe ser actual o futura y la devolución posterior.")

    def moment(self, part):
        day = getattr(self, f"{part}_date")
        hour = getattr(self, f"{part}_time")
        try:
            moment = datetime.fromisoformat(day + "T" + hour)
            if self.timezone is None:
                return moment
            zone = ZoneInfo(self.timezone)
            local = moment.replace(tzinfo=zone)
            if local.utcoffset() != local.replace(fold=1).utcoffset():
                raise ValueError
            return local
        except (ValueError, TypeError, ZoneInfoNotFoundError) as exc:
            raise ValueError("Revisa las fechas, las horas locales y la zona horaria.") from exc

    @property
    def calendar_days(self):
        return (date.fromisoformat(self.dropoff_date) - date.fromisoformat(self.pickup_date)).days


def compare(actual, expected):
    return "pendiente" if actual is None else "cumple" if actual == expected else "incumple"


def cancellation_deadline(fields, search):
    if not fields.get("free_cancellation") or not search.timezone:
        return None
    cutoff = fields.get("cancellation_hours")
    candidates = {int(match[1]) for item in fields.get("cancellation_terms") or []
                  if (match := HOURS_IN_TERMS.fullmatch(item.strip()))}
    if cutoff is not None:
        candidates.add(cutoff)
    if len(candidates) != 1:
        return None
    pickup = search.moment("pickup")
    deadline = pickup.astimezone(timezone.utc) - timedelta(hours=next(iter(candidates)))
    return deadline.astimezone(pickup.tzinfo).isoformat()


def record_offer(source, raw, search, search_id, occurrence, effective):
    identity = raw.get("identity")
    fingerprint = json.dumps([source, search_id, identity if isinstance(identity, str) else None, occurrence])
    offer_id = sha256(fingerprint.encode()).hexdigest()[:24]
    fields = {key: value for key, value in raw["fields"].items() if value is not None}
    observed = raw["observed_at"]
    stage = raw["stage"]
    ref = KTEMIA + "/cars/details" if source == "ktemia" and stage == "details" else REFERENCES[source]
    deadline = cancellation_deadline(fields, search)
    payable, advance, total = (fields.get(key) for key in ("pay_later", "pay_now", "total"))
    prepay = fields.get("payment_type") == "PREPAY" or (advance and Decimal(advance["amount"]) > 0)
    pay_at_pickup = "incumple" if prepay else "pendiente"
    if (not prepay and total and advance and payable and advance["currency"] == total["currency"]
            and payable["currency"] == total["currency"] and Decimal(advance["amount"]) == 0
            and Decimal(payable["amount"]) == Decimal(total["amount"])):
        pay_at_pickup = "cumple"
    free = fields.get("free_cancellation")
    cancellation = "incumple" if free is False else "pendiente"
    if deadline:
        cancellation = ("cumple" if datetime.fromisoformat(deadline) > datetime.fromisoformat(observed)
                        else "incumple")
    passengers = fields.get("passengers")
    constraints = {
        "transmission": compare(fields.get("transmission"), "automatic"),
        "passengers": "pendiente" if passengers is None else "cumple" if 2 <= passengers <= 5 else "incumple",
        "pickup_airport": compare(fields.get("pickup_airport"), search.airport),
        "dropoff_airport": compare(fields.get("dropoff_airport"), search.airport),
        "currency": compare(total["currency"] if total else None, search.currency),
        "payment_at_pickup": pay_at_pickup,
        "free_cancellation_with_deadline": cancellation,
        # These discovery APIs do not supply an independently confirmed, held quote.
        "availability_and_required_fees": "pendiente",
    }
    verification = "descartada" if "incumple" in constraints.values() else "pendiente"
    return {"offer_id": offer_id, "upstream_offer_id": raw.get("upstream_offer_id"),
            "source": source, "observed_at": observed, "stage": stage, "verification": verification,
            "seller": fields.get("seller"), "vehicle": fields.get("vehicle"), "total": total,
            "provisional_age": search.driver_age is None or search.driver_age != (effective or {}).get("driver_age"),
            "cancellation_deadline": deadline, "checks": constraints,
            "evidence": {key: {"value": value, "source": source, "reference": ref,
                                "observed_at": observed, "offer_id": offer_id}
                         for key, value in fields.items()}}


def run_search(search, adapters=None):
    started = monotonic()
    search_id = uuid4().hex
    adapters = SOURCES if adapters is None else adapters

    def query(item):
        source, adapter = item
        begin = monotonic()
        try:
            result = adapter(search)
            effective = result.get("effective")
            offers = [record_offer(source, raw, search, search_id, position, effective)
                      for position, raw in enumerate(result["offers"])]
            offers.sort(key=lambda row: (
                row["verification"] == "descartada",
                Decimal(row["total"]["amount"]) if row["total"] and row["total"]["currency"] == search.currency
                else Decimal("Infinity"),
            ))
            result["offers"] = offers
        except SourceError as exc:
            result = {"status": exc.status, "reason": exc.reason, "coverage": "none",
                      "offers": [], "reported": None, "effective": None}
        except (TypeError, ValueError, KeyError, ArithmeticError, OverflowError):
            result = {"status": "unavailable", "reason": "invalid_response", "coverage": "none",
                      "offers": [], "reported": None, "effective": None}
        result.update(source=source, reference=REFERENCES[source], elapsed_seconds=round(monotonic() - begin, 3),
                      returned=len(result["offers"]))
        return result

    pool = ThreadPoolExecutor(max_workers=len(adapters))
    try:
        jobs = {source: pool.submit(query, (source, adapter)) for source, adapter in adapters.items()}
        finished, _ = wait(jobs.values(), timeout=32)
        sources = [
            job.result() if job in finished else
            {"source": source, "reference": REFERENCES[source], "status": "unavailable",
             "reason": "timeout", "coverage": "none", "offers": [], "reported": None,
             "effective": None, "elapsed_seconds": 32, "returned": 0}
            for source, job in jobs.items()
        ]
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    return {"search_id": search_id, "requested": asdict(search), "finished_at": now(), "mode": "readonly_search",
            "elapsed_seconds": round(monotonic() - started, 3), "sources": sources}


def archive(result, destination=DEFAULT_RECORDS):
    root = Path(destination)
    root.mkdir(parents=True, exist_ok=True)
    path = root / (result["search_id"] + ".json")
    with tempfile.TemporaryDirectory(dir=root) as staging:
        draft = Path(staging) / "search.json"
        draft.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        os.replace(draft, path)
    return path
