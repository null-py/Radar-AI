import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from time import monotonic
from uuid import uuid4
from zoneinfo import ZoneInfo

from .input import read_request
from .model import label
from .providers.base import ProviderError
from .source import extract, read_json
from .verify import UNKNOWN, compare, verify
from .v2 import finalize, incident, process_capture

ROOT = Path(__file__).resolve().parents[2]
MAX_OFFERS = 100
MAX_AGE = 1800
MAX_CONSECUTIVE_ERRORS = 3


def skill_versions(*, v2=False):
    versions = {}
    for path in sorted((ROOT / "00_Governance" / "Skills").glob("*/SKILL.md")):
        if not v2 and path.parent.name in {
            "expedia-adapter", "evidence-integrity", "provider-priority", "radar-buscar-expedia",
            "radar-calcular-alquiler", "radar-configurar-web-scraper",
            "radar-optimizar-itinerario",
        }:
            continue
        header = path.read_text(encoding="utf-8").split("---", 2)[1]
        version = re.search(r'^  version: "(\d+\.\d+\.\d+)"$', header, re.MULTILINE)
        if version is None:
            raise ValueError(f"Skill sin versión válida: {path.parent.name}")
        versions[path.parent.name.replace("-", "_")] = version[1]
    return versions


def run_search(request_path, source_path, now, *, demo=False, provider_factory=None):
    return execute_search(lambda: read_json(request_path), lambda: read_json(source_path), now,
                          demo=demo, provider_factory=provider_factory)


def execute_search(load_request, load_capture, now, *, demo=False, provider_factory=None,
                   utc_now=lambda: datetime.now(timezone.utc)):
    start = monotonic()
    run = {
        "agent": "Radar AI",
        "execution_id": f"RAD-{uuid4().hex}",
        "date": now.astimezone(ZoneInfo("America/Santo_Domingo")).date().isoformat(),
        "started_at": now.astimezone(timezone.utc).isoformat(),
        "mode": "simulación" if demo else "evidencia",
        "task": "rental_search",
        "status": "completed",
        "input_validation": "not_run",
        "input": None,
        "errors": [],
        "offers": [],
        "human_intervention": False,
        "skill_versions": skill_versions(),
    }
    stage = "validator"
    try:
        raw_request = load_request()
        if isinstance(raw_request, dict) and raw_request.get("schema_version") == "2.0.0":
            run.update(schema_version="2.0.0", skill_versions=skill_versions(v2=True),
                       offers_found=0, coverage={"status": "partial", "reason": "capture_not_processed"})
        run["input"] = read_request(raw_request, now)
        run["input_validation"] = "passed"
        stage = "search_engine"
        if run["input"].get("schema_version") == "2.0.0":
            if provider_factory is not None:
                if run["input"]["source"]["mode"] != "authorized_api":
                    raise ValueError("La consulta en directo requiere el modo authorized_api")
                if not demo:
                    run["mode"] = "api_autorizada"
                batch = provider_factory().capture(run["input"])
                now = utc_now()
            else:
                batch = load_capture()
            process_capture(run, batch, now, start)
        else:
            if provider_factory is not None:
                raise ValueError("La integración Expedia requiere una solicitud v2")
            process_legacy(run, load_capture(), now)
    except ProviderError as exc:
        incident(run, exc.code, "expedia_adapter")
    except (OSError, ValueError, RecursionError) as exc:
        if stage == "validator":
            run["input_validation"] = "failed"
        run["status"] = "failed"
        run["errors"].append({"stage": stage, "detail": str(exc)})
    if run["status"] == "completed" and run["errors"]:
        run["status"] = "partial"
    if run.get("schema_version") == "2.0.0":
        finalize(run)
    else:
        run["offers"] = compare(run["offers"])
        counts = Counter(item["status"] for item in run["offers"])
        run["counts"] = {state: counts[state] for state in ("VERIFICADA", "PENDIENTE", "DESCARTADA")}
        run["offers_found"] = sum(counts.values()) + sum(
            error["stage"] == "offer_extractor" for error in run["errors"]
        )
        run["verification_rate"] = counts["VERIFICADA"] / run["offers_found"] if run["offers_found"] else 0
    run["duration_seconds"] = round(monotonic() - start, 4)
    analyze(run)
    return run


def process_legacy(run, batch, now):
    if not isinstance(batch, dict):
        raise ValueError("La captura debe ser un objeto JSON")
    run["human_intervention"] = batch.get("human_intervention") is True
    if label(batch.get("incident")):
        run["status"] = "incident"
        run["errors"].append({"stage": "search_engine", "detail": batch["incident"]})
        return
    candidates = batch.get("offers")
    if not isinstance(candidates, list):
        raise ValueError("Falta la lista offers")
    if len(candidates) > MAX_OFFERS:
        run["status"] = "incident"
        run["errors"].append({"stage": "search_engine", "detail": "Se superó el límite de ofertas"})
        return
    process(run, candidates, now)


def process(run, candidates, now):
    seen = set()
    consecutive_errors = 0
    for position, candidate in enumerate(candidates, start=1):
        try:
            offer = extract(candidate, now, MAX_AGE)
            if offer["id"] in seen:
                raise ValueError("Identificador duplicado en el lote")
        except ValueError as exc:
            consecutive_errors += 1
            run["errors"].append({"stage": "offer_extractor", "detail": f"Oferta {position}. {exc}"})
            if consecutive_errors == MAX_CONSECUTIVE_ERRORS:
                run["status"] = "incident"
                break
            continue
        seen.add(offer["id"])
        consecutive_errors = 0
        run["offers"].append(verify(offer, run["input"], now, MAX_AGE))


def analyze(run):
    missing = Counter(field for offer in run["offers"] for field, result in offer["checks"].items()
                      if result["state"] == UNKNOWN)
    run["observations"] = [f"{field} quedó sin confirmar en {count} ofertas."
                           for field, count in sorted(missing.items()) if count >= 2]
    run["proposals"] = [
        f"Revisar las fuentes de {field} y ensayar una mejora de extracción con casos etiquetados."
        for field, count in sorted(missing.items()) if count >= 2
    ]
