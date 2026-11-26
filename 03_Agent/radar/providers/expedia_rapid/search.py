from ..base import ProviderError
from ...model import instant


def search_params(request, profile, sales_channel):
    source = request["source"]
    if (not source["country_code"] or not profile
            or sales_channel not in {"website", "agent_tool", "mobile_app", "mobile_web", "meta", "cache"}):
        raise ProviderError("rapid_configuration_missing", stop=True)
    params = [
        ("country_code", source["country_code"]), ("currency", source["currency"]),
        ("language", source["language"]), ("traffic_profile", profile),
        ("limit", request["execution"]["max_offers"]), ("sort", "total_price"),
        ("sales_channel", sales_channel), ("sales_environment", "car_only"),
        ("filter", "refundable"), ("filter", "vendor_collect"),
    ]
    itinerary = request["itinerary"]
    age = itinerary["driver_age"]
    params.append(("driver_age", age if age is not None and not 30 <= age <= 70 else 40))
    for name in ("pickup", "dropoff"):
        stop = itinerary[name]
        params.append((name + "_time", instant(stop["date_time"]).replace(tzinfo=None).isoformat()))
        if "airport_code" in stop and "location_id" in stop:
            params.append((name + "_airport", stop["location_id"]))
        elif "coordinates" in stop:
            lat, lon = stop["coordinates"]
            params.append((name + "_area", f"1,{lat},{lon}"))
        else:
            raise ProviderError("rapid_location_unresolved", stop=True)
    return params
