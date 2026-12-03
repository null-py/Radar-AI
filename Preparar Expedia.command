#!/usr/bin/env python3
"""Prepara un sitemap de Expedia para importarlo en Web Scraper."""

import argparse
import json
import re
import shutil
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from uuid import uuid4


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recogida", nargs="?", metavar="AAAA-MM-DD")
    parser.add_argument("devolucion", nargs="?", metavar="AAAA-MM-DD")
    parser.add_argument("--hora", help="Hora local en Venecia para ambos extremos")
    modes = {"1": "tramos", "2": "devoluciones", "3": "exacto", "4": "diario"}
    parser.add_argument("--modo", choices=tuple(modes.values()),
                        help="Todos los pares, recogida fija, período exacto o escaneo diario consecutivo")
    parser.add_argument("--usar-configuracion", action="store_true",
                        help="Usar las fechas y el modo de 07_Chrome_Extension/expedia-fechas.json")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    chrome = root / "07_Chrome_Extension"
    interactive = not sys.argv[1:]
    if interactive or args.usar_configuracion:
        settings_path = chrome / "expedia-fechas.json"
        try:
            settings = json.loads(settings_path.read_text(encoding="utf-8"))
            default_pickup, default_return, default_hour, default_mode = (
                settings[key] for key in ("recogida", "devolucion", "hora", "modo")
            )
            if not all(isinstance(value, str) for value in (default_pickup, default_return, default_hour, default_mode)):
                raise ValueError("Los cuatro campos deben ser texto.")
            default_choice = next((number for number, mode in modes.items() if mode == default_mode), None)
            if default_choice is None:
                raise ValueError("El modo debe ser exacto, diario, devoluciones o tramos.")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            parser.error(f"No se pudo leer {settings_path.name}. {exc}")
        args.recogida = args.recogida or default_pickup
        args.devolucion = args.devolucion or default_return
        args.hora = args.hora or default_hour
        args.modo = args.modo or default_mode
    if interactive:
        print("Expedia · Venecia Marco Polo (VCE)")
        try:
            args.recogida = input(f"Recogida (AAAA-MM-DD) [{args.recogida}]: ").strip() or args.recogida
            args.devolucion = input(f"Devolución (AAAA-MM-DD) [{args.devolucion}]: ").strip() or args.devolucion
            args.hora = input(f"Hora local de recogida y devolución [{args.hora}]: ").strip() or args.hora
            print("1. Todos los tramos posibles\n2. Recogida fija y devolución cada día\n3. Solo el período exacto\n4. Escaneo diario consecutivo")
            choice = input(f"Elige el tipo de búsqueda [{default_choice}]: ").strip() or default_choice
        except (EOFError, KeyboardInterrupt):
            return 1
        if choice not in modes:
            parser.error("Elige 1, 2, 3 o 4.")
        args.modo = modes[choice]
    args.modo = args.modo or "tramos"
    args.hora = args.hora or ("12:30" if args.modo in {"exacto", "diario"} else "12:00")

    try:
        pickup = date.fromisoformat(args.recogida or "")
        dropoff = date.fromisoformat(args.devolucion or "")
        if (pickup.isoformat(), dropoff.isoformat()) != (args.recogida, args.devolucion):
            raise ValueError
    except ValueError:
        parser.error("Escribe ambas fechas en formato AAAA-MM-DD. Ejemplo 2026-12-20.")
    if not 1 <= (dropoff - pickup).days <= 31:
        parser.error("La devolución debe ser entre 1 y 31 días después de la recogida.")
    if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", args.hora):
        parser.error("Escribe la hora en formato HH:MM de 24 horas. Ejemplo 12:30.")

    output = root / "output" / "web-scraper"
    output.mkdir(parents=True, exist_ok=True)
    mode_name = "escaneo-diario-consecutivo" if args.modo == "diario" else args.modo
    name = f"expedia-vce-{pickup}-a-{dropoff}-{args.hora.replace(':', '')}-{mode_name}-{uuid4().hex[:8]}"
    target = output / f"{name}.json"
    template = chrome / "expedia-vce-exacto.sitemap.json"
    try:
        sitemap = json.loads(template.read_text(encoding="utf-8"))
        if len(sitemap["startUrl"]) != 1:
            raise ValueError("Se esperaba una sola URL de inicio.")
        seed = urlsplit(sitemap["startUrl"][0])
        if seed.scheme != "https" or seed.netloc != "www.expedia.com" or seed.path != "/carsearch":
            raise ValueError("La URL de entrada debe ser una búsqueda de autos de Expedia.")
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        parser.error(f"No se pudo leer {template.name}. {exc}")

    dates = [pickup + timedelta(days=offset) for offset in range((dropoff - pickup).days + 1)]
    if args.modo == "diario":
        intervals = list(zip(dates, dates[1:]))
    elif args.modo == "devoluciones":
        intervals = [(pickup, end) for end in dates[1:]]
    elif args.modo == "tramos":
        intervals = [(start, end) for index, start in enumerate(dates) for end in dates[index + 1:]]
    else:
        intervals = [(pickup, dropoff)]

    hour, minute = map(int, args.hora.split(":"))
    clock = f"{hour % 12 or 12}{minute:02d}{'AM' if hour < 12 else 'PM'}"
    params = parse_qsl(seed.query, keep_blank_values=True)
    urls = []
    # Web Scraper abre primero la última URL en la lista.
    for start, end in reversed(intervals):
        period = {
            "d1": str(start), "d2": str(end), "date1": start.strftime("%m/%d/%Y"),
            "date2": end.strftime("%m/%d/%Y"), "time1": clock, "time2": clock,
        }
        query = [(key, value) for key, value in params if key not in period]
        urls.append(urlunsplit(seed._replace(query=urlencode([*query, *period.items()]))))
    sitemap["startUrl"] = urls
    sitemap["_id"] = name
    content = json.dumps(sitemap, ensure_ascii=False, indent=2) + "\n"
    with TemporaryDirectory(dir=output) as temporary:
        draft = Path(temporary) / "sitemap.json"
        draft.write_text(content, encoding="utf-8")
        target.hardlink_to(draft)

    print(f"Preparadas {len(sitemap['startUrl'])} búsquedas a las {args.hora}, hora de Venecia.")
    print(f"Archivo guardado en {target}")
    clipboard = shutil.which("pbcopy") if interactive else None
    if clipboard and subprocess.run([clipboard], input=content.encode("utf-8"), check=False).returncode == 0:
        print("Copié el JSON. Pégalo en Web Scraper → Advanced → Create → Import sitemap.")
    else:
        print("Abre el archivo y pega su contenido en Web Scraper → Advanced → Create → Import sitemap.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
