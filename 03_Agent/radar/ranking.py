from .model import amount, label, matches


def priority(provider, preferred):
    if not label(provider):
        return "SIN_IDENTIFICAR"
    name = " ".join(provider.casefold().split())
    aliases = {"alamo": "alamo rent a car"}
    name = aliases.get(name, name)
    return "PREFERIDA" if any(matches(name, aliases.get(item.casefold(), item)) for item in preferred) else "ALTERNATIVA"


def rank(offers):
    def order(offer):
        status = {"VERIFICADA": 0, "PENDIENTE": 1, "DESCARTADA": 2}[offer["status"]]
        price = offer["checks"]["price"]
        total = amount(price["value"]["total"]) if price["state"] == "cumple" else float("inf")
        return status, total, offer["priority"] != "PREFERIDA", offer["rate_id"]

    return sorted(offers, key=order)
