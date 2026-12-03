import argparse
import csv
import json
import os
import sqlite3
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .agent import ROOT, run_search
from .dom_handoff import DEFAULT_DB, read_session
from .history import summarize
from .input import read_request
from .optimizer import build_plan, save_optimization
from .optimizer_demo import DEMO_NOW, demo_provider, demo_request
from .providers.expedia_rapid import ExpediaRapid, RapidClient
from .report import save
from .source import read_json


def live_provider():
    client = RapidClient(os.getenv("RADAR_RAPID_HOST", "test.ean.com"),
                         os.getenv("RADAR_RAPID_ACCESS_TOKEN"))
    return ExpediaRapid(client, os.getenv("RADAR_RAPID_TRAFFIC_PROFILE"),
                        os.getenv("RADAR_RAPID_SALES_CHANNEL", "agent_tool"))


def range_request(args):
    from .webapp import form_request

    request = form_request({
        "pickup_airport": "VCE", "dropoff_airport": "VCE",
        "pickup_date": args.recogida, "dropoff_date": args.devolucion_hasta,
        "pickup_time": args.hora, "dropoff_time": args.hora_devolucion or args.hora,
        "driver_age": args.edad, "country_code": args.pais,
    }, require_country=args.ejecutar)
    if args.primera_devolucion is not None:
        request["optimization"]["earliest_dropoff_date"] = args.primera_devolucion
    return request


