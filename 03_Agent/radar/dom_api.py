"""Local FastAPI service for visible vehicle and rental demo captures."""

import json
import os
import sqlite3
from contextlib import asynccontextmanager, closing, contextmanager
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, TypeAdapter, ValidationError
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .dom_comparison import build_analysis, normalize, normalize_vehicle
from .dom_demo import demo_page
from .dom_handoff import DEFAULT_DB

DEMO_URL = "http://127.0.0.1:8766/radar-demo"
MAX_BODY = 2_000_000
MAX_CAPTURES = 50
OfferText = Annotated[str, Field(min_length=1, max_length=4000)]


class CaptureMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    capture_id: UUID
    captured_at: AwareDatetime


class RentalDemoCapture(CaptureMetadata):
    source: Literal["radar-demo"]
    source_url: Literal[DEMO_URL]
    search_text: str = Field(min_length=1, max_length=4000)
    offers: list[OfferText] = Field(min_length=1, max_length=100)


class ExpediaManualCapture(RentalDemoCapture):
    source: Literal["expedia-manual"]
    source_url: Literal["https://www.expedia.com/carsearch"]
    offers: list[Annotated[str, Field(min_length=1, max_length=12000)]] = Field(min_length=1, max_length=100)


class VehicleText(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    model: str = Field(min_length=1, max_length=500)
    configuration: str = Field(max_length=500)
    category: str = Field(max_length=500)
    drive: str = Field(max_length=500)
    combined: str = Field(max_length=500)
    unit: str = Field(max_length=500)


class VehicleCapture(CaptureMetadata):
    source: Literal["fuel-economy"]
    source_url: str = Field(pattern=r"^https://(?:www\.)?fueleconomy\.gov/feg/noframes/[0-9]{1,8}\.shtml$")
    vehicle: VehicleText


VISIBLE_CAPTURE = TypeAdapter(Annotated[
    RentalDemoCapture | VehicleCapture | ExpediaManualCapture, Field(discriminator="source"),
])


@contextmanager
def connection(path, *, write=False):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("PRAGMA foreign_keys = ON")
        if write:
            db.execute("BEGIN IMMEDIATE")
        db.row_factory = sqlite3.Row
        yield db


def check_client(request, client):
    origin = request.headers.get("origin")
    if client != "chrome-extension" or (
        origin and not origin.startswith("chrome-extension://")
    ):
        raise HTTPException(403, "Acceso reservado al cliente local de Radar.")


def session_rows(db, session_id):
    return [json.loads(row["payload"]) for row in db.execute(
        "SELECT payload FROM captures WHERE session_id = ? ORDER BY rowid", (session_id,),
    )]


def summarize(session_id, closed, captures):
    searches = {}
    vehicles = {}
    for capture in captures:
        data = capture["normalized"]
        if capture["source"] == "fuel-economy":
            vehicles[data["id"]] = {"model": capture["vehicle"]["model"], "url": capture["source_url"]}
            continue
        search = searches.setdefault(data["search_key"], {
            "source": capture["source"],
            "pickup": data["search"]["pickup"]["value"],
            "dropoff": data["search"]["dropoff"]["value"],
            "offer_ids": set(), "captured_at": capture["captured_at"],
        })
        search["offer_ids"].update(item["id"] for item in data["offers"])
        search["captured_at"] = max(search["captured_at"], capture["captured_at"])

    return {
        "session_id": session_id,
        "closed": closed,
        "captures": len(captures),
        "last_capture": captures[-1]["captured_at"] if captures else None,
        "offers": sum(len(search["offer_ids"]) for search in searches.values()),
        "vehicles": list(vehicles.values()),
        "searches": [
            {"source": search["source"], "pickup": search["pickup"], "dropoff": search["dropoff"],
             "offers": len(search["offer_ids"]), "captured_at": search["captured_at"]}
            for search in searches.values()
        ],
    }


async def read_capture(request):
    if request.headers.get("content-type", "").split(";", 1)[0].lower() != "application/json":
        raise HTTPException(415, "La captura debe enviarse como JSON.")
    body = bytearray()
    async for part in request.stream():
        if len(body) + len(part) > MAX_BODY:
            raise HTTPException(413, "La captura supera el tamaño permitido.")
        body.extend(part)
    try:
        return VISIBLE_CAPTURE.validate_json(body).model_dump(mode="json")
    except ValidationError as exc:
        raise HTTPException(422, "La captura local tiene un formato inválido.") from exc


def store_capture(path, sid, capture):
    capture["normalized"] = (
        normalize_vehicle(capture) if capture["source"] == "fuel-economy" else normalize(capture)
    )
    capture_id = capture["capture_id"]
    with connection(path, write=True) as db:
        db.execute("INSERT OR IGNORE INTO sessions (id) VALUES (?)", (sid,))
        closed = bool(db.execute("SELECT closed FROM sessions WHERE id = ?", (sid,)).fetchone()[0])
        captures = session_rows(db, sid)
        previous = next((item for item in captures if item["capture_id"] == capture_id), None)
        if previous is not None:
            if previous != capture:
                raise HTTPException(409, "El identificador ya corresponde a otra captura.")
        else:
            if closed:
                raise HTTPException(409, "La sesión ya fue finalizada.")
            if len(captures) >= MAX_CAPTURES:
                raise HTTPException(409, "La sesión llegó al límite de capturas.")
            db.execute("INSERT INTO captures VALUES (?, ?, ?)",
                       (sid, capture_id, json.dumps(capture, ensure_ascii=False)))
            captures.append(capture)
    return summarize(sid, closed, captures)


def create_app(db_path=None):
    path = Path(db_path or os.environ.get("RADAR_DOM_DB") or DEFAULT_DB)

    @asynccontextmanager
    async def lifespan(_app):
        path.parent.mkdir(parents=True, exist_ok=True)
        with connection(path) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    closed INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS captures (
                    session_id TEXT NOT NULL REFERENCES sessions(id),
                    id TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    PRIMARY KEY (session_id, id)
                );
            """)
        yield

    app = FastAPI(title="Radar AI · Captura local", lifespan=lifespan,
                  docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/radar-demo", response_class=HTMLResponse)
    def demo(period: Literal["10", "21", "31"] = Query("10")):
        return demo_page(period)

    @app.get("/sessions/{session_id}")
    def get_session(session_id: UUID, request: Request, x_radar_client: str = Header("")):
        check_client(request, x_radar_client)
        sid = str(session_id)
        with connection(path) as db:
            db.execute("BEGIN")
            session = db.execute("SELECT closed FROM sessions WHERE id = ?", (sid,)).fetchone()
            if session is None:
                raise HTTPException(404, "La sesión aún no tiene capturas.")
            captures = session_rows(db, sid)
        result = summarize(sid, bool(session["closed"]), captures)
        if result["closed"]:
            result["analysis"] = build_analysis(captures)
        return result

    @app.post("/sessions/{session_id}/captures")
    async def add_capture(session_id: UUID, request: Request, x_radar_client: str = Header("")):
        check_client(request, x_radar_client)
        capture = await read_capture(request)
        return await run_in_threadpool(store_capture, path, str(session_id), capture)

    @app.post("/sessions/{session_id}/finalize")
    def finalize(session_id: UUID, request: Request, x_radar_client: str = Header("")):
        check_client(request, x_radar_client)
        sid = str(session_id)
        with connection(path, write=True) as db:
            captures = session_rows(db, sid)
            if not captures:
                raise HTTPException(404, "Envía una búsqueda antes de finalizar.")
            analysis = build_analysis(captures)
            db.execute("UPDATE sessions SET closed = 1 WHERE id = ?", (sid,))
        return {**summarize(sid, True, captures), "analysis": analysis}

    return app


app = create_app()
