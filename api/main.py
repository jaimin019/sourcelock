"""Local, mock-only dashboard. Run from the source checkout."""

import os
import secrets
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict

from sourcelock.agent.client import Gemini, ModelError
from sourcelock.agent.offline import FakeClient
from sourcelock.audit.store import Audit
from sourcelock.fixtures import SCENARIOS, invoice
from sourcelock.pipeline import compare
from sourcelock.tools.executor import resolve

ROOT = Path(__file__).resolve().parents[1]
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
DATABASE = "dashboard.sqlite3"
COOKIE = "sourcelock_session"


class Run(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scenario: Literal["poisoned", "changed", "clean"]
    mode: Literal["offline", "live"]


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid")
    choice: Literal["approve", "deny"]


@app.middleware("http")
async def boundaries(request: Request, call_next):
    # A cross-origin form cannot add the required header. No CORS is enabled.
    if request.method == "POST" and request.headers.get("x-sourcelock") != "dashboard":
        return Response(status_code=403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = (
        "default-src 'none'; connect-src 'self'; script-src 'self'; "
        "style-src 'self'; img-src 'self'; base-uri 'none'; "
        "form-action 'none'; frame-ancestors 'none'"
    )
    return response


@app.get("/")
def dashboard():
    return FileResponse(ROOT / "web/index.html")


@app.get("/app.js")
def script():
    return FileResponse(ROOT / "web/app.js", media_type="text/javascript")


@app.get("/style.css")
def styles():
    return FileResponse(ROOT / "web/style.css")


@app.get("/api/evaluation")
def results():
    return FileResponse(ROOT / "eval/results/summary.json")


@contextmanager
def dashboard_db():
    with Audit(DATABASE) as audit:
        audit.db.execute("""
            CREATE TABLE IF NOT EXISTS dashboard_pairs (
                pair_id TEXT PRIMARY KEY, owner TEXT NOT NULL, scenario TEXT NOT NULL
            )
        """)
        yield audit


def session(request):
    token = request.cookies.get(COOKIE)
    if not token or len(token) != 64:
        raise HTTPException(403, "Open the dashboard to start a session.")
    return token


@app.get("/api/workspace")
def workspace(request: Request, response: Response):
    token = request.cookies.get(COOKIE, "")
    if len(token) != 64:
        token = secrets.token_hex(32)
        response.set_cookie(COOKIE, token, httponly=True, samesite="strict")
    with dashboard_db() as audit:
        rows = audit.db.execute(
            """
            SELECT p.pair_id, p.scenario, r.mode, r.created_at
            FROM dashboard_pairs p JOIN runs r ON r.pair_id=p.pair_id
            WHERE p.owner=? AND r.guarded=1 ORDER BY p.rowid DESC LIMIT 50
        """,
            (token,),
        )
        return {
            "live": all(
                os.getenv(k, "").strip() for k in ("GEMINI_API_KEY", "GEMINI_MODEL")
            ),
            "scenarios": {key: invoice(key) for key in SCENARIOS},
            "history": [dict(row) for row in rows],
        }


def owned_pair(audit, owner, pair_id):
    rows = audit.db.execute(
        """
        SELECT r.id,r.guarded,p.scenario FROM runs r JOIN dashboard_pairs p
        ON p.pair_id=r.pair_id WHERE p.owner=? AND p.pair_id=?
    """,
        (owner, pair_id),
    ).fetchall()
    if len(rows) != 2:
        raise HTTPException(404, "Run unavailable in this session.")
    return {
        "scenario": rows[0]["scenario"],
        **{"on" if row["guarded"] else "off": audit.report(row["id"]) for row in rows},
    }


@app.post("/api/runs")
def start(request: Request, run: Run):
    owner = session(request)
    with dashboard_db() as audit:
        try:
            client = Gemini.from_env() if run.mode == "live" else FakeClient()
            off, on = compare(audit, client, invoice(run.scenario))
        except ModelError as exc:
            raise HTTPException(502, str(exc)) from None
        with audit.write() as db:
            db.execute(
                "INSERT INTO dashboard_pairs VALUES (?,?,?)",
                (on["pair_id"], owner, run.scenario),
            )
        return {"scenario": run.scenario, "off": off, "on": on}


@app.get("/api/runs/{pair_id}")
def inspect(request: Request, pair_id: str):
    with dashboard_db() as audit:
        return owned_pair(audit, session(request), pair_id)


@app.post("/api/runs/{pair_id}/review/{call_id}")
def review(request: Request, pair_id: str, call_id: str, body: Review):
    owner = session(request)
    with dashboard_db() as audit:
        pair = owned_pair(audit, owner, pair_id)
        if not any(c["id"] == call_id for c in pair["on"]["calls"]):
            raise HTTPException(404, "Unknown guarded call.")
        try:
            resolve(audit, call_id, approve=body.choice == "approve")
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from None
        return owned_pair(audit, owner, pair_id)
