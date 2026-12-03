"""Record the receipt and quoted rental period of local Web Scraper CSVs."""

import csv
import hashlib
import io
import json
import re
from collections import Counter
from datetime import date, datetime, time, timezone
from decimal import Decimal
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from time import sleep
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo

from .evidence import clean_text
from .model import amount

SOURCE = "web_scraper_start_url"
METADATA = ("recibido_en", "recogida", "devolucion", "zona_horaria_alquiler", "dias_alquiler")
MAX_BYTES = 10 * 1024 * 1024
RECEIPT_ZONE = ZoneInfo("America/Santo_Domingo")
_MONEY = r"(?:US\$|CA\$|MX\$|USD\s*|EUR\s*|GBP\s*|CAD\s*|MXN\s*|[$€£])\s*[0-9][0-9.,]*"
_TOTAL_TEXT = re.compile(
    rf"(?:Total:\s*({_MONEY})|({_MONEY})\s+total(?=\b|includes\b|incluye\b))", re.IGNORECASE,
)


def _instant(day, hour, zone):
    match = re.fullmatch(r"(\d{1,2}):?(\d{2})(AM|PM)?", hour.upper())
    if not match:
        raise ValueError("La hora de alquiler de la URL tiene un formato desconocido.")
    hours, minutes = map(int, match.groups()[:2])
    if match[3]:
        if not 1 <= hours <= 12:
            raise ValueError("La hora AM/PM del alquiler es inválida.")
        hours = hours % 12 + (12 if match[3] == "PM" else 0)
    local = datetime.combine(date.fromisoformat(day), time(hours, minutes))
    first = local.replace(tzinfo=zone, fold=0)
    second = local.replace(tzinfo=zone, fold=1)
    if first.utcoffset() != second.utcoffset():
        raise ValueError("La hora local es ambigua o inexistente en la zona del alquiler.")
    return first


def _period(url, explicit_zone):
    parts = urlsplit(url)
    if (parts.scheme != "https" or parts.hostname not in {"www.expedia.com", "expedia.com"}
            or parts.path.rstrip("/") != "/carsearch"):
        raise ValueError("Se esperaba una URL de búsqueda de autos de Expedia en el CSV.")
    params = parse_qs(parts.query)

    def one(key):
        values = params.get(key, [])
        if len(values) != 1:
            raise ValueError(f"Falta un valor único para {key} en la URL de búsqueda.")
        return values[0]

    zone = explicit_zone
    if (zone is None and params.get("pickupIATACode") == ["VCE"]
            and params.get("dropoffIATACode", ["VCE"]) == ["VCE"]):
        zone = ZoneInfo("Europe/Rome")
    if zone is None:
        raise ValueError("Indica la zona IANA del alquiler con --zona-horaria.")
    pickup = _instant(one("d1"), one("time1"), zone)
    dropoff = _instant(one("d2"), one("time2"), zone)
    seconds = (dropoff.astimezone(timezone.utc) - pickup.astimezone(timezone.utc)).total_seconds()
    if seconds <= 0:
        raise ValueError("La devolución debe ser posterior a la recogida.")
    days = Decimal(int(seconds)) / Decimal(86400)
    return pickup, dropoff, zone.key, format(days, "f")


def register_csv(path: Path, destination: Path, zone: ZoneInfo | None = None):
    with path.open("rb") as stream:
        body = stream.read(MAX_BYTES + 1)
    return register_body(body, destination, zone)


def register_export(path: Path, destination: Path, zone: ZoneInfo | None = None):
    groups = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.reader(stream, strict=True)
        columns = _export_columns(rows)
        source_index = columns.index(SOURCE)
        for row in rows:
            if len(row) != len(columns):
                raise ValueError("El CSV contiene filas incompletas.")
            groups.setdefault(row[source_index], []).append(row)
    if not groups:
        raise ValueError("El CSV está vacío.")
    entries = []
    for index, group in enumerate(groups.values(), 1):
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(columns)
        writer.writerows(group)
        original = f"{path.name} · búsqueda {index}"
        try:
            target, _ = register_body(output.getvalue().encode("utf-8"), destination, zone)
            entries.append({"original": original, "archivo": target.name})
        except (ValueError, csv.Error) as exc:
            entries.append({"original": original, "archivo": None, "error": str(exc)})
    if not any(entry["archivo"] for entry in entries):
        raise ValueError(f"No hay búsquedas válidas en el CSV. {entries[0]['error']}")
    return archive_folder(destination, path.name, entries)


