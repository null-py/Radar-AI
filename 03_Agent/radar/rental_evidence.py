"""Normalize Expedia observations and retain the evidence behind monetary values."""

import csv
import hashlib
import io
import json
import re
from collections import Counter
from datetime import timezone
from decimal import Decimal
from urllib.parse import parse_qs, urlsplit

from .model import instant
from .web_scraper_csv import SOURCE, _capacity, _model, _observed_price, _period

AUTO = {"automático", "automatic"}
FREE = {"cancelación gratuita", "free cancellation"}
PICKUP = {"paga al recoger el auto", "paga al recoger", "pay at pick-up", "pay at pickup"}


def daily_cost(total, days):
    return str((total / days).quantize(Decimal("0.01")))


def _timestamp(value):
    if value:
        try:
            return instant(value).astimezone(timezone.utc).isoformat()
        except ValueError:
            pass
    return None


def normalize_capture(content, *, source, captured_at=None, registered_at=None, zone=None):
    capture = hashlib.sha256(content).hexdigest()
    capture_time = _timestamp(captured_at)
    if captured_at and not capture_time:
        raise ValueError("La fecha de captura debe incluir zona horaria.")
    reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig"), newline=""), strict=True)
    headers = reader.fieldnames or []
    if SOURCE not in headers or len(set(headers)) != len(headers):
        raise ValueError(f"Encabezados inválidos en {source}.")
    offers, rejected, seen = [], [], set()
    duplicate_rows = 0
    for line, row in enumerate(reader, 2):
        provenance = {"captura_id": capture, "archivo": source, "fila": line,
                      "fila_exportada": row.get("web_scraper_order") or None}
        if None in row or any(value is None for value in row.values()):
            rejected.append({**provenance, "motivo": "fila_mal_formada"})
            continue
        def field(name):
            return row.get(name, "").strip() or None

        try:
            start, end, zone_name, duration = _period(row[SOURCE], zone)
            query = parse_qs(urlsplit(row[SOURCE]).query)
        except ValueError:
            rejected.append({**provenance, "motivo": "periodo_invalido"})
            continue
        detail = field("url_oferta")
        # Distinct offer links remain distinct. No temporary URL is an identifier across captures.
        fingerprint = tuple(value for key, value in row.items() if key != "web_scraper_order")
        if fingerprint in seen:
            duplicate_rows += 1
            rejected.append({**provenance, "motivo": "duplicado_exacto"})
            continue
        seen.add(fingerprint)
        price, price_state, evidence = _observed_price(row)
        seats, seats_state = _capacity(field("plazas") or "",
                                       field("plazas_etiqueta") or field("plazas_etiqueta-aria-label") or "")
        start_url = row[SOURCE]
        deadline = _timestamp(field("cancelacion_limite"))
        comparable_query = {k: v for k, v in query.items() if k not in {"sort", "selPageIndex"}}
        search_id = hashlib.sha256(json.dumps(comparable_query, sort_keys=True).encode()).hexdigest()
        marginal_query = {k: v for k, v in comparable_query.items() if k not in {"d2", "date2"}}
        offer = {
            **provenance, "busqueda_id": search_id, "url_busqueda": start_url,
            "capturado_en": _timestamp(field("capturado_en")) or capture_time,
            "recibido_en": field("recibido_en") or registered_at,
            "recogida": start.isoformat(), "devolucion": end.isoformat(),
            "busqueda_sin_devolucion_id": hashlib.sha256(json.dumps(marginal_query, sort_keys=True).encode()).hexdigest(),
            "hora_devolucion": end.time().isoformat(),
            "anticipo_cancelacion": (int((start.astimezone(timezone.utc) - instant(deadline)).total_seconds())
                                     if deadline and instant(deadline) <= start else None),
            "zona_horaria": zone_name, "dias": duration,
            "lugar_recogida": field("recogida_sucursal") or query.get("pickupIATACode", [None])[0],
            "lugar_devolucion": field("devolucion_sucursal") or query.get("dpln", [None])[0],
            "sucursal_recogida": field("recogida_sucursal"), "sucursal_devolucion": field("devolucion_sucursal"),
            "arrendadora": field("arrendadora"), "categoria": field("categoria"),
            "vehiculo": _model(field("modelo_anunciado") or "") or None, "tarifa_id": field("tarifa_id"),
            "referencia_detalle": hashlib.sha256(detail.encode()).hexdigest() if detail else None,
            "transmision": field("transmision"), "plazas": int(seats) if seats else None,
            "cancelacion": field("cancelacion_texto"), "cancelacion_limite": deadline,
            "pago": field("pago_texto"), "kilometraje": field("kilometraje_texto"),
            "combustible": field("combustible_texto"), "proteccion": field("proteccion_texto"),
            "impuestos": field("impuestos_texto") or (
                "incluidos" if re.search(r"includes taxes & fees|taxes and fees included|impuestos y cargos incluidos",
                                         field("tarjeta_texto_original") or "", re.IGNORECASE) else None),
            "cargos": field("cargos_texto"), "deposito": field("deposito_texto"),
            "disponibilidad": field("disponibilidad_texto"),
            "total": str(price[0]) if price else None,
            "moneda": price[1] if price and price[1] != "$" else None,
            "simbolo": "$" if price and price[1] == "$" else None,
            "promedio_diario": daily_cost(price[0], Decimal(duration)) if price else None,
            "evidencia_total": evidence,
            "precio_diario_publicado": field("precio_diario_anunciado"),
            "evidencia_texto": field("tarjeta_texto_original"),
        }
        offer["estados"] = {key: "observado" if value is not None else "no_encontrado"
                           for key, value in offer.items() if key not in {"evidencia_total", "evidencia_texto"}}
        offer["estados"].update(total=price_state, plazas=seats_state,
                                 moneda="ambiguo" if offer["simbolo"] else offer["estados"]["moneda"],
                                 disponibilidad="no_verificado")
        offers.append(offer)
    return offers, {"archivo": source, "sha256": capture, "filas": len(offers) + len(rejected),
                    "duplicados": duplicate_rows, "rechazos": rejected,
                    "estados_totales": dict(Counter(o["estados"]["total"] for o in offers))}
