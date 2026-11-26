from decimal import Decimal
from pathlib import Path

from .model import amount, instant
from .source import read_json

MONTHS = ("ene.", "feb.", "mar.", "abr.", "may.", "jun.", "jul.", "ago.", "sep.", "oct.", "nov.", "dic.")
CATEGORIES = dict(zip("MNEHDICJSRFGPULWOX", (
    "Mini", "Mini superior", "Económico", "Económico superior", "Compacto superior",
    "Intermedio", "Compacto", "Intermedio superior", "Estándar", "Estándar superior",
    "Tamaño completo", "Tamaño completo superior", "Premium", "Premium superior",
    "Lujo", "Lujo superior", "Gran tamaño", "Especial",
)))
BAD = {"incident", "failed"}
VEHICLE_PREFERENCES = {"compact": "Compacto", "economy": "Económico", "suv": "SUV"}


def money(value, currency):
    if value is None:
        return None
    prefix = {"USD": "US$", "EUR": "€", "DOP": "RD$"}.get(currency, f"{currency} ")
    return prefix + f"{Decimal(str(value)):,.2f}"


def number(value):
    return f"{Decimal(str(value)):.2f}".rstrip("0").rstrip(".")


def plural(count, one, many):
    return one if count == 1 else many


def day(value, *, year=False):
    date = instant(value)
    return f"{date.day} {MONTHS[date.month - 1]}" + (f" {date.year}" if year else "")


def hour(value):
    return instant(value).strftime("%H:%M")


def location(name):
    return "Venecia · Aeropuerto Marco Polo" if name == "Venice Marco Polo Airport" else name


def summary_view(run):
    itinerary = run["input"]["itinerary"]
    pickup, dropoff = (itinerary[key] for key in ("pickup", "dropoff"))
    start, end = pickup["date_time"], dropoff["date_time"]
    rankings = run["rankings"]
    demo = run["mode"] == "simulación"
    status = run["status"]
    checked = run["queries"]["availability"]
    counts = run["counts"]
    found = sum(period.get("offers_found", 0) for period in run["periods"])
    periods_with_offers = sum(period.get("offers_found", 0) > 0 for period in run["periods"])
    cards, choices = {}, []
    recommended = [] if status in BAD else rankings["by_total"]
    shortest_price = recommended[0] if recommended else None
    daily = rankings["by_daily"][0] if recommended else None
    longest = max(recommended, key=lambda row: Decimal(row["days"]), default=None)
    preferences = run["input"]["preferences"]["vehicle_categories"]
    requested = next((category for category in preferences if category in VEHICLE_PREFERENCES), None)
    preferred = next((row for row in recommended if category_matches(row, requested)), None)
    for label, row in (("daily", daily), ("lowest", shortest_price), ("longest", longest), ("preferred", preferred)):
        if row:
            card = card_view(row, start)
            identity = (row["combination_id"], row["rate_id"])
            if identity not in choices:
                choices.append(identity)
            card["choice"] = choices.index(identity)
            cards[label] = card
    warnings = []
    if status != "completed":
        warnings.append("La búsqueda se detuvo antes de revisar todas las opciones." if status in BAD else
                        "La búsqueda quedó incompleta. Podrían existir otras opciones.")
    if counts["PENDIENTE"]:
        count = counts["PENDIENTE"]
        warnings.append(f"{count} {plural(count, 'oferta quedó pendiente', 'ofertas quedaron pendientes')} "
                        "de verificación.")
    if run.get("excluded_after_expiry"):
        warnings.append("Algunas ofertas caducaron durante la búsqueda.")
    if status in BAD:
        note, difference = "No pudimos completar la verificación de ofertas en esta búsqueda.", None
    elif not recommended and not found:
        note, difference = "No encontramos ofertas en las fechas revisadas.", None
    else:
        note, difference = comparison(daily, shortest_price, longest, rankings.get("context"), run["needed_days"])
    return ({
        "simulation": demo, "test_environment": run.get("environment") == "test.ean.com",
        "status": ("Prueba simulada completada" if demo else "Análisis completado")
        if status == "completed" else "Búsqueda incompleta",
        "location": location(pickup["name"]), "dropoff_location": location(dropoff["name"]),
        "window": f"{day(start, year=True)} – {day(end, year=True)}",
        "hours": f"Recogida a las {hour(start)} · Devolución a las {hour(end)} · Automático",
        "dates_reviewed": checked, "offers_found": found, "dates_with_offers": periods_with_offers,
        "verified_count": counts["VERIFICADA"], "cards": cards, "advice": note,
        "difference": difference, "warnings": warnings,
        "preference": VEHICLE_PREFERENCES.get(requested),
    }, choices)


