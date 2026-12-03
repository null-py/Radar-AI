"""Run authorized Expedia searches from Chrome and archive results for the Radar chat."""

import os
from datetime import datetime, timezone
from threading import Lock, Thread
from uuid import uuid4

from .agent import ROOT, execute_search
from .input import read_request
from .model import amount, instant
from .optimizer import DAY, build_plan, duration_seconds, save_optimization
from .report import save
from .webapp import form_request

DESTINATION = ROOT / "04_Logs" / "AGENT_Radar"


def configured():
    return (os.getenv("RADAR_RAPID_HOST") == "api.ean.com"
            and all((os.getenv(key) or "").strip()
                    for key in ("RADAR_RAPID_ACCESS_TOKEN", "RADAR_RAPID_TRAFFIC_PROFILE")))


def prepare(form, now):
    data = {
        **form, "pickup_airport": "VCE", "dropoff_airport": "VCE",
        "country_code": form["country_code"].strip().upper(),
    }
    raw = form_request(data)
    raw["requirements"]["passengers"] = {"min": 2, "max": 5}
    if data["driver_age"] is not None:
        raw["execution"]["require_age_evidence"] = True
    if data["mode"] == "single":
        return read_request(raw, now)
    if data.get("earliest_dropoff_date"):
        raw["optimization"]["earliest_dropoff_date"] = data["earliest_dropoff_date"]
    return build_plan(raw, now)


class RapidPanel:
    def __init__(self):
        self.lock = Lock()
        self.jobs = {}

    def start(self, form):
        if not configured():
            raise PermissionError("Configura el acceso de producción de Expedia Rapid en el servidor.")
        params = prepare(form, datetime.now(timezone.utc))
        with self.lock:
            if any(entry["status"] == "running" for entry in self.jobs.values()):
                raise RuntimeError("Ya hay una consulta en curso.")
            job = uuid4().hex
            if len(self.jobs) >= 20:
                self.jobs.pop(next(iter(self.jobs)))
            self.jobs[job] = {"status": "running"}
        Thread(target=self.run, args=(job, form["mode"], params), daemon=True).start()
        return job

    def get(self, job):
        with self.lock:
            return self.jobs.get(job)

    def run(self, job, mode, params):
        from .__main__ import live_provider

        try:
            if mode == "periods":
                run, folder = save_optimization(params, live_provider, DESTINATION / "Optimizaciones",
                                                environment="api.ean.com")
            else:
                run = execute_search(lambda: params, None, datetime.now(timezone.utc),
                                     provider_factory=live_provider)
                folder = save(run, DESTINATION)
            record = (folder / "execution.json").relative_to(ROOT).as_posix()
            result = {
                "status": run["status"], "record": record, "counts": run["counts"],
                "coverage": run["coverage"], "queries": run.get("queries", run.get("requests", {})),
                "rankings": run.get("rankings"),
            }
            if mode == "single" and run["status"] in ("completed", "partial"):
                itinerary = params["itinerary"]
                start, end = (instant(itinerary[key]["date_time"]) for key in ("pickup", "dropoff"))
                days = duration_seconds(start, end) / DAY
                result["best"] = [
                    {"provider": offer["provider"], "vehicle": offer["checks"]["vehicle_name"]["value"],
                     "passengers": offer["checks"]["passengers"]["value"],
                     "deadline": offer["checks"]["cancellation"]["value"]["deadline"],
                     "currency": offer["checks"]["price"]["value"]["currency"],
                     "total": offer["checks"]["price"]["value"]["total"],
                     "daily": str(round(amount(offer["checks"]["price"]["value"]["total"]) / days, 2))}
                    for offer in run["offers"][:5] if offer["status"] == "VERIFICADA"
                ]
        except (OSError, ValueError, RuntimeError):
            result = {"status": "failed", "message": "Radar no pudo completar o guardar la consulta."}
        with self.lock:
            self.jobs[job] = result