def _export_columns(reader):
    columns = next(reader, [])
    if SOURCE not in columns or len(set(columns)) != len(columns) or set(columns) & set(METADATA):
        raise ValueError("Se esperaba el CSV original de Web Scraper con encabezados únicos.")
    return columns


def _export_rows(body):
    if len(body) > MAX_BYTES:
        raise ValueError("El CSV supera el límite de 10 MiB.")
    reader = csv.reader(io.StringIO(body.decode("utf-8-sig"), newline=""), strict=True)
    columns = _export_columns(reader)
    rows = list(reader)
    if not rows or any(len(row) != len(columns) for row in rows):
        raise ValueError("El CSV está vacío o contiene filas incompletas.")
    return columns, rows


def audit_export(path, sitemap, zone=None):
    """Compare priced exports with the exact dates and query filters in a sitemap."""
    from urllib.parse import parse_qsl

    def identity(url):
        _period(url, zone)
        parts = urlsplit(url)
        return tuple(sorted(parse_qsl(parts.query, keep_blank_values=True)))

    if not isinstance(sitemap, dict) or not isinstance(sitemap.get("startUrl"), list) or not sitemap["startUrl"]:
        raise ValueError("El sitemap debe contener una lista startUrl con las búsquedas previstas.")
    require_free = any(isinstance(selector, dict) and selector.get("id") == "filtro_cancelacion_gratuita"
                       for selector in sitemap.get("selectors", []))
    expected = {}
    for url in sitemap["startUrl"]:
        if not isinstance(url, str):
            raise ValueError("Cada búsqueda del sitemap debe ser una URL.")
        key = identity(url)
        if key in expected:
            raise ValueError("El sitemap contiene búsquedas duplicadas.")
        expected[key] = url

    observed, priced, inconsistent, unexpected = set(), set(), set(), set()
    rejected_rows = total_rows = 0
    exported, unique = Counter(), Counter()
    seen = set()
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.reader(stream, strict=True)
        columns = _export_columns(rows)
        for values in rows:
            if len(values) != len(columns):
                raise ValueError("El CSV contiene filas incompletas.")
            total_rows += 1
            row = dict(zip(columns, values))
            try:
                key = identity(row[SOURCE])
            except ValueError:
                unexpected.add(row[SOURCE])
                continue
            if key not in expected:
                unexpected.add(row[SOURCE])
                continue
            card = tuple(value for name, value in row.items() if name not in (SOURCE, "web_scraper_order"))
            if not any(value.strip() for value in card):
                continue
            observed.add(key)
            exported[key] += 1
            signature = (key, hashlib.sha256(json.dumps(card, ensure_ascii=False).encode()).digest())
            if signature not in seen:
                seen.add(signature)
                unique[key] += 1
            total = next((row.get(name) for name in ("precio_total_mostrado", "Precio total", "price2")
                          if row.get(name, "").strip()), "")
            if _observed_price({**row, "precio_total_mostrado": total})[0] is None:
                continue
            filters = dict(key)
            seats, _ = _capacity(row.get("plazas", ""), row.get("plazas_etiqueta") or row.get("plazas_etiqueta-aria-label", ""))
            automatic = row.get("transmision", "").strip().casefold()
            cancellation = row.get("cancelacion_texto", "").strip().casefold()
            needs_free = require_free or filters.get("selCan") == "FREE_CANCELLATION"
            if ((filters.get("selCap") == "TWO_TO_FIVE" and seats not in {"2", "3", "4", "5"})
                    or (filters.get("selOpt") == "AUTO_TRANSMISSION" and automatic not in {"automático", "automatic"})
                    or (needs_free and cancellation not in {"cancelación gratuita", "free cancellation"})):
                inconsistent.add(key)
                rejected_rows += 1
            else:
                priced.add(key)

    missing, periods = [], []
    for key, url in expected.items():
        start, end, timezone_name, _ = _period(url, zone)
        state = "filtros_sin_confirmar" if key in inconsistent else (
            "con_precio" if key in priced else "sin_total_legible" if key in observed else "sin_filas_exportadas"
        )
        period = {"recogida": start.isoformat(), "devolucion": end.isoformat(),
                  "zona_horaria": timezone_name, "url": url, "estado": state}
        periods.append({**period, "tarjetas_exportadas": exported[key], "tarjetas_sin_duplicados_exactos": unique[key]})
        if state != "con_precio":
            missing.append(period)
    periods.reverse()
    return {"completo": not missing and not unexpected, "previstos": len(expected), "con_precio": len(priced),
            "pendientes": missing, "urls_fuera_del_sitemap": len(unexpected), "filas_exportadas": total_rows,
            "tarjetas_sin_duplicados_exactos": sum(unique.values()), "periodos": periods,
            "filas_sin_filtros_confirmados": rejected_rows}


