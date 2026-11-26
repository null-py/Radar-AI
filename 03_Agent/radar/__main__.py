import argparse
import json
import os
import sqlite3
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID
from zoneinfo import ZoneInfo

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


def optimization_command(args, parser):
    demo = args.action == "demo-optimizacion"
    fixtures = ROOT / "03_Agent" / "fixtures"
    utc_now = (lambda: DEMO_NOW) if demo else (
        lambda: datetime.now(timezone.utc)
    )
    try:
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
    today = datetime.now(ZoneInfo("America/Santo_Domingo")).date()
    history.add_argument("--desde", type=date.fromisoformat)
    history.add_argument("--hasta", type=date.fromisoformat, default=today)
    history.add_argument("--registros", type=Path, default=ROOT / "04_Logs" / "AGENT_Radar")
    for action in (evidence, demo, demo_v2, live, optimizer, optimizer_demo):
        action.add_argument("--salida", type=Path)
    args = parser.parse_args()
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
    if args.action in {"planificar-optimizacion", "optimizar-expedia", "demo-optimizacion"}:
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
