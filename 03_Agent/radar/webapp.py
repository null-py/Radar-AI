import json
import os
import re
from datetime import datetime, timezone
from html import unescape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock
from urllib.parse import urlsplit
from uuid import uuid4
from zoneinfo import ZoneInfo

from .agent import ROOT
from .optimizer import build_plan, save_optimization
from .optimizer_demo import DEMO_NOW, demo_provider, demo_request
from .presentation import find_offer, offer_view, summary_view
from .providers.base import ProviderError
from .source import read_json, unique_fields

FIXTURES = ROOT / "03_Agent" / "fixtures"
ASSETS = ROOT / "03_Agent" / "radar" / "static"
OUTPUT = ROOT / "04_Logs" / "AGENT_Radar" / "Optimizaciones"
AIRPORTS = {"VCE": {"name": "Venice Marco Polo Airport", "airport_code": "VCE",
                    "location_id": "4539222", "timezone": "Europe/Rome"}}


def form_request(form, *, require_country=True):
    if not isinstance(form, dict):
        raise ValueError("Completa el formulario de búsqueda.")
    request = read_json(FIXTURES / "test-opt-001.json")
    request["search_id"] = "RAD-WEB-" + uuid4().hex
    for key in ("pickup", "dropoff"):
        airport_code = form.get(key + "_airport")
        if not isinstance(airport_code, str) or airport_code not in AIRPORTS:
            raise ValueError("Selecciona un aeropuerto disponible.")
        endpoint = AIRPORTS[airport_code]
        date, time = form.get(key + "_date"), form.get(key + "_time")
        if not isinstance(date, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", date):
            raise ValueError("Indica fechas válidas de recogida y devolución.")
        if not isinstance(time, str) or not re.fullmatch(r"[0-9]{2}:[0-9]{2}", time):
            raise ValueError("Indica la hora de recogida y devolución.")
        naive = datetime.fromisoformat(f"{date}T{time}")
        zone = ZoneInfo(endpoint["timezone"])
        first, second = (naive.replace(tzinfo=zone, fold=fold) for fold in (0, 1))
        if first.utcoffset() != second.utcoffset():
            raise ValueError("Elige una hora local inequívoca para el itinerario.")
        request["itinerary"][key] = {**endpoint, "date_time": first.isoformat()}
    request["itinerary"]["driver_age"] = form.get("driver_age")
    request["optimization"]["needed_days"] = form.get("needed_days")
    country = form.get("country_code")
    request["source"]["country_code"] = country
    if (require_country or country is not None) and (not isinstance(country, str) or not re.fullmatch(r"[A-Z]{2}", country)):
        raise ValueError("Indica el país desde el que buscas.")
    category = form.get("category", "any")
    if category not in ("any", "compact", "economy", "suv"):
        raise ValueError("Selecciona una preferencia de vehículo válida.")
    request["preferences"]["vehicle_categories"] = [category]
    return request


class RadarWeb:
    def __init__(self, provider, destination=OUTPUT):
        self.provider = provider
        self.destination = destination
        self.live_lock = Lock()
        self.results = {}
        now = lambda: DEMO_NOW
        demo = build_plan(demo_request(FIXTURES), now())
        sample = read_json(FIXTURES / "expedia-detalle-sintetico.json")
        run, folder = save_optimization(demo, lambda: demo_provider(sample, now),
                                        destination / "Simulaciones", demo=True, utc_now=now)
        self.demo = self.add_result(run, folder)

    def add_result(self, run, folder):
        view, choices = summary_view(run)
        key = uuid4().hex
        self.results[key] = (run, folder, choices)
        return {**view, "key": key}

    def live(self, form):
        plan = build_plan(form_request(form), datetime.now(timezone.utc))
        if not self.ready():
            raise ProviderError("rapid_configuration_missing", stop=True)
        if not self.live_lock.acquire(blocking=False):
            raise ValueError("Hay otra búsqueda en curso. Espera a que termine.")
        try:
            run, folder = save_optimization(plan, self.provider, self.destination,
                                             environment=os.getenv("RADAR_RAPID_HOST", "test.ean.com"))
            return self.add_result(run, folder)
        finally:
            self.live_lock.release()

    @staticmethod
    def ready():
        return all(os.getenv(key) for key in ("RADAR_RAPID_ACCESS_TOKEN", "RADAR_RAPID_TRAFFIC_PROFILE"))


def serve(port, provider):
    app = RadarWeb(provider)

    class Handler(BaseHTTPRequestHandler):
        def address_ok(self):
            host = self.headers.get("Host")
            return host == f"127.0.0.1:{self.server.server_port}"

        def respond(self, status, data, kind="application/json", filename=None):
            if kind == "application/json":
                data = json.dumps(data, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'")
            if filename:
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if not self.address_ok():
                return self.respond(403, {"error": "Abre Radar desde su dirección local."})
            path = urlsplit(self.path).path
            static = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
                      "/style.css": ("style.css", "text/css")}
            if path in static:
                name, kind = static[path]
                return self.respond(200, (ASSETS / name).read_bytes(), kind)
            if path == "/api/demo":
                return self.respond(200, {"result": app.demo, "ready": app.ready()})
            match = re.fullmatch(r"/api/results/([a-f0-9]{32})/(offer/([0-9])|audit|daily|technical)", path)
            if not match or match[1] not in app.results:
                return self.respond(404, {"error": "No encontramos este resultado."})
            run, folder, choices = app.results[match[1]]
            if match[2] == "audit":
                return self.respond(200, (folder / "execution.json").read_bytes(), "text/plain", "radar-auditoria.json")
            if match[2] == "daily":
                return self.respond(200, (folder / "daily.md").read_bytes(), "text/plain", "radar-daily.md")
            if match[2] == "technical":
                plain = unescape((folder / "daily.md").read_text(encoding="utf-8"))
                return self.respond(200, plain.encode(), "text/plain")
            try:
                offer, _ = find_offer(run, folder, choices[int(match[3])])
                return self.respond(200, offer_view(offer))
            except (IndexError, OSError, ValueError, StopIteration):
                return self.respond(404, {"error": "Los detalles de esta oferta no están disponibles."})

        def do_POST(self):
            origin = f"http://127.0.0.1:{self.server.server_port}"
            if not self.address_ok() or self.headers.get("Origin") != origin:
                return self.respond(403, {"error": "Abre Radar desde su dirección local."})
            if urlsplit(self.path).path != "/api/search":
                return self.respond(404, {"error": "Función no disponible."})
            if self.headers.get_content_type() != "application/json":
                return self.respond(415, {"error": "Formato de solicitud no válido."})
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 8192:
                    return self.respond(413, {"error": "La solicitud es demasiado grande."})
                form = json.loads(self.rfile.read(length), object_pairs_hook=unique_fields)
                return self.respond(200, app.live(form))
            except ProviderError:
                return self.respond(503, {"error": "El acceso autorizado a Expedia todavía no está configurado."})
            except (ValueError, RecursionError):
                return self.respond(400, {"error": "Revisa las fechas, los horarios, el país y la edad. "
                                                  "Radar admite hasta 31 devoluciones y edades entre 30 y 70 años."})
            except OSError:
                return self.respond(500, {"error": "No pudimos guardar la búsqueda. Intenta de nuevo."})

    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        print(f"Radar AI · http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
