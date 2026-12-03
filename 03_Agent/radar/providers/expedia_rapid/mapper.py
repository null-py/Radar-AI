import re
from datetime import datetime, timezone
from hashlib import sha256
from zoneinfo import ZoneInfo

from ..base import ProviderError
from ...model import amount, identifier, instant, label, matches


def obj(value):
    return value if isinstance(value, dict) else {}


def local_time(raw, zone):
    if not isinstance(raw, str) or "T" not in raw:
        raise ValueError("Hora local ausente")
    value = datetime.fromisoformat(raw)
    if value.utcoffset() is not None:
        return value.isoformat()
    tz = ZoneInfo(zone)
    first, second = (value.replace(tzinfo=tz, fold=fold) for fold in (0, 1))
    if first.utcoffset() != second.utcoffset():
        raise ValueError("Hora local ambigua o inexistente")
    return first.isoformat()


def cancellation(penalties, pickup, now):
    if not isinstance(penalties, list) or not penalties:
        return None
    zone = pickup["timezone"]
    pickup_at = instant(pickup["date_time"])
    starts, explicit_free_ends = [], []
    for item in penalties:
        item = obj(item)
        amounts = [amount(str(item[key]).removesuffix("%")) for key in ("amount", "percent")
                   if item.get(key) is not None]
        if not amounts:
            return None
        start = instant(local_time(item["start"], zone)) if item.get("start") else None
        end = instant(local_time(item["end"], zone)) if item.get("end") else pickup_at
        if start is not None and start >= end:
            return None
        if end <= now:
            continue
        if any(amounts):
            if start is None or start <= now:
                return {"free": False}
            starts.append(start)
        elif start is None or start <= now:
            explicit_free_ends.append(end)
    deadlines = starts + explicit_free_ends
    if not deadlines:
        return None
    return {"free": True, "deadline": min(*deadlines, pickup_at).isoformat()}


def money(raw, key="request_currency"):
    value = obj(obj(raw).get(key))
    if not label(value.get("value")) or not label(value.get("currency")):
        return None
    amount(value["value"])
    return {k: value[k] for k in ("value", "currency")}


def derive(field, data, request, now):
    itinerary = request["itinerary"]
    if field in ("pickup", "return"):
        endpoint = itinerary["pickup" if field == "pickup" else "dropoff"]
        return local_time(data, endpoint["timezone"])
    if field in ("pickup_location", "dropoff_location"):
        endpoint = itinerary["pickup" if field == "pickup_location" else "dropoff"]
        return location(data, endpoint)
    if field in ("company", "mileage", "fuel", "local_charges", "vehicle_name"):
        return data if label(data) else None
    if field == "transmission":
        if isinstance(data, str) and re.fullmatch(r"[A-Z]{4}", data):
            return {"A": "automatic", "B": "automatic", "D": "automatic",
                    "M": "manual", "N": "manual", "C": "manual"}.get(data[2])
        return None
    if field == "category":
        if isinstance(data, str) and re.fullmatch(r"[A-Z]{4}", data):
            return data[0]
        return None
    if field == "passengers":
        return data if type(data) is int and 1 <= data <= 99 else None
    if field in ("luggage", "doors"):
        keys = ("small", "large") if field == "luggage" else ("min", "max")
        values = {key: obj(data).get(key) for key in keys}
        if all(type(count) is int and 0 <= count <= 99 for count in values.values()):
            return values
        return None
    if field == "restrictions":
        if not isinstance(data, list):
            return None
        rules = [{key: item[key] for key in ("title", "statement") if label(item.get(key))}
                 for item in map(obj, data[:100])]
        return [rule for rule in rules if rule] or None
    if field == "cancellation":
        return cancellation(data, itinerary["pickup"], now)
    if field == "payment":
        merchant = obj(data).get("merchant_of_record")
        due = obj(obj(data).get("due_at_booking"))
        amounts = [amount(item) for item in due.values() if item is not None]
        if any(amounts):
            return {"method": "prepay", "mandatory_prepayment": True, "collector": merchant}
        if merchant == "vendor" and amounts:
            return {"method": "at_pickup", "mandatory_prepayment": False, "collector": merchant}
        return None
    if field == "price":
        total = money(obj(data).get("inclusive"))
        if not total:
            return None
        return {"total": total["value"], "currency": total["currency"],
                "includes_mandatory_charges": not label(data.get("road_tax_disclaimer"))}
    if field == "availability":
        return True if data == 200 else None
    if field == "deposit":
        deposit = money(data, "billable_currency")
        if deposit:
            return {"required": amount(deposit["value"]) > 0, "amount": deposit["value"],
                    "currency": deposit["currency"]}
    if field == "insurance":
        return data if isinstance(data, dict) and data else None
    if field == "age":
        return age_terms(data)
    if field == "mandatory_fees":
        return fee_breakdown(data)
    return None


def age_terms(data):
    if not isinstance(data, list) or not data:
        return None
    bounds = {}
    for term in data:
        if not isinstance(term, str):
            return None
        match = re.fullmatch(r"(minimum|maximum) (?:driver )?age\s*:\s*([0-9]{1,3})(?: years(?: old)?)?\.?",
                             term.strip(), re.IGNORECASE)
        if not match:
            return None
        key, value = match[1].lower(), int(match[2])
        if not 1 <= value <= 120 or (key in bounds and bounds[key] != value):
            return None
        bounds[key] = value
    return bounds if "minimum" in bounds else None