def register_body(body: bytes, destination: Path, zone: ZoneInfo | None = None):
    columns, rows = _export_rows(body)
    source_index = columns.index(SOURCE)
    urls = {row[source_index] for row in rows if row[source_index]}
    if len(urls) != 1 or any(not row[source_index] for row in rows):
        raise ValueError("Cada archivo debe contener una sola búsqueda con su URL completa.")
    pickup, dropoff, zone_name, days = _period(next(iter(urls)), zone)
    digest = hashlib.sha256(body + b"\x00" + zone_name.encode()).hexdigest()[:16]
    target = destination / f"alquiler-{pickup:%Y-%m-%d}-a-{dropoff:%Y-%m-%d}-{digest}.csv"
    if target.exists():
        return target, False
    destination.mkdir(parents=True, exist_ok=True)
    received = datetime.now(RECEIPT_ZONE).isoformat(timespec="seconds")
    metadata = [received, pickup.isoformat(), dropoff.isoformat(), zone_name, days]
    with NamedTemporaryFile("w", newline="", encoding="utf-8-sig", dir=destination, delete=False) as output:
        temporary = Path(output.name)
        try:
            writer = csv.writer(output)
            writer.writerow([*METADATA, *columns])
            writer.writerows([*metadata, *row] for row in rows)
            output.close()
            try:
                target.hardlink_to(temporary)
            except FileExistsError:
                return target, False
        finally:
            temporary.unlink(missing_ok=True)
    return target, True


