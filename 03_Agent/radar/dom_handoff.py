"""Read Chrome capture sessions from the local workspace with no FastAPI dependency."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path

from .dom_comparison import build_analysis

DEFAULT_DB = Path(__file__).resolve().parents[2] / "04_Logs/AGENT_Radar/extension-local.sqlite3"


def read_session(db_path, session_id=None):
    path = Path(db_path).resolve()
    if not path.is_file():
        return {"status": "sin_capturas", "sessions": []}

    with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)) as db:
        if session_id is None:
            rows = db.execute("""
                SELECT s.id, s.closed, COUNT(c.id)
                FROM sessions s JOIN captures c ON c.session_id = s.id
                GROUP BY s.id, s.closed
                ORDER BY MAX(c.rowid) DESC
            """)
            sessions = [{"session_id": row[0], "closed": bool(row[1]), "captures": row[2]} for row in rows]
            return {"status": "disponible" if sessions else "sin_capturas", "sessions": sessions}

        db.execute("BEGIN")
        state = db.execute("SELECT closed FROM sessions WHERE id = ?", (str(session_id),)).fetchone()
        if state is None:
            return {"status": "sesion_no_encontrada", "session_id": str(session_id)}
        captures = [json.loads(row[0]) for row in db.execute(
            "SELECT payload FROM captures WHERE session_id = ? ORDER BY rowid", (str(session_id),)
        )]
    closed = bool(state[0])
    return {"status": "finalizada" if closed else "abierta", "session_id": str(session_id),
            "captures": captures, "analysis": build_analysis(captures) if closed else None}
