import json
import re
from urllib.parse import urlsplit

from .model import identifier, instant, label, web_url

MAX_AGE = 1800
EXPEDIA_HOSTS = {"expedia.com", "www.expedia.com", "api.ean.com", "test.ean.com"}
RAPID_HOSTS = {"api.ean.com", "test.ean.com"}
SECRET = re.compile(r"(?i)\b(token|signature|session(?:_?id)?|authorization|api_?key)\s*[:=]\s*[^\s,;]+")
URL_TEXT = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)


def reference(value):
    if not web_url(value):
        return None
    parsed = urlsplit(value)
    if parsed.netloc not in EXPEDIA_HOSTS:
        return None
    if parsed.netloc in RAPID_HOSTS:
        return f"https://{parsed.netloc}/v2/cars/availability"
    if re.fullmatch(r"/[A-Za-z0-9-]{1,140}\.d[0-9]{1,16}\.Car-Rental-Guide", parsed.path):
        return f"https://{parsed.netloc}{parsed.path}"
    return f"https://{parsed.netloc}/Cars"


def clean_text(text):
    text = URL_TEXT.sub(lambda item: reference(item[0]) or "[URL externa]", text)
    return SECRET.sub(lambda match: match[1] + "=[omitido]", text)[:3000]


def clean(value):
    if isinstance(value, str):
        return clean_text(value)
    if isinstance(value, list):
        return [clean(item) for item in value[:100]]
    if isinstance(value, dict):
        return {key: clean(item) for key, item in value.items()
                if re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]{0,63}", key)
                and not re.search(r"token|signature|session|authorization|password|api_?key", key, re.I)}
    return value


def verify_evidence(claim, field, offer, request, now):
    if not isinstance(claim, dict) or "value" not in claim:
        return None, "Falta evidencia para este campo"
    evidence = claim.get("evidence")
    if not isinstance(evidence, dict) or not reference(evidence.get("url")):
        return None, "Referencia de origen inválida"
    if evidence.get("rate_id") != offer["rate_id"] or evidence.get("search_id") != request["search_id"]:
        return None, "La evidencia pertenece a otra tarifa o búsqueda"
    scope = evidence.get("scope")
    if scope != "rate" and not (
        scope == "vehicle" and field in ("transmission", "category") and offer.get("vehicle_id")
        and evidence.get("vehicle_id") == offer["vehicle_id"]
    ):
        return None, "El alcance de evidencia no basta para esta condición"
    try:
        seen = instant(evidence.get("observed_at"))
    except ValueError:
        return None, "Falta fecha válida de observación"
    if seen > instant(offer["observed_at"]) or not 0 <= (now - seen).total_seconds() <= MAX_AGE:
        return None, "La evidencia está caducada o fuera de secuencia"
    kind = evidence.get("kind")
    if kind == "rapid_structured":
        return structured(evidence, claim["value"], field, request, seen)
    if kind == "reviewed_quote":
        review = evidence.get("review")
        if (not label(evidence.get("quote")) or not isinstance(review, dict)
                or review.get("supports_value") is not True or not identifier(review.get("reviewer"))
                or "reviewed_value" not in review or not same_value(review["reviewed_value"], claim["value"])):
            return None, "La cita requiere revisión independiente del valor"
        proof = safe_proof(evidence)
        proof["quote"] = clean_text(evidence["quote"])
        proof["reviewer"] = review["reviewer"]
        return proof, "Cita contrastada por el revisor registrado"
    return None, "Tipo de evidencia no admitido"


def same_value(left, right):
    return json.dumps(left, sort_keys=True) == json.dumps(right, sort_keys=True)


def structured(evidence, value, field, request, seen):
    # Imported data stays an assertion. Compare its normalized value with the documented field mapping.
    from .providers.expedia_rapid.mapper import derive

    if urlsplit(evidence["url"]).netloc not in RAPID_HOSTS or evidence["scope"] != "rate":
        return None, "Origen Rapid inválido para evidencia estructurada"
    data = evidence.get("source_data")
    try:
        expected = derive(field, data, request, seen)
        if expected is None or not same_value(expected, value):
            return None, "El dato estructurado no respalda el valor normalizado"
    except (ValueError, TypeError, RecursionError, OverflowError):
        return None, "El dato estructurado es inválido"
    proof = safe_proof(evidence)
    proof["source_data"] = clean(data)
    return proof, "Valor reproducido a partir del dato estructurado"


def safe_proof(evidence):
    result = {key: evidence[key] for key in ("observed_at", "rate_id", "search_id", "scope", "kind")}
    result["url"] = reference(evidence["url"])
    if identifier(evidence.get("capture")):
        result["capture"] = evidence["capture"]
    return result