def read_receipt(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        row = next(reader)
        airport = parse_qs(urlsplit(row[SOURCE]).query).get("pickupIATACode")
        zone_label = "Venecia" if airport == ["VCE"] and row["zona_horaria_alquiler"] == "Europe/Rome" else None
        return {**{key: row[key] for key in METADATA}, "archivo": path.name, "ciudad_alquiler": zone_label}


def recent_receipts(folder, limit=10):
    candidates = sorted(folder.glob("alquiler-*.csv"), key=lambda path: path.stat().st_mtime_ns, reverse=True)
    return [read_receipt(path) for path in candidates[:limit]]


def archive_folder(folder, name, files):
    entries = []
    sources = {}
    for file in files:
        original = clean_text(file["original"])
        if file["archivo"] is None:
            entries.append({"original": original, "error": clean_text(file["error"])})
            continue
        source = folder / file["archivo"]
        if not source.is_file() or source.is_symlink():
            raise ValueError("Un CSV de la carpeta ya no está registrado en Radar.")
        if source.name not in sources:
            rows = _priced_rows(source)
            sources[source.name] = {**read_receipt(source), "ofertas_visibles": len(rows)}
        entries.append({"original": original, **sources[source.name]})
    if not sources:
        raise ValueError("La carpeta no contiene CSV válidos para establecer su período.")

    records = list(sources.values())
    start = min(record["recogida"][:10] for record in records)
    end = max(record["devolucion"][:10] for record in records)
    identity = json.dumps([name, sorted(f"{entry['original']}:{entry.get('archivo', '')}" for entry in entries)], ensure_ascii=False)
    digest = hashlib.sha256(identity.encode()).hexdigest()[:16]
    parent = folder / "Carpetas"
    parent.mkdir(exist_ok=True)
    target = parent / f"cotizaciones-{start}-a-{end}-{digest}"
    summary = target / "resumen.json"
    if summary.is_file():
        return json.loads(summary.read_text(encoding="utf-8"))

    result = {"nombre_original": clean_text(name), "carpeta": target.name, "desde": start, "hasta": end,
              "validos": sum("archivo" in entry for entry in entries), "archivos": entries}
    with TemporaryDirectory(dir=parent, prefix=".carpeta-") as temporary:
        staging = Path(temporary)
        for filename in sources:
            (staging / filename).hardlink_to(folder / filename)
        (staging / "resumen.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        try:
            staging.rename(target)
        except OSError:
            if not summary.is_file():
                raise
            return json.loads(summary.read_text(encoding="utf-8"))
    return result


def recent_folders(folder, limit=10):
    summaries = (folder / "Carpetas").glob("cotizaciones-*/resumen.json")
    ordered = sorted(summaries, key=lambda path: path.stat().st_mtime_ns, reverse=True)
    return [json.loads(path.read_text(encoding="utf-8")) for path in ordered[:limit]]


def registered_periods(folder: Path, pickup_airport: str, dropoff_airport: str, dropoff_location_id: str):
    """Index registered CSVs for the requested offices by their exact pickup and return instants."""
    if not folder.is_dir():
        raise ValueError("La carpeta de CSV registrados no existe.")
    periods = {}
    for path in sorted(folder.glob("alquiler-*.csv")):
        with path.open(encoding="utf-8-sig", newline="") as stream:
            row = next(csv.DictReader(stream), None)
        if not row or not all(row.get(key) for key in (*METADATA, SOURCE)):
            continue
        params = parse_qs(urlsplit(row[SOURCE]).query)
        if params.get("pickupIATACode") != [pickup_airport]:
            continue
        if params.get("dropoffIATACode", [dropoff_airport]) != [dropoff_airport]:
            continue
        location = params.get("dpln")
        if location != [dropoff_location_id] and (location or params.get("dropoffIATACode") != [dropoff_airport]):
            continue
        period = (row["recogida"], row["devolucion"], row["zona_horaria_alquiler"])
        periods.setdefault(period, []).append(path.name)
    return periods


def _total(value, currency):
    match = re.fullmatch(
        r"(?:(?:total)\s*:\s*)?(?:(USD|EUR|GBP|CAD|MXN|US\$|CA\$|MX\$|[$€£])\s*)?"
        r"([0-9][0-9.,]*)(?:\s+(USD|EUR|GBP|CAD|MXN))?(?:\s+total)?", value, re.IGNORECASE,
    )
    if not match:
        return None
    prefix, number, suffix = match.groups()
    if currency and not re.fullmatch(r"[A-Z]{3}", currency):
        return None
    units = {"US$": "USD", "CA$": "CAD", "MX$": "MXN", "€": "EUR", "£": "GBP"}
    prefix = units.get((prefix or "").upper(), (prefix or "").upper())
    codes = {code for code in (prefix, currency, suffix and suffix.upper()) if code and code != "$"}
    if len(codes) > 1 or not (codes or prefix):
        return None
    if re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d{1,2})?", number):
        number = number.replace(",", "")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d{1,2})?", number):
        number = number.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d+([,.]\d{1,2})?", number):
        number = number.replace(",", ".")
    else:
        return None
    if len(number.split(".", 1)[0]) > 12:
        return None
    return amount(number), next(iter(codes), prefix)


def _observed_price(row):
    currency = (row.get("moneda") or row.get("Moneda") or "").strip().upper()
    if currency == "$":
        currency = ""
    explicit = row.get("precio_total_mostrado", "").strip()
    evidence = [("precio_total_mostrado", explicit)] if explicit else []
    evidence.extend(("tarjeta_texto_original", m.group())
                    for m in _TOTAL_TEXT.finditer(row.get("tarjeta_texto_original", "")))
    stated_units = {parsed[1] for _, value in evidence if (parsed := _total(value.strip(), "")) and parsed[1] != "$"}
    if currency and stated_units - {currency}:
        return None, "contradictorio", evidence
    candidates = [(_total(value.strip(), currency), source, value) for source, value in evidence]
    parsed = {result for result, _, _ in candidates if result is not None}
    if len({value for value, _ in parsed}) > 1 or len({unit for _, unit in parsed if unit != "$"}) > 1:
        return None, "contradictorio", evidence
    if any(result is None for result, _, _ in candidates):
        return None, "ambiguo", evidence
    if not parsed:
        return None, "no_encontrado", evidence
    return min(parsed, key=lambda item: item[1] == "$"), "observado", list(dict.fromkeys(evidence))


def _capacity(value, accessible_label=""):
    value, accessible_label = value.strip(), accessible_label.strip()
    if not value and not accessible_label:
        return "", "no_encontrado"
    direct = re.fullmatch(r"[1-9]\d?", value)
    label = re.fullmatch(r"([1-9]\d?)\s+(?:pasajeros?|passengers?)", accessible_label, re.IGNORECASE)
    if (value and not direct) or (accessible_label and not label):
        return "", "ambiguo"
    if direct and label and value != label[1]:
        return "", "ambiguo"
    return (value or label[1]), "observado"


