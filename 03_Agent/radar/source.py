import json
import math
from pathlib import Path

from .model import instant, label, web_url


def finite_number(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("JSON contiene un número no finito")
    return number


def unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("JSON contiene campos duplicados")
        result[key] = value
    return result


def read_json(path):
    with Path(path).open("rb") as stream:
        data = stream.read(4_000_001)
    if len(data) > 4_000_000:
        raise ValueError("El archivo supera 4 MB")
    return json.loads(data, parse_float=finite_number, parse_constant=finite_number,
                      object_pairs_hook=unique_fields)


def extract(raw, now, max_age):
    if not isinstance(raw, dict):
        raise ValueError("Cada oferta debe ser un objeto")
    result = {key: raw.get(key) for key in ("id", "url", "observed_at")}
    if not label(result["id"]) or not web_url(result["url"]):
        raise ValueError("La oferta requiere identificador y URL HTTPS")
    observed = instant(result["observed_at"])
    if not 0 <= (now - observed).total_seconds() <= max_age:
        raise ValueError("Consulta futura o fuera del intervalo de vigencia")
    claims = raw.get("claims")
    if not isinstance(claims, dict):
        raise ValueError("Falta el objeto claims")
    result["claims"] = claims
    uncertainties = raw.get("uncertainties")
    result["uncertainties"] = uncertainties if isinstance(uncertainties, dict) else {}
    return result


def evidence(claim, observed, now, max_age):
    if not isinstance(claim, dict) or "value" not in claim:
        return None
    item = claim.get("evidence")
    if not isinstance(item, dict) or not web_url(item.get("url")) or not label(item.get("quote")):
        return None
    try:
        timestamp = instant(item.get("observed_at"))
    except ValueError:
        return None
    if timestamp > observed or not 0 <= (now - timestamp).total_seconds() <= max_age:
        return None
    result = {key: item[key] for key in ("url", "quote", "observed_at")}
    if label(item.get("capture")):
        result["capture"] = item["capture"]
    return result
