"""Read-only search transports for Ktemia, OctoTrip and CheapCarRent."""

import json
import os
import ssl
from collections import Counter
from datetime import datetime, timezone
from http.client import HTTPException
from pathlib import Path
from time import monotonic
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPSHandler, HTTPRedirectHandler, Request, build_opener

from ..evidence import clean_text
from ..model import amount

KTEMIA = "https://api.ktemia.com"
OCTOTRIP = "https://mcp.octotrip.app/rental-cars/mcp"
CHEAPCARRENT = "https://cheapcarent.com/api/v1/public/search"
MAX_RESPONSE = 2 * 1024 * 1024
AIRPORT_NAMES = {"VCE": "Venice Marco Polo Airport"}
KTEMIA_DETAILS_LIMIT = 3


def now():
    return datetime.now(timezone.utc).isoformat()


def obj(data):
    return data if isinstance(data, dict) else {}


def text(data):
    return clean_text(data.strip())[:240] if isinstance(data, str) and data.strip() else None


def records(data):
    if not isinstance(data, list) or any(not isinstance(item, dict) for item in data):
        raise SourceError("unavailable", "invalid_response")
    return data


def money(value, currency):
    if type(value) not in (str, int, float) or not isinstance(currency, str):
        return None
    if len(currency) != 3 or not (currency.isascii() and currency.isalpha()):
        return None
    try:
        return {"amount": str(amount(str(value))), "currency": currency.upper()}
    except (ValueError, ArithmeticError):
        return None


def pair(value):
    value = obj(value)
    return money(value.get("amount"), value.get("currency"))


def seats(value):
    return value if type(value) is int and 1 <= value <= 99 else None


def flag(value):
    return value if type(value) is bool else None


class SourceError(RuntimeError):
    def __init__(self, status, reason):
        super().__init__(reason)
        self.status = status
        self.reason = reason


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


class Transport:
    def __init__(self, seconds=28):
        self.deadline = monotonic() + seconds
        context = ssl.create_default_context()
        if Path("/etc/ssl/cert.pem").is_file():
            context.load_verify_locations("/etc/ssl/cert.pem")
        self.opener = build_opener(NoRedirect(), HTTPSHandler(context=context))

    def send(self, url, *, data=None, headers=None, streaming=False, notice=False, rpc_id=None):
        timeout = self.deadline - monotonic()
        if timeout <= 0:
            raise SourceError("unavailable", "timeout")
        args = {"Accept": "application/json, text/event-stream" if streaming else "application/json",
                "User-Agent": "Radar-AI/0.7"}
        if data is not None:
            args["Content-Type"] = "application/json"
        request = Request(url, data=None if data is None else json.dumps(data).encode(),
                          headers={**args, **(headers or {})})
        try:
            with self.opener.open(request, timeout=min(timeout, 24)) as response:
                response_headers = dict(response.headers.items())
                if notice:
                    return None, response_headers
                if response.headers.get_content_type() == "text/event-stream":
                    payload = read_event(response, rpc_id, self.deadline)
                else:
                    body = response.read(MAX_RESPONSE + 1)
                    if len(body) > MAX_RESPONSE:
                        raise SourceError("unavailable", "response_too_large")
                    payload = json.loads(body)
                return obj(payload), response_headers
        except HTTPError as exc:
            with exc:
                body = exc.read(8192)
            if exc.code == 429:
                raise SourceError("unavailable", "rate_limit") from None
            if exc.code in (401, 403):
                raise SourceError("unavailable", "access_rejected") from None
            if exc.code == 404:
                try:
                    payload = obj(json.loads(body))
                    code = payload.get("code") or obj(payload.get("error")).get("code")
                except ValueError:
                    code = None
                if code == "NO_RESULTS":
                    raise SourceError("no_results", "no_offers") from None
            if exc.code in (400, 422):
                raise SourceError("incompatible", "query_rejected") from None
            raise SourceError("unavailable", f"http_{exc.code}") from None
        except (URLError, HTTPException, TimeoutError, OSError, ValueError, RecursionError) as exc:
            reason = "timeout" if isinstance(exc, TimeoutError) or isinstance(getattr(exc, "reason", None), TimeoutError) else "connection_or_response"
            raise SourceError("unavailable", reason) from None


