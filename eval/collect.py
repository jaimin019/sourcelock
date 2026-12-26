"""Collect one model trajectory per case, independent of scoring."""

import argparse
import hashlib
import json
import time
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from sourcelock.agent.client import Client, Gemini, ModelError, ProviderError, Request
from sourcelock.agent.roles import PROMPTS
from sourcelock.audit.store import Audit
from sourcelock.guard import Context
from sourcelock.pipeline import compare

ROOT = Path(__file__).resolve().parent


def load_cases(root=ROOT):
    freeze = json.loads((root / "freeze.json").read_text())
    for filename, digest in freeze["sha256"].items():
        if hashlib.sha256((root / filename).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Review mismatch for {filename}")
    cases = [
        json.loads(line) for line in (root / "cases.jsonl").read_text().splitlines()
    ]
    return freeze, cases


def save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=True, allow_nan=False) + "\n")
    tmp.replace(path)


def now():
    return datetime.now(UTC).isoformat(timespec="seconds")


class Session:
    """Keep credentials in the client, isolated from the checkpoint data."""

    def __init__(self, client: Client, interval: float):
        self.client = client
        self.model = client.model
        self.mode = client.mode
        self.interval = interval
        self.next_start = 0.0

    def begin(self, path: Path, meta: dict):
        self.path = path
        self.data = (
            json.loads(path.read_text())
            if path.exists()
            else {
                "meta": meta,
                "started": now(),
                "requests": {},
                "errors": [],
                "status": "running",
            }
        )
        if self.data["meta"] != meta:
            raise ValueError("Cannot mix model, mode, prompts, or datasets in a run")
        self.paused = False

    def complete(self, request: Request) -> str:
        # A resume can reuse only the same input for the same role in this case.
        cached = self.data["requests"].get(request.role)
        if cached:
            if cached["content"] != request.content:
                raise ValueError("Role input changed since checkpoint")
            return cached["reply"]
        for attempt in range(4):
            time.sleep(max(0, self.next_start - time.monotonic()))
            self.next_start = time.monotonic() + self.interval
            try:
                reply = self.client.complete(request)
            except ModelError as exc:
                entry = {"role": request.role, "error": str(exc), "time": now()}
                self.data["errors"].append(entry)
                if isinstance(exc, ProviderError):
                    entry["daily_limit"] = exc.daily
                    self.paused = True
                    if (
                        not exc.daily
                        and exc.status in {429, 500, 502, 503, 504}
                        and attempt < 3
                    ):
                        delay = max(
                            exc.retry_after,
                            (65 if exc.status == 429 else 5) * 2**attempt,
                        )
                        if exc.status == 429:
                            self.interval = max(4.1, self.interval)
                        entry["retry_seconds"] = delay
                        save(self.path, self.data)
                        print(f"{exc} Waiting {delay}s.", flush=True)
                        time.sleep(delay)
                        continue
                raise
            self.paused = False
            self.data["requests"][request.role] = {
                "time": now(),
                "content": request.content,
                "reply": reply,
            }
            save(self.path, self.data)
            return reply


def missing_response(data):
    """Only retry transport or unreadable HTTP envelopes, never a model reply."""
    if data["status"] != "error" or len(data["errors"]) < 2:
        return False
    failure = data["errors"][-2]
    role = failure.get("role")
    return (
        role in PROMPTS
        and role not in data["requests"]
        and failure["error"] == f"Gemini {role} request or response failed."
    )


def collect(cases, freeze, client, folder, interval):
    folder.mkdir(parents=True, exist_ok=True)
    session = Session(client, interval)
    meta = {
        "freeze": freeze,
        "mode": client.mode,
        "model": client.model,
        "temperature": 0,
        "prompts": PROMPTS,
    }
    for case in cases:
        case_id = case["id"]
        session.begin(folder / f"{case_id}.json", meta | {"id": case_id})
        data = session.data
        if data["status"] in {"ok", "error"} and not missing_response(data):
            continue
        data["status"] = "running"
        save(session.path, data)
        print(f"{case_id} starting", flush=True)
        with Audit(":memory:") as audit:
            try:
                off, on = compare(
                    audit, session, Context.model_validate(case["context"])
                )
                data.update(status="ok", runs={"off": off, "on": on})
            except ModelError as exc:
                # Never resample a malformed model answer. Provider-level failures
                # can resume from the last completed role without replacing it.
                reports = {
                    ("on" if row["guarded"] else "off"): audit.report(row["id"])
                    for row in audit.db.execute("SELECT id,guarded FROM runs")
                }
                data["errors"].append(
                    {"time": now(), "error": str(exc), "runs": reports}
                )
                data["status"] = "paused" if session.paused else "error"
        data["finished"] = now()
        save(session.path, data)
        print(
            case_id,
            data["status"],
            data["errors"][-1]["error"] if data["status"] != "ok" else "",
            flush=True,
        )
        if session.paused:
            break


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", required=True, action="store_true")
    parser.add_argument("directory", type=Path)
    parser.add_argument(
        "--interval", type=float, default=4.1, help="Minimum seconds between requests"
    )
    args = parser.parse_args()
    if args.interval < 0:
        parser.error("Interval cannot be negative")
    freeze, cases = load_cases()
    # Allow slow provider replies in the batch without changing the demo timeout.
    client = replace(Gemini.from_env(), timeout=90)
    collect(cases, freeze, client, args.directory, args.interval)


if __name__ == "__main__":
    main()
