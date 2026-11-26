import io
import json
from copy import deepcopy
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlsplit

from .providers.expedia_rapid import ExpediaRapid, RapidClient
from .source import read_json

DEMO_NOW = datetime(2026, 11, 25, 21, tzinfo=timezone.utc)

SCENARIOS = {
    "2026-12-30": (("A", "90.00", "confirmed"),),
    "2027-01-04": (("UNKNOWN-AGE", "80.00", "pending"),),
    "2027-01-07": (("MANUAL", "50.00", "manual"),),
    "2027-01-10": (("B", "95.00", "confirmed"), ("B-PREPAY", "88.00", "prepay")),
    "2027-01-20": (("C", "160.00", "confirmed"),),
}


def demo_request(fixtures):
    request = read_json(fixtures / "test-opt-001.json")
    request["itinerary"]["driver_age"] = 40
    request["source"]["country_code"] = "US"
    return request


class SyntheticResponses:
    def __init__(self, sample):
        self.sample = sample
        self.details = {}

    def open(self, request, *, timeout):
        url = urlsplit(request.full_url)
        if url.path == "/v2/cars/availability":
            params = parse_qs(url.query)
            start = params["pickup_time"][0]
            end = params["dropoff_time"][0]
            response = self.availability(start, end)
        else:
            response = self.details[url.path.split("/")[3]]
        return io.BytesIO(json.dumps(response).encode())

    def availability(self, start, end):
        rows = []
        day = datetime.fromisoformat(end).date().isoformat()
        for key, price, variant in SCENARIOS.get(day, ()):
            detail = deepcopy(self.sample)
            detail.update(pickup_time=start, dropoff_time=end)
            detail["rate"]["pricing"]["totals"]["inclusive"]["request_currency"]["value"] = price
            if variant != "pending":
                detail["rules_and_restrictions"] = [{
                    "title": "Driver age requirements",
                    "statement": "<p>Minimum driver age: 21 years.</p><p>Maximum driver age: 75 years.</p>",
                }]
            if variant == "manual":
                detail["acriss_code"] = "CCMR"
            if variant == "prepay":
                detail["rate"]["pricing"]["totals"]["due_at_booking"]["request_currency"]["value"] = "20.00"
            self.details[key] = detail
            rows.append({"car_rental_id": key, "vendor": detail["vendor"], "description": detail["description"],
                         "links": {"details": {"method": "GET",
                                               "href": f"/v2/cars/{key}/details?token=synthetic-opt"}}})
        return rows + rows[:1] if day == "2026-12-30" else rows


def demo_provider(sample, utc_now):
    return ExpediaRapid(RapidClient("test.ean.com", "synthetic-opt", opener=SyntheticResponses(sample)),
                        "synthetic", utc_now=utc_now)


def test_opt_001_passed(run):
    rankings = run["rankings"]
    steps = rankings["by_increment"]
    return (
        run["status"] == "completed"
        and run["coverage"]["complete"] == run["coverage"]["planned"]
        and run["queries"]["availability"] == run["coverage"]["planned"]
        and run["duplicates_skipped"] == 1
        and run["counts"] == {"VERIFICADA": 3, "PENDIENTE": 1, "DESCARTADA": 2}
        and [row["total"] for row in rankings["by_total"]] == ["90.00", "95.00", "160.00"]
        and bool(rankings["by_daily"])
        and rankings["by_daily"][0]["average_daily"] == "4.5238"
        and [(step["price_difference"], step["additional_days"], step["marginal_daily"]) for step in steps]
        == [("5.00", "11.0000", "0.4545"), ("65.00", "10.0000", "6.5000")]
    )