def optimization_command(args, parser):
    demo = args.action == "demo-optimizacion"
    range_action = args.action == "rango-expedia"
    fixtures = ROOT / "03_Agent" / "fixtures"
    utc_now = (lambda: DEMO_NOW) if demo else (
        lambda: datetime.now(timezone.utc)
    )
    try:
        if range_action:
            if args.todos_los_tramos and (args.ejecutar or args.primera_devolucion):
                raise ValueError("Para todos los tramos, indica el inicio y fin del viaje y prepara el sitemap por separado.")
            if args.scroll_infinito and args.sitemap is None:
                raise ValueError("Usa --scroll-infinito junto con --sitemap.")
            if args.exigir_cobertura and args.carpeta_csv is None:
                raise ValueError("Usa --exigir-cobertura junto con --carpeta-csv.")
            if args.ejecutar and (args.carpeta_csv is not None or args.sitemap is not None):
                raise ValueError("Usa --ejecutar para Rapid o prepara el trabajo de Web Scraper por separado.")
            plan = build_plan(range_request(args), utc_now(), require_driver_age=args.ejecutar)
            if not args.ejecutar:
                if args.todos_los_tramos:
                    from .itinerary_optimizer import daily_intervals

                    pickup, dropoff = (plan["request"]["itinerary"][stop] for stop in ("pickup", "dropoff"))
                    trip = {"start": pickup["date_time"], "end": dropoff["date_time"]}
                    plan["combinations"] = [
                        {"request": {"itinerary": {"pickup": {**pickup, "date_time": start},
                                                  "dropoff": {**dropoff, "date_time": end}}}}
                        for start, end in daily_intervals(trip, ZoneInfo(dropoff["timezone"]))
                    ]
                if args.sitemap is not None:
                    from .expedia_sitemap import build_sitemap

                    sitemap = build_sitemap(plan, infinite_scroll=args.scroll_infinito)
                    if args.todos_los_tramos:
                        sitemap["_id"] += "-todos-los-tramos"
                    args.sitemap.write_text(json.dumps(sitemap, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                    print(f"Sitemap de Web Scraper · {len(sitemap['startUrl'])} búsquedas · {args.sitemap}")
                periods = None
                if args.carpeta_csv is not None:
                    from .web_scraper_csv import registered_periods

                    itinerary = plan["request"]["itinerary"]
                    pickup, dropoff = itinerary["pickup"], itinerary["dropoff"]
                    periods = registered_periods(args.carpeta_csv, pickup["airport_code"],
                                                 dropoff["airport_code"], dropoff["location_id"])
                received = 0
                for item in plan["combinations"]:
                    pickup, dropoff = (item["request"]["itinerary"][key] for key in ("pickup", "dropoff"))
                    line = f"{pickup['airport_code']} {pickup['date_time']} → {dropoff['airport_code']} {dropoff['date_time']}"
                    if periods is not None:
                        files = periods.get((pickup["date_time"], dropoff["date_time"], dropoff["timezone"]), [])
                        received += bool(files)
                        line += f" · {len(files)} CSV recibidos" if files else " · Sin CSV registrado"
                    print(line)
                label = "intervalos planificados" if args.todos_los_tramos else "devoluciones planificadas"
                print(f"{len(plan['combinations'])} {label}")
                if periods is not None:
                    print(f"Cobertura CSV · {received} de {len(plan['combinations'])} períodos · {len(plan['combinations']) - received} pendientes")
                    if args.exigir_cobertura and received != len(plan["combinations"]):
                        return 3
                return 0
            from .rapid_panel import configured

            if not configured():
                raise ValueError("Configura el host de producción, el token y el perfil autorizado de Expedia Rapid.")
        else:
            request = demo_request(fixtures) if demo else read_json(args.solicitud)
            plan = build_plan(request, utc_now())
        if args.action == "planificar-optimizacion":
            print(json.dumps(plan, ensure_ascii=False, indent=2))
            return 0
        destination = args.salida or ROOT / "04_Logs" / "AGENT_Radar" / "Optimizaciones"
        if demo and args.salida is None:
            destination /= "Simulaciones"

        provider = live_provider
        if demo:
            sample = read_json(fixtures / "expedia-detalle-sintetico.json")
            provider = lambda: demo_provider(sample, utc_now)
        environment = None if demo else os.getenv("RADAR_RAPID_HOST", "test.ean.com")
        run, target = save_optimization(plan, provider, destination, demo=demo,
                                        environment=environment, utc_now=utc_now)
    except (OSError, ValueError, RecursionError) as exc:
        parser.exit(1, f"No se pudo completar la optimización. {exc}\n")
    print(f"{run['status']} · {run['coverage']} · {target}")
    if demo and run["evaluation"] == "FAIL":
        return 1
    return {"failed": 1, "incident": 2, "partial": 3}.get(run["status"], 0)


def main():
    parser = argparse.ArgumentParser(description="Radar AI · Verificación de ofertas de alquiler")
    actions = parser.add_subparsers(dest="action", required=True)
    validation = actions.add_parser("validar", help="Validar los parámetros antes de buscar")
    validation.add_argument("solicitud", type=Path)
    evidence = actions.add_parser("verificar", help="Procesar una solicitud y evidencia web")
    evidence.add_argument("solicitud", type=Path)
    evidence.add_argument("captura", type=Path)
    demo = actions.add_parser("demo", help="Ejecutar la muestra sintética versionada")
    demo_v2 = actions.add_parser("demo-v2", help="Ejecutar la captura Expedia sintética")
    live = actions.add_parser("buscar-expedia", help="Consultar la API autorizada de Expedia")
    live.add_argument("solicitud", type=Path)
    plan = actions.add_parser("planificar-optimizacion", help="Generar períodos sin consultar la API")
    plan.add_argument("solicitud", type=Path)
    optimizer = actions.add_parser("optimizar-expedia", help="Comparar devoluciones con Rapid autorizado")
    optimizer.add_argument("solicitud", type=Path)
    itinerary = actions.add_parser("optimizar-itinerario", help="Comparar un alquiler continuo con rutas por tramos revisados")
    itinerary.add_argument("plan", type=Path, metavar="PLAN.json")
    itinerary.add_argument("--informe", type=Path, metavar="ARCHIVO.md", help="Guardar una comparación legible")
    itinerary.add_argument("--carpeta-csv", type=Path, help="Leer cotizaciones observadas y auditar la cobertura")
    itinerary.add_argument("--solicitud-rapid", type=Path, help="Consultar los tramos detectados con Rapid autorizado")
    itinerary.add_argument("--limite-tramos", type=int, default=10, help="Máximo de consultas nuevas por ejecución")
    itinerary.add_argument("--zona-horaria", default="Europe/Rome")
    itinerary.add_argument("--aeropuerto-csv", type=str.upper, default="VCE")
    itinerary.add_argument("--sucursal-csv", default="4539222")
    analysis = actions.add_parser("analizar-csv-alquiler", help="Validar, comparar y archivar cotizaciones e itinerarios")
    analysis.add_argument("archivos", type=Path, nargs="+", metavar="CSV")
    analysis.add_argument("--plan", type=Path, required=True, metavar="PLAN.json")
    analysis.add_argument("--zona-horaria", metavar="ZONA_IANA")
    analysis.add_argument("--salida", type=Path, default=ROOT / "RADAR-DATA" / "Analisis")
    rental_range = actions.add_parser("rango-expedia", help="Planificar o consultar un rango con recogida fija en VCE")
    rental_range.add_argument("--recogida", required=True, metavar="AAAA-MM-DD")
    rental_range.add_argument("--devolucion-hasta", required=True, metavar="AAAA-MM-DD")
    rental_range.add_argument("--primera-devolucion", metavar="AAAA-MM-DD")
    rental_range.add_argument("--hora", default="12:30", metavar="HH:MM", help="Hora local de recogida y devolución (12:30 por defecto)")
    rental_range.add_argument("--hora-devolucion", metavar="HH:MM", help="Hora local de devolución, si difiere de la recogida")
    rental_range.add_argument("--pais", type=str.upper, metavar="PAIS", help="Código del país del punto de venta")
    rental_range.add_argument("--edad", type=int, help="Edad real del conductor")
    rental_range.add_argument("--carpeta-csv", type=Path, help="Comprobar qué períodos tienen CSV registrados en Radar")
    rental_range.add_argument("--sitemap", type=Path, metavar="ARCHIVO.json", help="Generar el trabajo para Web Scraper")
    rental_range.add_argument("--todos-los-tramos", action="store_true", help="Incluir todas las recogidas y devoluciones intermedias")
    rental_range.add_argument("--scroll-infinito", action="store_true",
                              help="Combinar la paginación de Mostrar más con el desplazamiento de tarjetas")
    rental_range.add_argument("--exigir-cobertura", action="store_true", help="Indicar un resultado incompleto si faltan CSV")
    rental_range.add_argument("--ejecutar", action="store_true", help="Consultar Expedia Rapid con acceso autorizado")
    optimizer_demo = actions.add_parser("demo-optimizacion", help="Ejecutar TEST-OPT-001 con datos sintéticos")
    web = actions.add_parser("interfaz", help="Abrir la interfaz local de Radar")
    web.add_argument("--puerto", type=int, default=8765)
    brief = actions.add_parser("ficha-pdf", help="Generar la ficha rellenable y el estado previo a la prueba")
    brief.add_argument("solicitud", type=Path)
    brief.add_argument("archivo", type=Path)
    read_form = actions.add_parser("leer-ficha", help="Convertir los campos guardados de la ficha en una solicitud")
    read_form.add_argument("archivo", type=Path)
    read_form.add_argument("solicitud", type=Path)
    read_form.add_argument("destino", type=Path)
    pdf = actions.add_parser("resultado-pdf", help="Exportar una optimización registrada a PDF")
    pdf.add_argument("ejecucion", type=Path)
    pdf.add_argument("archivo", type=Path)
    history = actions.add_parser("historial", help="Consultar tendencias en ejecuciones guardadas")
    chrome = actions.add_parser("capturas-chrome", help="Leer capturas locales de la extensión")
    chrome.add_argument("--sesion", type=UUID)
    chrome.add_argument("--base", type=Path)
    export = actions.add_parser("importar-web-scraper", help="Descargar un trabajo existente de Web Scraper Cloud")
    export.add_argument("trabajo", type=int, metavar="ID_TRABAJO")
    export.add_argument("--espera", type=int, default=120, metavar="SEGUNDOS")
    export.add_argument("--salida", type=Path, default=ROOT / "04_Logs" / "AGENT_Radar" / "WebScraper")
    receipt = actions.add_parser("registrar-csv-expedia", help="Registrar el período y la recepción de un CSV local")
    source = receipt.add_mutually_exclusive_group(required=True)
    source.add_argument("archivo", nargs="?", type=Path)
    source.add_argument("--vigilar", type=Path, metavar="CARPETA")
    source.add_argument("--lote", type=Path, metavar="ARCHIVO.csv", help="Separar una exportación de varias devoluciones")
    receipt.add_argument("--zona-horaria", metavar="ZONA_IANA")
    receipt.add_argument("--sitemap", type=Path, help="Cotejar el lote con los períodos y filtros del sitemap")
    receipt.add_argument("--salida", type=Path, default=ROOT / "04_Logs" / "AGENT_Radar" / "WebScraper" / "CSV")
    audit_csv = actions.add_parser("auditar-csv-expedia", help="Cotejar una exportación con el sitemap")
    audit_csv.add_argument("archivo", type=Path)
    audit_csv.add_argument("sitemap", type=Path)
    audit_csv.add_argument("--pendientes", type=Path, metavar="ARCHIVO.json", help="Generar un sitemap con búsquedas pendientes")
    audit_csv.add_argument("--zona-horaria", metavar="ZONA_IANA")
    clean_csv = actions.add_parser("limpiar-csv-expedia", help="Preparar una copia limpia de la exportación de Web Scraper")
    clean_csv.add_argument("archivo", type=Path)
    clean_csv.add_argument("salida", type=Path)
    clean_csv.add_argument("--zona-horaria", metavar="ZONA_IANA")
    today = datetime.now(ZoneInfo("America/Santo_Domingo")).date()
    history.add_argument("--desde", type=date.fromisoformat)
    history.add_argument("--hasta", type=date.fromisoformat, default=today)
    history.add_argument("--registros", type=Path, default=ROOT / "04_Logs" / "AGENT_Radar")
    for action in (evidence, demo, demo_v2, live, optimizer, optimizer_demo, rental_range):
        action.add_argument("--salida", type=Path)
    args = parser.parse_args()
    if args.action == "limpiar-csv-expedia":
        from .web_scraper_csv import clean_export

        try:
            zone = ZoneInfo(args.zona_horaria) if args.zona_horaria else None
            rows, duplicates, periods = clean_export(args.archivo, args.salida, zone)
        except (OSError, ValueError, ZoneInfoNotFoundError, csv.Error) as exc:
            parser.exit(1, f"No se pudo limpiar el CSV. {exc}\n")
        print(f"{rows} filas · {duplicates} duplicados exactos omitidos · {periods} períodos · {args.salida}")
        return 0
    if args.action == "auditar-csv-expedia":
        from .web_scraper_csv import audit_export

        try:
            sitemap = read_json(args.sitemap)
            zone = ZoneInfo(args.zona_horaria) if args.zona_horaria else None
            audit = audit_export(args.archivo, sitemap, zone)
            if args.pendientes is not None and audit["pendientes"]:
                if args.pendientes.resolve() in (args.archivo.resolve(), args.sitemap.resolve()):
                    raise ValueError("El sitemap de pendientes debe guardarse en un archivo distinto.")
                retry = {**sitemap, "_id": f"{sitemap['_id']}-pendientes",
                         "startUrl": [item["url"] for item in audit["pendientes"]]}
                args.pendientes.write_text(json.dumps(retry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        except (OSError, ValueError, KeyError, ZoneInfoNotFoundError, csv.Error) as exc:
            parser.exit(1, f"No se pudo auditar el CSV. {exc}\n")
        print(json.dumps(audit, ensure_ascii=False, indent=2))
        return 0 if audit["completo"] else 3
    if args.action == "analizar-csv-alquiler":
        from .rental_analysis import run_csv_analysis

        try:
            zone = ZoneInfo(args.zona_horaria) if args.zona_horaria else None
            path, result = run_csv_analysis(args.archivos, read_json(args.plan), args.salida, zone=zone)
        except (OSError, csv.Error, ValueError, KeyError, TypeError) as exc:
            parser.exit(1, f"No se pudo analizar el lote. {exc}\n")
        print(json.dumps({"informe": str(path / "06_REPORTS" / "informe_final.json"),
                          "estado": result["optimizacion"]["decision"],
                          "ofertas": result["ofertas_normalizadas"],
                          "pendientes": result["pendientes"]}, ensure_ascii=False, indent=2))
        return 0
    if args.action == "optimizar-itinerario":
        from .itinerary_discovery import csv_observations
        from .itinerary_optimizer import csv_interval_coverage, optimize_itinerary

        try:
            raw = read_json(args.plan)
            result = optimize_itinerary(raw)
            observations, coverage = [], None
            if args.carpeta_csv is not None:
                csv_scope = (args.carpeta_csv, raw["trip"], ZoneInfo(args.zona_horaria),
                             args.aeropuerto_csv, args.sucursal_csv)
                coverage = csv_interval_coverage(*csv_scope)
                observations = list(csv_observations(*csv_scope))
                result = optimize_itinerary(raw, observations)
            if args.solicitud_rapid is not None:
                from .itinerary_rapid import fetch_intervals, interval_plan
                from .rapid_panel import configured

                if result["mode"] != "reviewed" or not configured():
                    raise ValueError("La búsqueda de tramos requiere un plan real y acceso Rapid de producción")
                plan = interval_plan(raw["trip"], result["discovery"], (coverage or {}).get("missing", []),
                                     read_json(args.solicitud_rapid), datetime.now(timezone.utc), args.limite_tramos)
                if plan["combinations"]:
                    run, found = fetch_intervals(plan, raw["trip"], live_provider,
                                                 ROOT / "04_Logs" / "AGENT_Radar" / "Optimizaciones")
                    result = optimize_itinerary(raw, [*observations, *found])
                    result["rapid_search"] = run
            if coverage is not None:
                result["csv_coverage"] = coverage
            if args.informe is not None:
                from .itinerary_report import render_itinerary

                if args.informe.resolve() == args.plan.resolve():
                    raise ValueError("El informe debe guardarse en un archivo distinto del plan")
                args.informe.write_text(render_itinerary(result), encoding="utf-8")
        except (OSError, ValueError, ZoneInfoNotFoundError, RecursionError) as exc:
            parser.exit(1, f"No se pudo optimizar el itinerario. {exc}\n")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return {"failed": 1, "incident": 2, "partial": 3}.get(result.get("rapid_search", {}).get("status"), 0)
    if args.action == "registrar-csv-expedia":
        from .web_scraper_csv import audit_export, register_csv, register_export, watch_csvs

        try:
            zone = ZoneInfo(args.zona_horaria) if args.zona_horaria else None
            if args.sitemap is not None and args.lote is None:
                raise ValueError("Usa --sitemap junto con --lote.")
            if args.vigilar:
                watch_csvs(args.vigilar, args.salida, zone)
            elif args.lote:
                sitemap = args.sitemap
                if sitemap is None:
                    candidates = (args.lote.with_suffix(".json"), ROOT / "04_Logs" / "AGENT_Radar" /
                                  "WebScraper" / "Sitemaps" / f"{args.lote.stem}.json")
                    sitemap = next((path for path in candidates if path.is_file()), None)
                audit = audit_export(args.lote, read_json(sitemap), zone) if sitemap else None
                if audit is None:
                    print("Registro sin cotejo de rango. Indica --sitemap para verificar la cobertura.")
                if audit is not None:
                    print(f"Cobertura del sitemap · {audit['con_precio']} de {audit['previstos']} con precio · "
                          f"{len(audit['pendientes'])} pendientes · {audit['urls_fuera_del_sitemap']} URLs ajenas")
                    for item in audit["pendientes"]:
                        print(f"{item['recogida']} → {item['devolucion']} · {item['estado']}")
                    if audit["filas_exportadas"] == 0:
                        return 3
                result = register_export(args.lote, args.salida, zone)
                archive = args.salida / "Carpetas" / result["carpeta"]
                print(f"{result['validos']} de {len(result['archivos'])} búsquedas registradas · {archive}")
                if audit is not None:
                    (archive / "cobertura-sitemap.json").write_text(
                        json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                if audit is not None and not audit["completo"]:
                    return 3
                return int(result["validos"] != len(result["archivos"]))
            else:
                target, created = register_csv(args.archivo, args.salida, zone)
                print(f"{'recibido' if created else 'ya registrado'} · {target}")
        except KeyboardInterrupt:
            return 0
        except ZoneInfoNotFoundError:
            parser.exit(1, "La zona horaria debe ser una zona IANA válida.\n")
        except (OSError, ValueError, csv.Error) as exc:
            parser.exit(1, f"No se pudo registrar el CSV. {exc}\n")
        return 0
    if args.action == "importar-web-scraper":
        from .providers.web_scraper import import_export

        try:
            target, count = import_export(args.trabajo, args.salida, args.espera)
        except (OSError, ValueError, RecursionError) as exc:
            parser.exit(1, f"No se pudo importar la exportación. {exc}\n")
        print(f"{'pendiente_revision' if count else 'sin_filas'} · {count} filas · {target}")
        return 0
    if args.action == "capturas-chrome":
        try:
            result = read_session(args.base or os.getenv("RADAR_DOM_DB") or DEFAULT_DB, args.sesion)
        except (OSError, sqlite3.Error, ValueError) as exc:
            parser.exit(1, f"No se pudo leer la sesión local. {exc}\n")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1 if result["status"] == "sesion_no_encontrada" else 0
    if args.action in {"ficha-pdf", "leer-ficha", "resultado-pdf"}:
        try:
            from .pdf_report import make_brief, make_result, read_brief

            now = datetime.now(timezone.utc)
            if args.action == "ficha-pdf":
                ready = all(os.getenv(key) for key in ("RADAR_RAPID_ACCESS_TOKEN", "RADAR_RAPID_TRAFFIC_PROFILE"))
                make_brief(read_json(args.solicitud), args.archivo, now, ready=ready)
            elif args.action == "leer-ficha":
                raw = read_brief(args.archivo, read_json(args.solicitud), now)
                args.destino.write_text(json.dumps(raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            else:
                make_result(read_json(args.ejecucion), args.ejecucion.parent, args.archivo)
        except ImportError:
            parser.exit(1, "Instala reportlab y pypdf en el entorno de Python para usar el flujo PDF.\n")
        except (OSError, ValueError, RecursionError) as exc:
            parser.exit(1, f"No se pudo completar el flujo PDF. {exc}\n")
        return 0
    if args.action == "interfaz":
        from .webapp import serve

        serve(args.puerto, live_provider)
        return 0
    if args.action in {"planificar-optimizacion", "optimizar-expedia", "demo-optimizacion", "rango-expedia"}:
        return optimization_command(args, parser)
    if args.action == "validar":
        try:
            request = read_request(read_json(args.solicitud), datetime.now(timezone.utc))
        except (OSError, ValueError, RecursionError) as exc:
            parser.exit(1, f"Solicitud inválida. {exc}\n")
        print(json.dumps(request, ensure_ascii=False, indent=2))
        return 0
    if args.action == "historial":
        first = args.desde or args.hasta - timedelta(days=6)
        if first > args.hasta:
            parser.error("--desde debe ser anterior o igual a --hasta")
        print(json.dumps(summarize(args.registros, first, args.hasta), ensure_ascii=False, indent=2))
        return 0
    is_demo = args.action in {"demo", "demo-v2"}
    if args.action == "demo":
        folder = ROOT / "03_Agent" / "examples"
        request, batch = folder / "solicitud.json", folder / "captura.json"
        now = datetime(2026, 11, 25, 16, tzinfo=timezone.utc)
    elif args.action == "demo-v2":
        folder = ROOT / "03_Agent" / "fixtures"
        request, batch = folder / "expedia-demo-solicitud.json", folder / "expedia-captura.json"
        now = datetime(2026, 11, 25, 21, tzinfo=timezone.utc)
    else:
        request, batch = args.solicitud, getattr(args, "captura", None)
        now = datetime.now(timezone.utc)
    run = run_search(request, batch, now, demo=is_demo,
                     provider_factory=live_provider if args.action == "buscar-expedia" else None)
    default = ROOT / "04_Logs" / "AGENT_Radar"
    try:
        target = save(run, args.salida or (default / "Simulaciones" if is_demo else default))
    except (OSError, ValueError) as exc:
        parser.exit(1, f"No se pudo guardar la ejecución. {exc}\n")
    print(f"{run['status']} · {run['counts']} · {target}")
    return {"failed": 1, "incident": 2, "partial": 3}.get(run["status"], 0)


if __name__ == "__main__":
    raise SystemExit(main())
