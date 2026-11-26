from collections import Counter, defaultdict
from datetime import date

from .model import label
from .source import read_json

SKILLS = {
    "expedia_adapter": "expedia_adapter", "validator": "search_input",
    "offer_extractor": "offer_extractor", "search_engine": "rental_search",
    "cancellation": "cancellation_checker", "payment": "payment_checker",
    "price": "price_analyzer", "availability": "availability_checker",
    "transmission": "vehicle_filter", "company": "offer_extractor",
    "pickup": "date_validator", "return": "date_validator",
    "pickup_location": "location_resolver", "dropoff_location": "location_resolver",
}
FIELDS = set(SKILLS) - {"expedia_adapter", "validator", "offer_extractor", "search_engine"}


def summarize(root, start, end):
    days = defaultdict(Counter)
    opportunities = defaultdict(set)
    providers = defaultdict(Counter)
    versions = defaultdict(Counter)
    skills = Counter()
    unreadable = 0
    executions = 0
    for path in sorted(root.glob("????-??-??/RAD-*/execution.json")):
        try:
            day = date.fromisoformat(path.parent.parent.name)
            if not start <= day <= end:
                continue
            run = read_json(path)
            if not isinstance(run, dict) or run.get("agent") != "Radar AI":
                raise ValueError("Registro inválido")
        except (OSError, ValueError, RecursionError):
            unreadable += 1
            continue
        executions += 1
        key = day.isoformat()
        for error in run.get("errors", []):
            event = f"{error['stage']}:{error['detail']}" if error["stage"] == "expedia_adapter" else error["stage"]
            days[key][event] += 1
            skills[SKILLS.get(error["stage"], error["stage"])] += 1
        collect_fields(run, key, days, opportunities, providers, versions, skills)
    occurrences = Counter()
    for events in days.values():
        occurrences.update(events)
    recurrent = {}
    for event in occurrences:
        dates = sorted(day for day, counts in days.items() if counts[event])
        if len(dates) > 1:
            recurrent[event] = {
                "dates": dates, "count": occurrences[event],
                "reappeared_after_evaluated_gap": any(
                    day not in dates and dates[0] < day < dates[-1] for day in opportunities[event]
                ),
            }
    return {"from": start.isoformat(), "to": end.isoformat(), "executions": executions,
            "by_day": dict(days), "skills": dict(skills), "providers": dict(providers),
            "by_skill_version": dict(versions), "recurrent": recurrent, "unreadable": unreadable}


def collect_fields(run, key, days, opportunities, providers, versions, skills):
    for offer in run.get("offers", []):
        company = offer["checks"].get("company", {})
        name = offer.get("provider") or company.get("value")
        if not label(name):
            name = "SIN_IDENTIFICAR"
        providers[name]["offers"] += 1
        for field, result in offer["checks"].items():
            if field not in FIELDS:
                continue
            if field == "price" and run.get("schema_version") == "2.0.0" and run["input"]["itinerary"]["driver_age"] is None:
                continue
            skill = SKILLS[field]
            version = run.get("skill_versions", {}).get(skill, "sin_version")
            counter = versions[f"{skill}@{version}"]
            counter["checks"] += 1
            event = field + ":sin_confirmar"
            opportunities[event].add(key)
            if result["state"] == "sin_confirmar":
                days[key][event] += 1
                skills[skill] += 1
                counter["unconfirmed"] += 1
                providers[name]["unconfirmed"] += 1
