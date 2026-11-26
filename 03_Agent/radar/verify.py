from .model import amount, instant, label, matches
from .source import evidence

YES, NO, UNKNOWN = "cumple", "incumple", "sin_confirmar"


def exact(value, expected):
    if not label(value):
        return UNKNOWN
    return YES if matches(value, expected) else NO


def timestamp_match(value, expected):
    return YES if instant(value) == instant(expected) else NO


def cancellation(value, now):
    free = value.get("free")
    if free is False:
        return NO
    if free is not True:
        return UNKNOWN
    deadline = instant(value.get("deadline"))
    return YES if now < deadline else NO


def payment(value):
    method = value.get("method")
    prepay = value.get("mandatory_prepayment")
    if prepay is True:
        return NO
    if matches(method, "prepay"):
        return NO
    return YES if prepay is False and matches(method, "at_pickup") else UNKNOWN


def price(value, currency):
    currency_status = exact(value.get("currency"), currency)
    if currency_status != YES:
        return currency_status
    if value.get("includes_mandatory_charges") is not True:
        return UNKNOWN
    amount(value.get("total"))
    return YES


def availability(value):
    if value is True:
        return YES
    if value is False:
        return NO
    return UNKNOWN


def deposit(value):
    if value.get("required") is False:
        return YES
    if value.get("required") is True:
        if value.get("amount") is not None:
            if not label(value.get("currency")):
                return UNKNOWN
            amount(value["amount"])
        return YES
    return UNKNOWN


def card(value):
    if value.get("required") is False:
        return YES
    if value.get("required") is True and label(value.get("terms")):
        return YES
    return UNKNOWN


def age(value):
    minimum = value.get("minimum")
    if type(minimum) is int and minimum > 0:
        return YES
    return UNKNOWN


def verify(offer, request, now, max_age):
    checks = {
        "pickup_location": lambda value: exact(value, request["pickup_location"]),
        "pickup": lambda value: timestamp_match(value, request["pickup"]),
        "return": lambda value: timestamp_match(value, request["return"]),
        "company": lambda value: exact(value, request["company"]),
        "category": lambda value: exact(value, request["category"]),
        "transmission": lambda value: exact(value, "automatic"),
        "cancellation": lambda value: cancellation(value, now),
        "payment": payment,
        "price": lambda value: price(value, request["currency"]),
        "availability": availability,
        "deposit": deposit,
        "card": card,
        "age": age,
    }
    verified = {}
    observed = instant(offer["observed_at"])
    for field, check in checks.items():
        claim = offer["claims"].get(field)
        proof = evidence(claim, observed, now, max_age)
        value = claim["value"] if proof else None
        if proof is None:
            state, reason = UNKNOWN, "Falta evidencia vigente con URL, cita y fecha"
            reported = offer["uncertainties"].get(field)
            if label(reported):
                reason += ". " + reported
        else:
            try:
                state = check(value)
            except (ValueError, AttributeError, TypeError):
                state = UNKNOWN
            reason = {
                YES: "Condición confirmada en la evidencia aportada",
                NO: "Condición incompatible con la búsqueda",
                UNKNOWN: "El dato extraído está incompleto o es inválido",
            }[state]
        verified[field] = dict(state=state, reason=reason, value=value, evidence=proof)
    mandatory = checks.keys() - {"card", "age"}
    states = {verified[field]["state"] for field in mandatory}
    status = "DESCARTADA" if NO in states else "PENDIENTE" if UNKNOWN in states else "VERIFICADA"
    return {**{key: offer[key] for key in ("id", "url", "observed_at")},
            "status": status, "checks": verified}


def compare(offers):
    def order(offer):
        if offer["status"] == "VERIFICADA":
            return 0, amount(offer["checks"]["price"]["value"]["total"]), offer["id"]
        return (1 if offer["status"] == "PENDIENTE" else 2), 0, offer["id"]

    return sorted(offers, key=order)