def category_matches(row, requested):
    category = row.get("category")
    if requested == "compact":
        return category in ("C", "D", "compact")
    if requested == "economy":
        return category in ("E", "H", "economy")
    code = row.get("vehicle_code") or ""
    return requested == "suv" and len(code) == 4 and code[1] in "FG"


def card_view(row, start):
    deposit = row.get("deposit")
    notes = [deposit_text(deposit) if deposit else "Depósito por confirmar."]
    notes.append("Revisa los cargos locales en la oferta." if row.get("local_charges") else
                 "Cargos locales adicionales por confirmar.")
    return {
        "price": money(row["total"], row["currency"]), "daily": money(row["average_daily"], row["currency"]),
        "days": number(row["days"]), "dates": f"{day(start)} – {day(row['dropoff'])}",
        "company": row["provider"], "cancel_until": f"{day(row['cancellation_deadline'], year=True)}, "
        f"{hour(row['cancellation_deadline'])}",
        "notice": " ".join(notes),
    }


def comparison(daily, lowest, longest, context, needed):
    if daily is None:
        return ("No encontramos ofertas para esas fechas o faltó información para verificarlas.", None)
    notes = []
    difference = None
    if needed is not None:
        if context:
            notes.append(f"Para {needed} días, la opción verificada de menor costo que cubre tu estancia "
                         f"cuesta {money(context['total'], context['currency'])}.")
        else:
            notes.append(f"No encontramos una opción verificada que cubra los {needed} días indicados.")
    if daily != lowest and Decimal(daily["days"]) > Decimal(lowest["days"]):
        days = Decimal(daily["days"]) - Decimal(lowest["days"])
        price = amount(daily["total"]) - amount(lowest["total"])
        formatted = money(price, daily["currency"])
        difference = {"price": formatted, "days": number(days), "base_days": number(lowest["days"])}
        if price == 0:
            notes.append(f"Consigues {number(days)} días más por el mismo precio.")
        else:
            notes.append(f"Por {formatted} adicionales consigues {number(days)} días más que con la opción "
                         f"de {number(lowest['days'])} días.")
    if longest != daily and Decimal(longest["days"]) > Decimal(daily["days"]):
        price = amount(longest["total"]) - amount(daily["total"])
        if price > 0:
            notes.append(f"Si necesitas los {number(longest['days'])} días, esa opción cuesta "
                         f"{money(price, longest['currency'])} más que la de {number(daily['days'])} días.")
        elif price == 0:
            notes.append(f"Puedes cubrir los {number(longest['days'])} días por el mismo total.")
    if not notes:
        notes.append("Elige la duración que necesitas y revisa las condiciones antes de decidir.")
    return " ".join(notes), difference


def find_offer(run, folder, choice):
    combination_id, rate_id = choice
    period = next(item for item in run["periods"] if item["combination_id"] == combination_id)
    folder = Path(folder)
    audit_path = (folder / period["record"]).resolve()
    if not audit_path.is_relative_to(folder.parent.parent.resolve()):
        raise ValueError("Referencia de evidencia inválida")
    audit = read_json(audit_path / "execution.json")
    return next(item for item in audit["offers"] if item["rate_id"] == rate_id), audit_path


