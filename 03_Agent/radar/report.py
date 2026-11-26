import json
import os
import tempfile
from pathlib import Path


def markdown(value):
    # Treat extracted text as inert in Markdown renderers.
    text = str(value).replace("\n", " ").replace("\r", " ")
    return "".join(f"&#{ord(char)};" if char in "\\`*_{}[]<>()!|&#@" else char for char in text)


def report(run):
    if run["task"] == "rental_value_optimization":
        from .optimizer_report import optimization_report

        return optimization_report(run)
    counts = run["counts"]
    lines = [
        "# RADAR AI — DAILY REPORT", "",
        "## 1. Objetivo del día", "",
        "Buscar ofertas con evidencia comercial suficiente.", "",
        "## 2. Ejecuciones", "",
        f"- Ejecución {run['execution_id']} · {run['date']} · {run['mode']}",
        f"- Estado {run['status']} · Validación {run['input_validation']}",
        f"- Duración {run['duration_seconds']} s",
    ]
    request = run["input"]
    if request and request.get("schema_version") == "2.0.0":
        itinerary = request["itinerary"]
        for name in ("pickup", "dropoff"):
            endpoint = itinerary[name]
            lines.append("- " + markdown(f"{name} · {endpoint['name']} · {endpoint['date_time']}"))
        lines.append("- Moneda " + markdown(request["source"]["currency"]))
        coverage = run["coverage"]
        lines.append("- Cobertura " + markdown(f"{coverage['status']} · {coverage['reason']}"))
        if run.get("source_search_url"):
            lines.append("- Referencia de búsqueda " + markdown(run["source_search_url"]))
        if itinerary["driver_age"] is None:
            lines.append("- Edad sin confirmar. Los importes observados son provisionales.")
    elif request:
        lines.append("- " + markdown(" · ".join(request[key] for key in (
            "pickup_location", "pickup", "return", "company", "category", "currency"
        ))))
    lines += ["", "## 3. Resultados", "",
              f"- {counts['VERIFICADA']} verificadas · {counts['PENDIENTE']} pendientes · "
              f"{counts['DESCARTADA']} descartadas"]
    for offer in run["offers"]:
        lines += ["", f"### {markdown(offer['id'])} · {offer['status']}", "",
                  f"- URL {markdown(offer['url'])}",
                  f"- Consulta {markdown(offer['observed_at'])}"]
        if "rate_id" in offer:
            lines.extend([f"- Tarifa {markdown(offer['rate_id'])}",
                          f"- {offer['priority']} · {markdown(offer['provider'] or 'Proveedor sin confirmar')}"])
        for key, item in offer["checks"].items():
            rendered = f"- **{markdown(key)}** · {item['state']} · {markdown(item['reason'])}"
            if item["value"] is not None:
                rendered += " · " + markdown(json.dumps(item["value"], ensure_ascii=False))
            lines.append(rendered)
            proof = item["evidence"]
            if proof:
                original = proof.get("quote")
                if original is None:
                    original = json.dumps(proof["source_data"], ensure_ascii=False)
                lines.append(f"  - «{markdown(original)}» · {markdown(proof['url'])} "
                             f"· {markdown(proof['observed_at'])}")
                if proof.get("reviewer"):
                    lines.append(f"  - Revisión {markdown(proof['reviewer'])}")
                if proof.get("capture"):
                    lines.append(f"  - Captura {markdown(proof['capture'])}")
    lines += ["", "## 4. Comportamiento observado", "",
              "Se aplicaron los requisitos registrados al material recibido.",
              "", "## 5. Errores", ""]
    lines += [f"- {markdown(error['stage'])} · {markdown(error['detail'])}"
              for error in run["errors"]] or ["Sin errores registrados."]
    lines += ["", "## 6. Intervención humana", "",
              "Registrada." if run["human_intervention"] else "Sin intervención registrada.",
              "", "## 7. Aprendizajes", ""]
    lines += [f"- {markdown(item)}" for item in run["observations"]] or ["Sin patrones registrados."]
    lines += ["", "## 8. Mejoras propuestas", ""]
    lines += [f"- {markdown(item)}" for item in run["proposals"]] or ["Sin propuestas."]
    lines += ["", "## 9. Evaluación", "",
              f"- Tasa de verificación {run['verification_rate']:.1%}",
              "- Precisión y cobertura requieren revisión con datos de referencia.",
              "", "## 10. Próximos pasos", ""]
    lines += (["Revisar el incidente y conservar la evidencia antes de reanudar."]
              if run["status"] == "incident" else
              ["Revisar los campos sin confirmar antes de presentar una oferta pendiente."])
    return "\n".join(lines) + "\n"


def save(run, root):
    parent = Path(root) / run["date"]
    parent.mkdir(parents=True, exist_ok=True)
    destination = parent / run["execution_id"]
    with tempfile.TemporaryDirectory(dir=parent) as staging:
        folder = Path(staging) / "run"
        folder.mkdir()
        (folder / "execution.json").write_text(
            json.dumps(run, ensure_ascii=False, allow_nan=False, indent=2) + "\n", encoding="utf-8"
        )
        (folder / "daily.md").write_text(report(run), encoding="utf-8")
        if run["task"] == "rental_value_optimization":
            from .presentation import user_report

            (folder / "resultado.md").write_text(user_report(run), encoding="utf-8")
        os.rename(folder, destination)
    return destination
