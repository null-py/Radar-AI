from .report import markdown


def optimization_report(run):
    scope = run["coverage"]
    counts = run["counts"]
    pickup = run["input"]["itinerary"]["pickup"]
    result = run["rankings"]
    lines = [
        "# Radar AI · Comparación de duraciones", "",
        f"- Ejecución {run['execution_id']} · v{run['version']} · {run['mode']}",
        f"- Recogida {markdown(pickup['name'])} · {markdown(pickup['date_time'])}",
        f"- Estado {run['status']} · {scope['complete']}/{scope['planned']} períodos completos",
        f"- Evaluación {markdown(run['evaluation'])}",
        f"- Consultas de disponibilidad {run['queries']['availability']} · "
        f"Detalles {run['queries']['details']} · Reintentos {run['queries']['retries']}",
        f"- Tarifas duplicadas omitidas {run['duplicates_skipped']}",
        f"- Tarifas verificadas {counts['VERIFICADA']} · Pendientes {counts['PENDIENTE']} · "
        f"Descartadas {counts['DESCARTADA']}",
    ]
    if run["excluded_after_expiry"]:
        lines.append(f"- Tarifas verificadas excluidas por vigencia al cierre {run['excluded_after_expiry']}")
    if run["status"] != "completed":
        lines += ["", "La comparación cubre los períodos procesados y las tarifas verificadas con evidencia vigente."]
    if run["status"] in ("incident", "failed"):
        lines += ["", "Ranking para auditoría. La ejecución requiere revisión antes de recomendar una tarifa."]
    lines += ["", "## Menor precio total", ""]
    lines += offer_lines(result["by_total"])
    lines += ["", "## Menor precio medio por día", ""]
    lines += offer_lines(result["by_daily"])
    lines += ["", "## Menor costo marginal por día adicional", ""]
    for pair in result["by_increment"][:10]:
        direct = pair["to"]
        origin = pair["from"]
        lines.append(f"- {markdown(origin['dropoff'])} → {markdown(direct['dropoff'])} · "
                     f"{pair['additional_days']} días adicionales por {pair['price_difference']} "
                     f"{markdown(direct['currency'])} · {pair['marginal_daily']} por día adicional.")
    if not result["by_increment"]:
        lines.append("Se necesitan tarifas verificadas de al menos dos duraciones.")
    if result["context"]:
        selected = result["context"]
        lines += ["", "## Según los días de uso indicados", "",
                  f"Para {run['needed_days']} días, la tarifa verificada de menor precio que cubre el período "
                  f"cuesta {selected['total']} {markdown(selected['currency'])} y devuelve el vehículo el "
                  f"{markdown(selected['dropoff'])}."]
    elif run["needed_days"] is not None:
        lines += ["", f"No hay una tarifa verificada que cubra {run['needed_days']} días en esta ejecución."]
    else:
        lines += ["", "El costo marginal ayuda si puedes usar los días adicionales. Elige la duración según "
                  "tu necesidad y el precio total."]
    lines += ["", "## Consultas y evidencia", "",
              "El JSON conserva los rankings completos. Cada consulta procesada tiene un Daily con la "
              "tarifa, el depósito, los cargos publicados y la evidencia por condición.", "",
              "| Devolución | Estado | Tarifas | Registro |", "| --- | --- | ---: | --- |"]
    for period in run["periods"]:
        record = period.get("record")
        link = f"[Evidencia]({record}/daily.md)" if record else "—"
        lines.append(f"| {markdown(period['dropoff'])} | {markdown(period['status'])} | "
                     f"{period.get('offers_found', 0)} | {link} |")
    if run["errors"]:
        lines += ["", "## Errores", ""]
        lines.extend(f"- {markdown(error['stage'])} · {markdown(error['detail'])}" for error in run["errors"])
    return "\n".join(lines) + "\n"


def offer_lines(rows):
    if not rows:
        return ["Sin tarifas verificadas para esta clasificación."]
    return [f"- {row['days']} días · {row['total']} {markdown(row['currency'])} · "
            f"{row['average_daily']} por día · {markdown(row['provider'])} · "
            f"devolución {markdown(row['dropoff'])} · tarifa {markdown(row['rate_id'])} · "
            f"cancelación gratuita hasta {markdown(row['cancellation_deadline'])} · pago al recoger."
            for row in rows[:10]]