def offer_view(offer):
    checks = offer["checks"]
    get = lambda field: checks.get(field, {}).get("value")
    price, deposit, fees = (get(field) for field in ("price", "deposit", "mandatory_fees"))
    cutoff = get("cancellation")["deadline"]
    cancellation = f"Hasta el {day(cutoff, year=True)} a las {hour(cutoff)} (hora local)."
    payment = "Al recoger el vehículo, sin prepago obligatorio."
    name = get("vehicle_name") or CATEGORIES.get(get("category"), get("category")) or "Vehículo según disponibilidad"
    items = [
        {"label": "Vehículo", "value": name},
        {"label": "Transmisión", "value": "Automática"},
        {"label": "Importe total", "value": money(price["total"], price["currency"])},
        {"label": "Cancelación gratuita", "value": cancellation},
        {"label": "Forma de pago", "value": payment},
        {"label": "Depósito", "value": deposit_text(deposit)},
        {"label": "Tarjeta", "value": get("card").get("terms", "Tarjeta requerida.") if get("card")
         and get("card").get("required") else "Sin tarjeta requerida" if get("card") else "Por confirmar."},
        {"label": "Cargos locales adicionales", "value": get("local_charges") or "Por confirmar."},
        {"label": "Combustible", "value": {"full_to_full": "Lleno a lleno"}.get(get("fuel"), get("fuel")) or "Por confirmar."},
    ]
    if fees:
        items.append({"label": "Desglose de cargos publicados", "value": " · ".join(
            f"{fee['type']} {money(fee['value'], fee['currency'])}" for fee in fees)})
    labels = {"price": "Precio total", "availability": "Disponibilidad", "transmission": "Transmisión",
              "cancellation": "Cancelación", "payment": "Pago", "deposit": "Depósito", "age": "Edad del conductor"}
    minimum = (get("age") or {}).get("minimum")
    descriptions = {
        "price": f"Total con impuestos y cargos obligatorios confirmados: {money(price['total'], price['currency'])}.",
        "availability": "La tarifa estaba disponible al verificarla.",
        "transmission": "Transmisión automática confirmada.",
        "cancellation": cancellation, "payment": payment, "deposit": deposit_text(deposit),
        "age": f"Edad mínima confirmada: {minimum} años." if minimum else "Edad mínima por confirmar.",
    }
    evidence = []
    for key, label in labels.items():
        proof = checks[key]["evidence"]
        if proof:
            evidence.append({"label": label, "url": proof["url"], "seen": day(proof["observed_at"], year=True),
                             "summary": descriptions[key], "quote": proof.get("quote"),
                             "data": proof.get("source_data")})
    return {"company": offer["provider"], "status": "Verificada en esta consulta", "items": items,
            "evidence": evidence}


def deposit_text(deposit):
    if not deposit:
        return "Importe y condiciones por confirmar."
    if not deposit.get("required"):
        return "Sin depósito requerido."
    if deposit.get("amount") is None:
        return "Se requiere depósito. Importe por confirmar."
    return money(deposit["amount"], deposit["currency"]) + " de depósito."


def user_report(run):
    from .report import markdown

    view, _ = summary_view(run)
    lines = ["# Tu búsqueda de alquiler", "", f"**{view['status']}**", "",
             markdown(view["location"]), view["window"], view["hours"], "",
             f"Se revisaron {view['dates_reviewed']} fechas de devolución y se encontraron {view['offers_found']} ofertas."]
    if view["simulation"]:
        lines += ["", "**Resultados de una simulación. No son cotizaciones reales confirmadas de Expedia.**"]
    elif view["test_environment"]:
        lines += ["", "**Resultados del entorno de pruebas de Expedia. No son cotizaciones de producción.**"]
    for key, title in (("daily", "Mejor relación precio / duración"), ("lowest", "Menor precio total"),
                       ("longest", "Mayor duración")):
        item = view["cards"].get(key)
        if item:
            lines += ["", f"## {title}", "", f"**{item['price']}** · {item['days']} días · {item['dates']}",
                      f"{item['daily']} por día · {markdown(item['company'])} · Automático · Pago al recoger",
                      f"Cancelación gratuita hasta el {item['cancel_until']}.", item["notice"]]
    lines += ["", view["advice"], *view["warnings"], "",
              "Los detalles de depósito y cargos están disponibles al abrir la oferta en Radar.", "",
              "[Detalles técnicos para auditoría](daily.md)"]
    return "\n".join(lines) + "\n"