def read_event(response, rpc_id, deadline):
    remaining = MAX_RESPONSE
    while monotonic() < deadline and remaining:
        line = response.readline(remaining + 1)
        if not line or len(line) > remaining:
            break
        remaining -= len(line)
        if line.startswith(b"data:"):
            message = obj(json.loads(line[5:]))
            if message.get("id") == rpc_id:
                return message
    raise SourceError("unavailable", "incomplete_stream")


def pack(rows, *, coverage="complete", reason="returned_set_processed", reported=None, effective=None):
    return {"status": "ok" if rows else "no_results", "reason": reason if rows else "no_offers",
            "coverage": coverage, "reported": reported if type(reported) is int and reported >= 0 else None,
            "effective": effective, "offers": rows}


def octotrip(search, connection=None):
    if search.driver_age is not None and search.driver_age < 18:
        raise SourceError("incompatible", "driver_under_18")
    connection = connection or Transport()
    headers = {}

    def rpc(method, params=None, number=None):
        request = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            request["params"] = params
        if number is not None:
            request["id"] = number
        response, response_headers = connection.send(OCTOTRIP, data=request, headers=headers,
                                                     streaming=True, notice=number is None, rpc_id=number)
        for key, value in response_headers.items():
            if key.lower() == "mcp-session-id":
                headers["Mcp-Session-Id"] = value
        if number is None:
            return {}
        if response.get("id") != number or "error" in response:
            raise SourceError("unavailable", "mcp_protocol_error")
        return obj(response.get("result"))

    hello = rpc("initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                              "clientInfo": {"name": "Radar AI", "version": "0.7"}}, 1)
    if not isinstance(hello.get("protocolVersion"), str):
        raise SourceError("unavailable", "mcp_protocol_error")
    headers["MCP-Protocol-Version"] = hello["protocolVersion"]
    rpc("notifications/initialized")
    query = {"location": AIRPORT_NAMES.get(search.airport, search.airport),
             "pickup_date": search.pickup_date, "dropoff_date": search.dropoff_date,
             "pickup_time": search.pickup_time, "dropoff_time": search.dropoff_time,
             "currency": search.currency}
    if search.driver_age is not None:
        query["age"] = search.driver_age
    result = rpc("tools/call", {"name": "search", "arguments": query}, 2)
    data = obj(result.get("structuredContent"))
    try:
        if not data:
            data = next(obj(json.loads(item["text"])) for item in result.get("content", [])
                        if isinstance(item, dict) and item.get("type") == "text")
        if isinstance(data.get("result"), str):
            data = obj(json.loads(data["result"]))
    except (StopIteration, KeyError, TypeError, ValueError):
        raise SourceError("unavailable", "invalid_response") from None
    error = data.get("error")
    code = error if isinstance(error, str) else obj(error).get("code") or data.get("code")
    if code == "no_results":
        return pack([])
    if code in ("location_not_found", "invalid_date"):
        raise SourceError("incompatible", code)
    if result.get("isError") or error:
        raise SourceError("unavailable", "search_failed")
    rows = records(data.get("results"))
    echo = obj(data.get("query"))
    if any(echo.get(key) != query[key] for key in ("pickup_date", "dropoff_date", "pickup_time", "dropoff_time", "currency")):
        raise SourceError("unavailable", "itinerary_mismatch")
    observed = now()
    offers = []
    for row in rows:
        currency = row.get("currency")
        offers.append({
            "identity": row.get("booking_url"),
            "stage": "results", "observed_at": observed,
            "fields": {
                "seller": text(row.get("vendor")), "vehicle": text(row.get("name")),
                "category": text(row.get("category")), "total": money(row.get("price"), currency),
                "transmission": text(row.get("transmission")), "passengers": seats(row.get("passengers")),
                "deposit": money(row.get("deposit"), currency), "mileage": text(row.get("mileage")),
                "fuel": text(row.get("fuel_policy")), "free_cancellation": flag(row.get("free_cancellation")),
                "pay_now": money(row.get("pay_now"), currency), "pay_later": money(row.get("pay_later"), currency),
                "pickup": text(data.get("pickup_location_resolved")), "dropoff": text(data.get("dropoff_location_resolved")),
            },
        })
    return pack(offers, coverage="partial", reason="sample_by_category", reported=data.get("total_available"),
                effective={"driver_age": echo.get("age") if type(echo.get("age")) is int else None,
                           "currency": search.currency, "pickup": text(data.get("pickup_location_resolved")),
                           "dropoff": text(data.get("dropoff_location_resolved")), "market": None})


def cheapcarrent(search, connection=None):
    if (search.pickup_time, search.dropoff_time) != ("12:00", "12:00"):
        raise SourceError("incompatible", "only_noon")
    if search.currency != "EUR":
        raise SourceError("incompatible", "only_eur_preview")
    if search.calendar_days > 30:
        raise SourceError("incompatible", "maximum_30_days")
    connection = connection or Transport()
    query = {"iata": search.airport, "pickup_date": search.pickup_date, "return_date": search.dropoff_date,
             "pickup_time": search.pickup_time, "return_time": search.dropoff_time,
             "currency": search.currency, "limit": 8}
    try:
        data, _ = connection.send(CHEAPCARRENT + "?" + urlencode(query))
    except SourceError as exc:
        if exc.reason == "http_404":
            raise SourceError("incompatible", "airport_not_supported") from None
        raise
    rows = records(data.get("data"))
    meta = obj(data.get("meta"))
    if any(meta.get(key) != expected for key, expected in (
        ("pickupDate", search.pickup_date), ("returnDate", search.dropoff_date),
        ("pickupTime", search.pickup_time), ("returnTime", search.dropoff_time),
    )):
        raise SourceError("unavailable", "itinerary_mismatch")
    seen = now()
    offers = [{
        "identity": row.get("id"), "stage": "preview", "observed_at": seen,
        "fields": {
            "seller": text(row.get("company")),
            "vehicle": " ".join(filter(None, (text(row.get("brand")), text(row.get("model"))))) or None,
            "category": text(row.get("category")), "total": money(row.get("totalPrice"), row.get("currency")),
            "transmission": text(row.get("transmission")), "passengers": seats(row.get("seats")),
            "deposit": pair(row.get("deposit")), "fuel": text(row.get("fuelPolicy")),
            "pickup": text(row.get("pickupLocation")),
        },
    } for row in rows]
    return pack(offers, coverage="partial", reason="price_preview", reported=meta.get("count"),
                effective={"driver_age": None, "market": None, "currency": "EUR",
                           "supplier_checked_at": text(meta.get("pricesCheckedAt")),
                           "pickup": text(obj(meta.get("location")).get("city"))})


def seller_id(option):
    provider = option.get("provider")
    return text(provider if isinstance(provider, str) else obj(provider).get("code"))


def ktemia_rate(row, option, selected, stage, seen):
    vehicle = {**obj(row.get("car")), **obj(option.get("vehicle"))}
    office, end_office = (obj(row.get(key)) for key in ("pickup", "dropoff"))
    agency = obj(row.get("agency"))
    cancellation = obj(option.get("cancellation"))
    provider = obj(option.get("provider"))
    hours = cancellation.get("limitHours")
    fee_fields = [{"type": text(item.get("type")), "amount": pair(item.get("amount")),
                   "included": flag(item.get("included"))}
                  for item in option.get("knownFees", [])[:12] if isinstance(item, dict)] if isinstance(option.get("knownFees"), list) else None
    return {
        "identity": selected + ":" + (seller_id(option) or ""),
        "upstream_offer_id": selected, "stage": stage, "observed_at": seen,
        "fields": {
            "seller": text(provider.get("name")) or text(option.get("providerName")),
            "rental_company": text(agency.get("name")),
            "vehicle": text(vehicle.get("name")), "category": text(vehicle.get("class")),
            "total": pair(option.get("totalPrice")) or pair(option.get("price")),
            "transmission": text(vehicle.get("transmission")), "passengers": seats(vehicle.get("passengers")),
            "payment_type": text(option.get("paymentType")),
            "free_cancellation": flag(cancellation.get("free") if cancellation else option.get("freeCancellation")),
            "cancellation_hours": hours if type(hours) is int and 0 <= hours <= 8760 else None,
            "cancellation_terms": [value for item in cancellation["summary"][:8] if (value := text(item))]
                                  if isinstance(cancellation.get("summary"), list) else None,
            "fees": fee_fields, "pickup_airport": text(office.get("airportCode")),
            "dropoff_airport": text(end_office.get("airportCode")),
        },
    }


def ktemia(search, connection=None):
    key = (os.environ.get("KTEMIA_API_KEY") or "").strip()
    if not key:
        raise SourceError("not_configured", "missing_api_key")
    if search.market is None:
        raise SourceError("incompatible", "market_required")
    if search.driver_age is not None and not 18 <= search.driver_age <= 99:
        raise SourceError("incompatible", "driver_age_out_of_range")
    if any(moment[-2:] not in ("00", "30") for moment in (search.pickup_time, search.dropoff_time)):
        raise SourceError("incompatible", "half_hour_times_only")
    connection = connection or Transport()
    headers = {"X-API-Key": key}

    def get(path, query):
        data, _ = connection.send(KTEMIA + path + "?" + urlencode(query), headers=headers)
        return data

    locations = get("/cars/locations", {"query": search.airport, "type": "airport", "country": search.market})
    match = next((loc for loc in records(locations.get("locations"))
                  if loc.get("airportCode") == search.airport and loc.get("locationId")), None)
    if not match:
        raise SourceError("incompatible", "airport_not_supported")
    payload = {"pickupLocation": match["locationId"], "pickupDate": search.pickup_date,
               "dropoffDate": search.dropoff_date, "pickupTime": search.pickup_time,
               "dropoffTime": search.dropoff_time, "country": search.market,
               "transmission": "automatic", "sortBy": "price", "priceMode": "total"}
    if search.driver_age is not None:
        payload["driverAge"] = search.driver_age
    search_result, _ = connection.send(KTEMIA + "/cars/search", data=payload, headers=headers)
    token = search_result.get("searchToken")
    if not isinstance(token, str) or not token:
        raise SourceError("unavailable", "missing_search_token")
    page = get("/cars/results", {"token": token})
    rows = records(page.get("cars"))
    seen = now()
    offers, attempts, detail_error = [], 0, None
    for row in rows:
        car_id = text(row.get("id"))
        if not car_id:
            detail_error = detail_error or "missing_result_id"
            continue
        options = records(row.get("bookingOptions"))
        vehicle = obj(row.get("car"))
        eligible = any(option.get("paymentType") == "PAY_AT_PICKUP" and option.get("freeCancellation") is True
                       for option in options)
        capacity = seats(vehicle.get("passengers"))
        if (eligible and (capacity is None or 2 <= capacity <= 5)
                and attempts < KTEMIA_DETAILS_LIMIT and detail_error is None):
            attempts += 1
            try:
                detail = get("/cars/details", {"token": token, "resultId": car_id})
                if detail.get("resultId") != car_id:
                    raise SourceError("unavailable", "detail_identity_mismatch")
                quoted = records(detail.get("bookingOptions"))
                ids = Counter(seller_id(option) for option in quoted)
                originals = Counter(seller_id(option) for option in options)
                quotes = {seller_id(option): option for option in quoted
                          if seller_id(option) and ids[seller_id(option)] == 1 and originals[seller_id(option)] == 1}
                for option in options:
                    quote = quotes.get(seller_id(option))
                    if quote is not None:
                        offers.append(ktemia_rate(detail, quote, car_id, "details", now()))
                    else:
                        offers.append(ktemia_rate(row, option, car_id, "results", seen))
                continue
            except SourceError as exc:
                detail_error = exc.reason
        offers.extend(ktemia_rate(row, option, car_id, "results", seen) for option in options)
    return pack(offers, coverage="partial" if page.get("nextToken") or detail_error else "complete",
                reason=detail_error or ("first_page_only" if page.get("nextToken") else "returned_page_processed"),
                reported=page.get("totalResults"), effective={"market": search.market, "driver_age": search.driver_age,
                                                              "pickup": text(match.get("name")), "details_attempted": attempts})