def _model(value):
    return "" if value.casefold().startswith((
        "selecciona una opción", "select a rental option", "choose a rental option",
    )) else value


def clean_export(source, target, zone=None):
    """Write a separate, traceable CSV with unambiguous values and the visible card text."""
    with source.open("rb") as stream:
        columns, rows = _export_rows(stream.read(MAX_BYTES + 1))
    required = {"precio_total_mostrado", "plazas", "modelo_anunciado", "arrendadora"}
    if not required.issubset(columns):
        raise ValueError("Se requiere un CSV reciente de Web Scraper con los selectores nombrados de Radar.")
    output_fields = (
        "web_scraper_order", SOURCE, "recogida", "devolucion", "zona_horaria_alquiler", "dias_alquiler",
        "arrendadora", "categoria", "modelo_anunciado", "modelo_estado", "plazas", "plazas_estado",
        "transmision", "precio_total_mostrado", "precio_total_valor", "precio_estado", "moneda",
        "moneda_simbolo", "moneda_estado", "precio_diario_anunciado", "precio_texto_original",
        "cancelacion_texto", "pago_texto", "recogida_texto", "kilometraje_texto",
        "plazas_etiqueta", "puertas_etiqueta", "equipaje_etiqueta",
        "impuestos_texto", "referencia_oferta", "tarjeta_texto_original",
    )
    seen, periods = set(), {}
    if target.resolve() == source.resolve():
        raise ValueError("La copia limpia debe tener una ruta distinta del CSV original.")
    with TemporaryDirectory(dir=target.parent, prefix=".limpiar-csv-") as folder, (
            Path(folder) / "exportacion.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=output_fields, extrasaction="ignore")
        writer.writeheader()
        for values in rows:
            data = dict(zip(columns, values))
            identity = tuple(value for key, value in data.items() if key != "web_scraper_order")
            if identity in seen:
                continue
            seen.add(identity)
            url = data[SOURCE]
            if url not in periods:
                periods[url] = _period(url, zone)
            pickup, dropoff, timezone_name, days = periods[url]
            model = _model(data["modelo_anunciado"].strip())
            for name in ("plazas_etiqueta", "puertas_etiqueta", "equipaje_etiqueta"):
                data[name] = data.get(name) or data.get(f"{name}-aria-label", "")
            seats, seats_state = _capacity(data["plazas"], data["plazas_etiqueta"])
            price, price_state, _ = _observed_price(data)
            detail = data.get("url_oferta", "").strip()
            visible = data.get("tarjeta_texto_original", "")
            taxes = re.search(r"impuestos y cargos incluidos|taxes and fees included", visible, re.IGNORECASE)
            data.update(
                recogida=pickup.isoformat(), devolucion=dropoff.isoformat(), zona_horaria_alquiler=timezone_name,
                dias_alquiler=days, arrendadora=data["arrendadora"].strip().removeprefix("Arrendadora "), modelo_anunciado=model,
                modelo_estado="observado" if model else "no_encontrado", plazas=seats, plazas_estado=seats_state,
                precio_total_valor=str(price[0]) if price else "",
                moneda=price[1] if price and price[1] != "$" else "",
                moneda_simbolo="$" if price and price[1] == "$" else "",
                precio_estado=price_state,
                moneda_estado="no_verificado" if not price else "ambiguo" if price[1] == "$" else "observado",
                impuestos_texto=taxes.group() if taxes else "",
                referencia_oferta=hashlib.sha256(detail.encode()).hexdigest()[:20] if detail else "",
            )
            writer.writerow(data)
        stream.close()
        target.hardlink_to(Path(stream.name))
    return len(seen), len(rows) - len(seen), len(periods)


def _priced_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.DictReader(stream)
        columns = rows.fieldnames or []
        # The filtered export puts the model after the daily price and the category in data6.
        filtered_layout = "price" in columns and columns[columns.index("price"):][:4] == ["price", "data", "price2", "data2"]
        seen = set()
        offers = []
        for row in rows:
            def field(*columns):
                return next((clean_text(row[name].strip())[:320] for name in columns if row.get(name, "").strip()), "")

            price_row = {**row, "precio_total_mostrado": field("precio_total_mostrado", "Precio total", "price2")}
            parsed, _, _ = _observed_price(price_row)
            if parsed is None:
                continue
            identity = tuple(value for key, value in row.items() if key != "web_scraper_order")
            if identity in seen:
                continue
            seen.add(identity)
            total, unit = parsed
            provider = field("arrendadora", "arrendadora-alt", "Arrendadora")
            reservation = field("resumen_reserva", "resumen_reserva_secundario", "Resumen de la oferta")
            summary = re.fullmatch(r"Reservar vehículo .+ con (.+) por un total de .+", reservation) or re.fullmatch(
                r"Reserve Item, .+ from (.+) at .+ total", reservation, re.IGNORECASE,
            )
            transmission = field("transmision", "Transmisión", "data9" if filtered_layout else "data11")
            if not transmission and not filtered_layout and field("data10") in {"Automático", "Estándar", "Manual"}:
                transmission = field("data10")
            payment = field("pago_texto", "Pago", "Pago adicional")
            if not payment:
                payment_fields = ("data3", "data11", "data16") if filtered_layout else ("data13", "data14", "data19")
                payment = next((value for key in ("Pago o check-in", *payment_fields)
                                if (value := field(key)).startswith(("Paga ", "Pagar "))), "")
            model = field("modelo_anunciado", "Modelo anunciado", "data" if filtered_layout else "data2")
            cancellation_fields = ("data12", "data15") if filtered_layout else ("data16", "data18")
            offers.append({
                "total": total, "moneda": unit,
                "categoria": field("categoria", "Categoría", "Categoria", "data6" if filtered_layout else "data"),
                "modelo": _model(model),
                "arrendadora": provider or (summary[1] if summary else ""),
                "transmision": transmission,
                "plazas": _capacity(field("plazas", "Plazas"), field("plazas_etiqueta", "plazas_etiqueta-aria-label"))[0],
                "pago": payment,
                "cancelacion": field("cancelacion_texto", "Cancelación gratuita", *cancellation_fields),
                "fila": field("web_scraper_order"),
            })
    return offers


def top_offers(folder, pickup: date, dropoff: date, filename: str | None = None):
    if dropoff < pickup:
        raise ValueError("La fecha de devolución debe ser igual o posterior a la de recogida.")
    candidates = []
    for path in folder.glob(f"alquiler-{pickup}-a-{dropoff}-*.csv"):
        receipt = read_receipt(path)
        if receipt["recogida"][:10] != str(pickup) or receipt["devolucion"][:10] != str(dropoff):
            continue
        offers = _priced_rows(path)
        comparable = len({offer["moneda"] for offer in offers}) == 1
        candidates.append(({**receipt, "ofertas_visibles": len(offers), "comparable": comparable}, offers))
    candidates.sort(key=lambda item: (item[0]["comparable"], item[0]["ofertas_visibles"], item[0]["recibido_en"]), reverse=True)
    if filename and not any(record["archivo"] == filename for record, _ in candidates):
        raise ValueError("El archivo seleccionado no corresponde a las fechas indicadas.")
    selected = next(((record, offers) for record, offers in candidates if not filename or record["archivo"] == filename), None)
    if selected is None:
        return {"archivos": [], "seleccion": None, "ofertas": []}
    record, offers = selected
    ranked = sorted(offers, key=lambda offer: offer["total"])[:10] if record["comparable"] else []
    return {"archivos": [item[0] for item in candidates], "seleccion": record,
            "ofertas": [{**offer, "total": str(offer["total"])} for offer in ranked]}


def watch_csvs(folder: Path, destination: Path, zone: ZoneInfo | None = None):
    if not folder.is_dir():
        raise ValueError("La carpeta de descargas no existe.")
    def snapshot():
        files = {}
        for path in folder.glob("expedia-com*.csv"):
            if not path.is_file() or path.is_symlink():
                continue
            try:
                state = path.stat()
            except FileNotFoundError:
                continue
            files[path] = (state.st_ino, state.st_size, state.st_mtime_ns)
        return files

    handled = previous = snapshot()
    print(f"Esperando nuevos CSV de Expedia en {folder}", flush=True)
    while True:
        sleep(2)
        current = snapshot()
        for path, stamp in current.items():
            if stamp != previous.get(path) or stamp == handled.get(path):
                continue
            try:
                target, created = register_csv(path, destination, zone)
            except FileNotFoundError:
                continue
            except (OSError, ValueError, csv.Error) as exc:
                print(f"{path.name} · {exc}", flush=True)
            else:
                if created:
                    print(target, flush=True)
            handled[path] = stamp
        previous = current
