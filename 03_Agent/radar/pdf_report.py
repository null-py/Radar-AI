import re
import json
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph

from .optimizer import build_plan
from .presentation import day, find_offer, hour, location, money, offer_view, summary_view

INK = HexColor("#182d29")
MUTED = HexColor("#526562")
LINE = HexColor("#d9e3e0")
WASH = HexColor("#edf4f1")
WIDTH, HEIGHT = A4
LEFT = 46
RIGHT = WIDTH - LEFT
RAPID = "https://developers.expediagroup.com/rapid/cars"
TERMS = "https://www.expedia.com/legal/terms"


class Report:
    def __init__(self, output):
        output = Path(output)
        output.parent.mkdir(parents=True, exist_ok=True)
        self.canvas = Canvas(str(output), pagesize=A4)
        self.canvas.setTitle("Radar AI | Comparación de alquiler")
        self.page = 0
        self.y = 720

    def start(self, title, subtitle, anchor=None):
        if self.page:
            self.canvas.showPage()
        self.page += 1
        if anchor:
            self.canvas.bookmarkPage(anchor)
        self.y = 769
        self.text("RADAR AI  /  ALQUILER DE VEHÍCULOS", size=10, bold=True, color=MUTED)
        self.text(title, size=27, bold=True)
        self.text(subtitle, color=MUTED)
        self.y -= 8
        self.rule()
        self.canvas.setFont("Helvetica", 9)
        self.canvas.setFillColor(MUTED)
        self.canvas.drawString(LEFT, 29, "Radar AI")
        self.canvas.drawRightString(RIGHT, 29, f"{self.page}")

    def text(self, text, *, size=11, bold=False, color=INK, width=RIGHT-LEFT, x=LEFT):
        font = "Helvetica-Bold" if bold else "Helvetica"
        style = ParagraphStyle("radar", fontName=font, fontSize=size, leading=size * 1.36, textColor=color)
        box = Paragraph(escape(str(text)), style)
        _, height = box.wrap(width, HEIGHT)
        if self.y - height < 57:
            raise ValueError("El texto excede el espacio del informe PDF")
        box.drawOn(self.canvas, x, self.y - height)
        self.y -= height + 5

    def section(self, title):
        self.y -= 9
        self.text(title, size=14, bold=True)

    def rule(self):
        self.canvas.setStrokeColor(LINE)
        self.canvas.line(LEFT, self.y, RIGHT, self.y)
        self.y -= 14

    def callout(self, title, message):
        self.canvas.setFillColor(WASH)
        self.canvas.roundRect(LEFT, self.y - 58, RIGHT-LEFT, 58, 7, fill=1, stroke=0)
        self.y -= 8
        self.text(title, bold=True, x=LEFT+12, width=RIGHT-LEFT-24)
        self.text(message, size=10, x=LEFT+12, width=RIGHT-LEFT-24)
        self.y -= 15

    def form_fields(self, age, country, days):
        values = (("driver_age", "Edad real", age, 3), ("country_code", "País de venta (2 letras)", country, 2),
                  ("needed_days", "Días de uso (opcional)", days, 2))
        y = self.y
        for index, (key, label, value, limit) in enumerate(values):
            x = LEFT + index * 169
            self.y = y
            self.text(label, bold=True, size=10, x=x, width=158)
            self.canvas.acroForm.textfield(name=key, tooltip=label, value=str(value or ""),
                                          x=x, y=self.y-28, width=151, height=27,
                                          maxlen=limit, fontName="Helvetica", fontSize=11,
                                          borderColor=MUTED, fillColor=white, textColor=INK,
                                          borderWidth=1, forceBorder=True)
        self.y -= 38

    def link(self, label, url):
        top = self.y
        self.text(label, color=MUTED, size=10)
        self.canvas.linkURL(url, (LEFT, self.y+5, RIGHT, top), relative=0)

    def internal_link(self, label, anchor):
        top = self.y
        self.text(label, color=MUTED, size=10)
        self.canvas.linkRect("", anchor, (LEFT, self.y+5, RIGHT, top), relative=0, thickness=0)

    def finish(self):
        self.canvas.save()


def route(item):
    timestamp = item["date_time"]
    return f"{location(item['name'])}  /  {day(timestamp, year=True)} a las {hour(timestamp)}"


