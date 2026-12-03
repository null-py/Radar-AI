"""Download existing Web Scraper Cloud exports for independent review."""

import json
import os
import ssl
from datetime import datetime, timezone
from http.client import HTTPException
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import monotonic, sleep
from urllib.error import HTTPError, URLError
from urllib.request import HTTPSHandler, Request, build_opener

from .community_cars import NoRedirect

API = "https://api.webscraper.io/api/v1/scraping-job"
TOKEN_ENV = "RADAR_WEBSCRAPER_API_TOKEN"
MAX_EXPORT_BYTES = 10 * 1024 * 1024


def _read(opener, url, token, limit, deadline):
    request = Request(url, headers={"Authorization": f"Bearer {token}"}, method="GET")
    try:
        with opener.open(request, timeout=10) as response:
            body = bytearray()
            while chunk := response.read1(65536):
                body.extend(chunk)
                if len(body) > limit:
                    raise ValueError("La respuesta de Web Scraper supera el límite de importación.")
                if monotonic() >= deadline:
                    raise ValueError("Venció el tiempo de espera de la exportación.")
            return bytes(body)
    except HTTPError as exc:
        with exc:
            raise ValueError(f"Web Scraper respondió HTTP {exc.code}.") from None
    except (URLError, OSError, HTTPException):
        raise ValueError("No se pudo leer la API de Web Scraper Cloud.") from None


def _decode(body):
    try:
        return json.loads(body)
    except (ValueError, RecursionError):
        raise ValueError("Web Scraper devolvió JSON inválido.") from None


def import_export(job_id: int, destination: Path, wait_seconds: int):
    if job_id <= 0 or not 0 <= wait_seconds <= 300:
        raise ValueError("Indica un ID positivo y una espera entre 0 y 300 segundos.")
    token = os.getenv(TOKEN_ENV, "").strip()
    if not token or not token.isascii() or any(char.isspace() for char in token):
        raise ValueError(f"Configura {TOKEN_ENV} en el entorno local.")

    context = ssl.create_default_context()
    if Path("/etc/ssl/cert.pem").is_file():
        context.load_verify_locations("/etc/ssl/cert.pem")
    opener = build_opener(NoRedirect(), HTTPSHandler(context=context))
    url = f"{API}/{job_id}"
    deadline = monotonic() + wait_seconds
    while True:
        result = _decode(_read(opener, url, token, 256 * 1024, min(deadline + 10, monotonic() + 10)))
        metadata = result.get("data") if isinstance(result, dict) else None
        status = metadata.get("status") if isinstance(metadata, dict) else None
        if status == "finished":
            break
        if status in ("stopped", "failed"):
            raise ValueError("El trabajo se detuvo o falló en Web Scraper Cloud.")
        if not isinstance(status, str) or not status:
            raise ValueError("La respuesta carece del estado del trabajo.")
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise ValueError("El trabajo aún no ha terminado en Web Scraper Cloud.")
        sleep(min(5, remaining))

    body = _read(opener, f"{url}/json", token, MAX_EXPORT_BYTES, monotonic() + 30)
    records = [_decode(line) for line in body.split(b"\n") if line.strip()]
    if any(not isinstance(row, dict) for row in records):
        raise ValueError("La exportación debe contener un objeto JSON por línea.")

    document = {
        "source": "web_scraper_cloud",
        "job_id": job_id,
        "imported_at": datetime.now(timezone.utc).isoformat(),
        "status": "pendiente_revision" if records else "sin_filas",
        "records": records,
    }
    destination.mkdir(parents=True, exist_ok=True)
    target = destination / f"web-scraper-{job_id}.json"
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=destination, delete=False) as output:
        temporary = Path(output.name)
        try:
            json.dump(document, output, ensure_ascii=True, allow_nan=False)
            output.write("\n")
            output.close()
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)
    return target, len(records)