def age_policy_text(details):
    titles = {"driver age", "driver age requirements", "age requirements", "minimum driver age",
              "maximum driver age"}
    terms = []
    for item in details.get("rules_and_restrictions") or []:
        item = obj(item)
        title, raw = item.get("title"), item.get("statement")
        if label(title) and title.strip().casefold() in titles and label(raw):
            clauses = [term.strip() for term in raw.replace("<p>", "").split("</p>") if term.strip()]
            if len(clauses) == 1 and re.fullmatch(r"[0-9]{1,3}(?: years(?: old)?)?\.?", clauses[0]):
                clauses = [title + ": " + clauses[0]]
            terms.extend(clauses)
    return terms


def fee_breakdown(raw):
    if not isinstance(raw, list):
        return None
    fees = []
    for item in raw:
        item = obj(item)
        if not all(label(item.get(key)) for key in ("type", "value", "currency")):
            return None
        amount(item["value"])
        fees.append({key: item[key] for key in ("type", "value", "currency")})
    return fees


def rate_identity(rental_id):
    return "RATE-" + sha256(rental_id.encode()).hexdigest()[:32]


def make_rate(request, candidate, details, observed_at, reference):
    if not isinstance(details, dict) or not details:
        raise ProviderError("rapid_detail_shape")
    rental_id = candidate["car_rental_id"]
    rate_id = rate_identity(rental_id)
    vendor, original = (obj(item.get("vendor")) for item in (details, candidate))
    if any(label(original.get(key)) and label(vendor.get(key))
           and not matches(original[key], vendor[key]) for key in ("id", "name")):
        raise ProviderError("rapid_vendor_identity_changed", stop=True)
    code = details.get("acriss_code")
    if label(code) and label(candidate.get("acriss_code")) and code != candidate["acriss_code"]:
        raise ProviderError("rapid_vehicle_identity_changed", stop=True)
    rate = obj(details.get("rate"))
    pricing = obj(rate.get("pricing"))
    totals = obj(pricing.get("totals"))
    locations = obj(details.get("locations"))
    due = obj(totals.get("due_at_booking"))
    data = {
        "company": vendor.get("name"), "category": code, "transmission": code,
        "vehicle_name": details.get("description"),
        "passengers": details.get("number_of_passengers"),
        "luggage": details.get("luggage_count"),
        "doors": details.get("number_of_doors"),
        "restrictions": details.get("rules_and_restrictions"),
        "pickup_location": location_data(locations.get("pickup")),
        "dropoff_location": location_data(locations.get("dropoff")),
        "pickup": details.get("pickup_time"), "return": details.get("dropoff_time"),
        "cancellation": details.get("cancel_penalties"),
        "payment": {"merchant_of_record": rate.get("merchant_of_record"),
                    "due_at_booking": {key: obj(due.get(key)).get("value")
                                       for key in ("request_currency", "billable_currency")}},
        "price": {"inclusive": totals.get("inclusive"), "road_tax_disclaimer":
                  details.get("road_tax_disclaimer") or candidate.get("road_tax_disclaimer")},
        "availability": 200, "deposit": pricing.get("refundable_security_deposit"),
        "mileage": details.get("mileage_tracking"), "fuel": details.get("fuel_level"),
        "insurance": insurance(details.get("insurance_coverage")),
        "local_charges": details.get("road_tax_disclaimer"),
        "age": age_policy_text(details),
        "mandatory_fees": pricing.get("fees"),
    }
    claims = {}
    for field, item in data.items():
        try:
            value = derive(field, item, request, observed_at)
        except (ValueError, TypeError, OverflowError):
            continue
        if value is not None:
            claims[field] = {"value": value, "evidence": {
                "url": reference, "observed_at": observed_at.isoformat(), "rate_id": rate_id,
                "search_id": request["search_id"], "scope": "rate",
                "kind": "rapid_structured", "source_data": item,
            }}
    return {**rate_record(rental_id, observed_at, reference),
            "provider_id": vendor["id"] if identifier(vendor.get("id")) else None, "claims": claims}


def rate_record(rental_id, observed_at, reference):
    rate_id = rate_identity(rental_id)
    return {"offer_id": "EXP-" + rate_id.removeprefix("RATE-"), "rate_id": rate_id,
            "provider_id": None, "vehicle_id": None, "url": reference,
            "observed_at": observed_at.isoformat(), "claims": {}}


def location(raw, expected):
    value = obj(raw)
    if "airport_code" in expected:
        if value.get("type") == "non_airport":
            return "non_airport"
        return value.get("airport_code")
    return value.get("name")


def location_data(raw):
    return {key: value for key, value in obj(raw).items()
            if key in {"type", "airport_code", "name"} and label(value)}


def insurance(raw):
    included = obj(obj(raw).get("included"))
    return {key: {field: product[field] for field in ("description", "deductible") if field in product}
            for key, product in included.items() if isinstance(product, dict)}