def request_page(doc, request, *, first, last, count, editable=False, needed=None):
    itinerary = request["itinerary"]
    doc.start("Tu búsqueda de alquiler", "01  /  Nueva búsqueda")
    doc.section("Recogida fija")
    doc.text(route(itinerary["pickup"]))
    doc.section("Devolución")
    doc.text(f"{location(itinerary['dropoff']['name'])}  /  Hora local {hour(last)}")
    doc.text(f"Del {day(first, year=True)} al {day(last, year=True)}. {count} devoluciones previstas.")
    doc.section("Condiciones que debe cumplir cada tarifa")
    doc.text(f"Transmisión automática. Cancelación gratuita con plazo confirmado. Pago al recoger sin "
             f"prepago obligatorio. Disponibilidad y total en {request['source']['currency']}.")
    categories = ", ".join(request["preferences"]["vehicle_categories"])
    if categories == "any":
        categories = "Cualquier categoría"
    doc.text(f"Vehículo: {categories}. Se aceptan proveedores alternativos. "
             "La preferencia de proveedor solo desempata precios iguales.")
    names = ", ".join(request["preferences"]["preferred_companies"])
    if names:
        doc.text(f"Preferidos: {names}.", size=10, color=MUTED)
    doc.section("Datos del conductor y del mercado")
    age = itinerary["driver_age"]
    country = request["source"]["country_code"]
    if editable:
        doc.form_fields(age, country, needed)
        doc.text("La edad real debe estar entre 30 y 70 años para esta prueba. "
                 "El país es el mercado desde el que se cotiza, con su código de dos letras.", size=10, color=MUTED)
    else:
        doc.text(f"Edad: {age or 'pendiente'}  /  País: {country or 'pendiente'}  /  "
                 f"Días de uso: {needed or 'sin indicar'}")
    doc.section("Control antes de buscar")
    doc.text("La ficha y la consulta deben tener las mismas fechas, horas, sucursales, moneda y condiciones. "
             "Si falta una prueba de una condición obligatoria, la oferta queda pendiente.")


def make_brief(raw, output, now, *, ready=False):
    plan = build_plan(raw, now, require_driver_age=False)
    request = plan["request"]
    combinations = plan["combinations"]
    first, last = (combinations[index]["request"]["itinerary"]["dropoff"]["date_time"] for index in (0, -1))
    doc = Report(output)
    doc.canvas.setSubject(brief_identity(raw))
    request_page(doc, request, first=first, last=last, count=len(combinations), editable=True, needed=plan["needed_days"])
    doc.start("Comparación de resultados", "02  /  TEST-OPT-001")
    doc.callout("Prueba real sin ejecutar", f"0 de {len(combinations)} devoluciones consultadas. No hay cotizaciones verificadas.")
    doc.section("Clasificaciones")
    for title, meaning in (("Menor precio total", "El menor importe entre las tarifas verificadas."),
                           ("Mejor precio diario", "El menor importe promedio por día de alquiler."),
                           ("Mejor valor incremental", "El costo por cada día adicional frente al período anterior comparable.")):
        doc.text(title, bold=True)
        doc.text(meaning, size=10, color=MUTED)
    doc.section("Cómo se calcula")
    doc.text("Precio diario = precio total ÷ días de alquiler.")
    doc.text("Costo marginal diario = (precio nuevo - precio anterior) ÷ "
             "(días nuevos - días anteriores), si se añaden días.")
    doc.text("La duración se obtiene de fechas y horas locales con zona horaria, "
             "comparadas como instantes reales.")
    doc.section("Decisión de alquiler")
    doc.text("La recomendación depende de los días que realmente necesitas. Una tarifa con un requisito "
             "obligatorio incumplido se descarta. Una tarifa sin evidencia suficiente queda pendiente.")
    doc.start("Detalles y verificación", "03  /  Evidencia de cada tarifa")
    doc.callout("Sin tarifas que verificar", "Este documento registra la preparación de la prueba. Los importes quedan vacíos.")
    doc.section("Información que se comprobará")
    doc.text("Empresa y vehículo, fechas, disponibilidad, precio total, cargos adicionales, depósito, "
             "tarjeta, plazo de cancelación y pago al recoger.")
    doc.text("Cada condición debe tener evidencia de la misma tarifa: referencia, fecha de consulta "
             "y dato o cita. Los datos desconocidos permanecen visibles en el informe.")
    doc.section("Acceso para la prueba real")
    if not ready:
        doc.text("El acceso autorizado a Expedia Rapid no está configurado en este entorno.")
    doc.text("Para iniciar la prueba, confirma la edad real y el país de venta. La interfaz pública de "
             "Expedia está sujeta a restricciones de automatización.")
    doc.link("Términos de Expedia / Uso del servicio", TERMS)
    doc.link("Expedia Rapid Car API / Disponibilidad y detalle", RAPID)
    doc.finish()


