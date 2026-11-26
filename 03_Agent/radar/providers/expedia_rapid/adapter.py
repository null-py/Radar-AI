from datetime import datetime, timezone
from time import monotonic

from ..base import ProviderError
from ...model import instant
from .client import AVAILABILITY
from .mapper import make_rate, obj, rate_record
from .search import search_params


def remaining(deadline, clock):
    budget = deadline - clock()
    if budget <= 0:
        raise ProviderError("rapid_time_limit", stop=True)
    return min(budget, 15)


class ExpediaRapid:
    def __init__(self, client, profile, sales_channel="agent_tool", *,
                 clock=monotonic, utc_now=lambda: datetime.now(timezone.utc)):
        self.client = client
        self.profile = profile
        self.sales_channel = sales_channel
        self.clock = clock
        self.utc_now = utc_now

    def capture(self, request):
        ref = self.client.origin + AVAILABILITY
        limits = request["execution"]
        deadline = self.clock() + limits["max_duration_seconds"]
        batch = {"schema_version": "2.0.0", "search_id": request["search_id"],
                 "source": "expedia", "source_search_url": ref,
                 "coverage": {"status": "partial", "reason": "rapid_availability_not_completed"},
                 "offers": [], "provider_errors": [],
                 "duplicates_skipped": 0,
                 "requests": {"availability": 0, "details": 0, "retries": 0}}
        try:
            params = search_params(request, self.profile, self.sales_channel)
            timeout = remaining(deadline, self.clock)
            batch["requests"]["availability"] += 1
            response = self.client.availability(params, timeout)
            rows = response.get("value") if isinstance(response, dict) else response
            if not isinstance(rows, list):
                raise ProviderError("rapid_availability_shape", stop=True)
            self.collect(batch, rows, request, deadline, ref)
            capped = len(rows) >= limits["max_offers"]
            more = isinstance(response, dict) and bool(response.get("next") or response.get("links"))
            if capped or more or batch["provider_errors"]:
                reason = ("rapid_result_limit" if capped else "rapid_additional_results"
                          if more else "rapid_detail_errors")
                batch["coverage"] = {"status": "partial", "reason": reason}
            else:
                batch["coverage"] = {"status": "completed", "reason": "rapid_returned_set_processed"}
        except ProviderError as exc:
            batch["incident"] = exc.code
            batch["coverage"]["reason"] = exc.code
        batch["captured_at"] = self.utc_now().isoformat()
        return batch

    def collect(self, batch, rows, request, deadline, ref):
        consecutive = 0
        seen = set()
        for candidate in rows[:request["execution"]["max_offers"]]:
            try:
                rental_id = obj(candidate).get("car_rental_id")
                if not isinstance(rental_id, str) or not rental_id:
                    raise ProviderError("rapid_missing_rate_id")
                if rental_id in seen:
                    batch["duplicates_skipped"] += 1
                    continue
                link = obj(candidate.get("links")).get("details")
                url = self.client.detail_url(link, rental_id)
                expires = link.get("expires")
                if expires:
                    try:
                        expired = instant(expires) <= self.utc_now()
                    except ValueError:
                        raise ProviderError("rapid_detail_expiry_invalid") from None
                    if expired:
                        raise ProviderError("rapid_http_410")
                timeout = remaining(deadline, self.clock)
                batch["requests"]["details"] += 1
                details = self.client.get(url, timeout)
                batch["offers"].append(make_rate(request, candidate, details, self.utc_now(), ref))
            except ProviderError as exc:
                batch["provider_errors"].append(exc.code)
                if exc.code == "rapid_http_410":
                    item = rate_record(rental_id, self.utc_now(), ref)
                    item["uncertainty_code"] = "rapid_http_410"
                    batch["offers"].append(item)
                    seen.add(rental_id)
                    consecutive = 0
                    continue
                consecutive += 1
                if exc.stop or consecutive >= request["execution"]["max_consecutive_errors"]:
                    raise
            else:
                seen.add(rental_id)
                consecutive = 0
