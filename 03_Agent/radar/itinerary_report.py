"""Render the itinerary comparison for a traveler."""

from datetime import datetime
from decimal import Decimal
from html import escape


def render_itinerary(result):
    def date_time(value):
        date = datetime.fromisoformat(value)
        offset = date.strftime("%z")
        return f"{date:%d/%m/%Y %H:%M} (UTC{offset[:3]}:{offset[3:]})"

    def number(value):
        return format(Decimal(value).normalize(), "f").replace(".", ",")

    def price(value):
        return f"{result['currency']} {number(value)}"

    def cell(value):
        return escape(" ".join(value.split())).replace("|", "&#124;")

    recommendation = "Evaluar las alternativas"
    if result["decision"] == "sin_datos_suficientes":
        recommendation = "Sin datos suficientes"
    elif result["decision"] == "un_solo_vehiculo":
        recommendation = "Un solo vehículo"
    elif result["decision"] == "recomendado":
        segments = len(result["balanced_split"]["segments"])
        recommendation = "Dos vehículos" if segments == 2 else f"{segments} vehículos"
    lines = ["# Comparación de itinerarios", ""]
    if result["mode"] == "synthetic":
        lines.extend(["Ejemplo con cotizaciones sintéticas.", ""])
    lines.extend((f"**Recomendación** · {recommendation}", "", result["explanation"], ""))
    for title, route in (("Un solo vehículo", result["single_vehicle"]),
                         ("Alquiler por tramos", result["balanced_split"])):
        lines.extend((f"## {title}", ""))
        if route is None:
            lines.extend(("Falta una alternativa elegible para este itinerario.", ""))
            continue
        count = route["change_count"]
        changes = "Sin cambios" if count == 0 else "Un cambio" if count == 1 else f"{count} cambios"
        lines.extend((f"**{price(route['total'])}** · {changes}", ""))
        if count:
            lines.extend((f"Tiempo total estimado de traspaso · {route['transition_minutes']} min.", ""))
        lines.extend((
            "| Vehículo y arrendadora | Recogida | Devolución | Cancelación gratuita hasta | Costo del tramo |",
            "| --- | --- | --- | --- | ---: |",
        ))
        for segment in route["segments"]:
            name = cell(segment["vehicle_name"] or segment["category"])
            provider = cell(segment["provider"])
            pickup = f"{date_time(segment['start'])} · {cell(segment['pickup'])}"
            dropoff = f"{date_time(segment['end'])} · {cell(segment['dropoff'])}"
            deadline = date_time(segment["cancellation_deadline"])
            lines.append(f"| {name} · {provider} | {pickup} | {dropoff} | {deadline} | {price(segment['cost'])} |")
        lines.append("")
        lines.extend(("Pago al recoger en todos los tramos.", ""))
        for position, transition in enumerate(route["transitions"], 1):
            lines.append(f"- Traspaso {position} · {transition['minutes']} min · "
                         f"{price(transition['cost'])} de gastos de cambio.")
        if route["transitions"]:
            lines.append("")
    savings = result["net_savings"]
    if savings is not None:
        difference = Decimal(savings)
        caption = "Ahorro real del alquiler por tramos" if difference >= 0 else "Costo adicional del alquiler por tramos"
        percent = result["savings_percent"]
        suffix = f" ({number(abs(Decimal(percent)))} %)" if percent is not None else ""
        lines.extend((f"**{caption}** · {price(abs(difference))}{suffix}", ""))
    discovery = result.get("discovery", {})
    state = discovery.get("split_status")
    if not result["single_vehicle"] and discovery.get("observed_continuous"):
        observed = discovery["observed_continuous"]
        segment = observed["segments"][0]
        lines.extend(("## Alquiler continuo observado", "",
                      f"{cell(segment['provider'])} · {price(observed['observed_subtotal'])} · pendiente de verificar.", ""))
    if state == "encontrada":
        observed = discovery["observed_split"]
        lines.extend(("## Ruta encontrada", "",
                      "Las cotizaciones cubren las fechas. Falta confirmar las condiciones y los traspasos.", ""))
        for segment in observed["segments"]:
            lines.append(f"- {cell(segment['provider'])} · {date_time(segment['start'])} a {date_time(segment['end'])} · "
                         f"{price(segment['total'])} observado.")
        lines.extend(("", f"**Subtotal de alquileres observados** · {price(observed['observed_subtotal'])}. "
                      "El total de la ruta y el ahorro siguen pendientes.", ""))
    elif state == "parcialmente_encontrada":
        lines.extend(("## Ruta parcialmente encontrada", ""))
        if discovery["missing_continuations"]:
            lines.extend(("Radar identificó las siguientes recogidas que podrían completar el viaje.", ""))
        else:
            lines.extend(("Hace falta una cotización con horarios compatibles para completar el viaje.", ""))
        for item in discovery["missing_continuations"]:
            prefix = item["partial_route"]
            providers = ", ".join(cell(segment["provider"]) for segment in prefix["segments"])
            lines.append(f"- {providers} · {price(prefix['observed_subtotal'])} observado hasta {date_time(item['start'])}. "
                         f"Falta cotizar el alquiler desde esa hora hasta {date_time(item['end'])}.")
        lines.extend(("", "El total combinado y el ahorro siguen pendientes.", ""))
    elif state == "verificada":
        lines.extend(("**Ruta por tramos verificada** con las cotizaciones y transiciones del plan.", ""))
    return "\n".join(lines)