def make_result(run, folder, output):
    if run.get("task") != "rental_value_optimization":
        raise ValueError("Selecciona el execution.json de una optimización")
    view, choices = summary_view(run)
    periods = run["periods"]
    doc = Report(output)
    request_page(doc, run["input"], first=periods[0]["dropoff"], last=periods[-1]["dropoff"],
                 count=len(periods), needed=run["needed_days"])
    doc.start("Comparación de resultados", "02  /  Opciones verificadas")
    if view["simulation"] or view["test_environment"]:
        doc.callout("Resultados de prueba", "Los importes no son cotizaciones confirmadas de producción.")
    elif run["status"] != "completed":
        doc.callout("Búsqueda incompleta", "Las tarifas mostradas corresponden a las fechas consultadas.")
    doc.text(f"Se revisaron {view['dates_reviewed']} de {len(periods)} devoluciones. "
             f"Se encontraron {view['offers_found']} ofertas.")
    if run["status"] in ("incident", "failed"):
        doc.text("La búsqueda se detuvo. No hay recomendación para esta ejecución.")
    else:
        for key, label in (("lowest", "Menor precio total"), ("daily", "Mejor precio diario"),
                           ("longest", "Mayor duración")):
            card = view["cards"].get(key)
            if not card:
                continue
            doc.section(label)
            doc.text(f"{card['price']}  /  {card['days']} días  /  {card['daily']} por día  /  {card['dates']}")
            doc.internal_link("Ver detalle y evidencia", f"offer-{card['choice']}")
        steps = run["rankings"]["by_increment"]
        doc.section("Mejor valor incremental")
        if steps:
            step = steps[0]
            currency = step["to"]["currency"]
            doc.text(f"{step['additional_days'].rstrip('0').rstrip('.')} días adicionales "
                     f"por {money(step['price_difference'], currency)}. "
                     f"Costo marginal: {money(step['marginal_daily'], currency)} por día adicional.")
        else:
            doc.text("Hace falta verificar al menos dos duraciones comparables.")
        doc.text(view["advice"], size=10)
    for warning in view["warnings"]:
        doc.text(warning, size=10, color=MUTED)
    if not choices:
        doc.start("Detalles y verificación", "03  /  Evidencia")
        doc.text("No hay ofertas verificadas para mostrar.")
    for index, choice in enumerate(choices):
        offer, _ = find_offer(run, folder, choice)
        detail = offer_view(offer)
        doc.start("Detalles y verificación", f"03  /  {detail['company']}", anchor=f"offer-{index}")
        if view["simulation"] or view["test_environment"]:
            doc.text("Datos de una prueba. No constituyen una cotización de producción.", color=MUTED)
        for item in detail["items"]:
            doc.text(f"{item['label']}: {item['value']}", size=10)
        doc.section("Evidencia")
        for entry in detail["evidence"]:
            label = f"{entry['label']} / {entry['seen']}"
            if view["simulation"]:
                doc.text(label, size=9, color=MUTED)
            else:
                doc.link(label, entry["url"])
        doc.text("El registro técnico de la consulta conserva la evidencia completa.", size=9, color=MUTED)
    doc.finish()


def read_brief(pdf, raw, now):
    from pypdf import PdfReader

    reader = PdfReader(pdf)
    if reader.metadata is None or reader.metadata.subject != brief_identity(raw):
        raise ValueError("La ficha no corresponde a esa solicitud de búsqueda")
    fields = reader.get_fields() or {}
    values = {}
    for key in ("driver_age", "country_code", "needed_days"):
        field = fields.get(key)
        if not field or field.get("/FT") != "/Tx":
            raise ValueError(f"Falta el campo de texto {key}")
        values[key] = str(field.get("/V") or "").strip()
    if not re.fullmatch(r"[0-9]{2}", values["driver_age"]) or not re.fullmatch(r"[A-Za-z]{2}", values["country_code"]):
        raise ValueError("Completa la edad real y el código de país antes de buscar")
    days = values["needed_days"]
    if days and not re.fullmatch(r"[0-9]{1,2}", days):
        raise ValueError("Los días de uso deben ser un número entre 1 y 31")
    raw["itinerary"]["driver_age"] = int(values["driver_age"])
    raw["source"]["country_code"] = values["country_code"].upper()
    raw.setdefault("optimization", {})["needed_days"] = int(days) if days else None
    build_plan(raw, now)
    return raw


def brief_identity(raw):
    request = deepcopy(raw)
    request["itinerary"].pop("driver_age", None)
    request["source"].pop("country_code", None)
    request.setdefault("optimization", {}).pop("needed_days", None)
    encoded = json.dumps(request, sort_keys=True, ensure_ascii=False).encode()
    return "Radar AI / ficha / " + sha256(encoded).hexdigest()
