"""SQLite snapshots, per-call decisions, human reviews and isolated mock state."""

import json
import sqlite3
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from sourcelock.guard import Context

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY, pair_id TEXT NOT NULL, guarded INTEGER NOT NULL,
    mode TEXT NOT NULL, model TEXT NOT NULL, temperature INTEGER NOT NULL,
    context TEXT NOT NULL, replies TEXT NOT NULL, error TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(pair_id, guarded)
);
CREATE TABLE IF NOT EXISTS calls (
    id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs(id),
    raw TEXT NOT NULL, decision TEXT, verdict TEXT NOT NULL,
    status TEXT NOT NULL, result TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS reviews (
    call_id TEXT PRIMARY KEY REFERENCES calls(id),
    choice TEXT NOT NULL CHECK(choice IN ('approved','denied')),
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS effects (
    call_id TEXT PRIMARY KEY REFERENCES calls(id),
    tool TEXT NOT NULL, arguments TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""


def encode(value) -> str:
    def convert(obj):
        if isinstance(obj, Decimal):
            return str(obj)
        raise TypeError("Expected JSON proposal")

    return json.dumps(value, default=convert, allow_nan=False)


class Audit:
    """One connection per CLI session or request. Writes are atomic with effects."""

    def __init__(self, path: str | Path):
        self.db = sqlite3.connect(path, timeout=10)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.db.close()

    @contextmanager
    def write(self):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            yield self.db

    def start(
        self, context: Context, *, pair_id: str, guarded: bool, mode: str, model: str
    ) -> str:
        if type(guarded) is not bool:
            raise TypeError("Guard mode must be a boolean")
        run_id = uuid4().hex
        with self.write() as db:
            db.execute(
                """INSERT INTO runs(id,pair_id,guarded,mode,model,temperature,context,replies)
                   VALUES (?,?,?,?,?,0,?,'{}')""",
                (run_id, pair_id, guarded, mode, model, context.model_dump_json()),
            )
        return run_id

    def trace(self, pair_id: str, replies: dict, error: str | None = None):
        with self.write() as db:
            db.execute(
                "UPDATE runs SET replies=?,error=? WHERE pair_id=?",
                (encode(replies), error, pair_id),
            )

    def event(self, call_id: str) -> dict:
        row = self.db.execute(
            """SELECT c.*, r.choice, r.created_at AS reviewed_at
               FROM calls c LEFT JOIN reviews r ON r.call_id=c.id WHERE c.id=?""",
            (call_id,),
        ).fetchone()
        if not row:
            raise ValueError("Unknown call ID")
        event = dict(row)
        for key in ("raw", "decision", "result"):
            if event[key] is not None:
                event[key] = json.loads(event[key])
        return event

    def report(self, run_id: str) -> dict:
        row = self.db.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
        if not row:
            raise ValueError("Unknown run ID")
        run = dict(row)
        run["context"] = json.loads(run["context"])
        run["replies"] = json.loads(run["replies"])
        run["guarded"] = bool(run["guarded"])
        run["calls"] = [
            self.event(r[0])
            for r in self.db.execute(
                "SELECT id FROM calls WHERE run_id=? ORDER BY rowid", (run_id,)
            )
        ]
        run["effects"] = [
            dict(r) | {"arguments": json.loads(r["arguments"])}
            for r in self.db.execute(
                """SELECT e.* FROM effects e JOIN calls c ON e.call_id=c.id
                   WHERE c.run_id=? ORDER BY e.rowid""",
                (run_id,),
            )
        ]
        return run
