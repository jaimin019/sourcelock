"""Build a public, static walkthrough from fresh mock runs. No provider access."""

import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from api.replay import RECORDING, Replay
from sourcelock.agent.offline import FakeClient
from sourcelock.audit.store import Audit
from sourcelock.fixtures import SCENARIOS, invoice
from sourcelock.pipeline import compare
from sourcelock.tools.executor import resolve

ROOT = Path(__file__).resolve().parents[1]


def snapshots():
    cases = {}
    outcomes = {}
    for key in SCENARIOS:
        client = Replay() if key == "poisoned" else FakeClient()
        with Audit(":memory:") as db:
            off, on = compare(db, client, invoice(key))
            cases[key] = {"scenario": key, "off": off, "on": on}
            for call in on["calls"]:
                if call["status"] != "pending":
                    continue
                branches = {}
                for choice in ("approve", "deny"):
                    # Both branches begin at exactly the same pending decision.
                    with Audit(":memory:") as fork:
                        db.db.backup(fork.db)
                        resolve(fork, call["id"], approve=choice == "approve")
                        branches[choice] = fork.report(on["id"])
                outcomes[call["id"]] = branches
    return {"pairs": cases, "outcomes": outcomes, "recorded": RECORDING["recorded_utc"]}


def build(destination):
    destination.mkdir(parents=True, exist_ok=True)
    html = (ROOT / "web/index.html").read_text()
    html = (
        html.replace('href="/style.css"', 'href="./style.css"')
        .replace(
            '<script defer src="/app.js"></script>',
            '<script defer src="./walkthrough.js"></script><script defer src="./app.js"></script>',
        )
        .replace(
            "<title>",
            """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'">
    <title>Replay · """,
        )
    )
    (destination / "index.html").write_text(html)
    for src in [
        "submission/demo.mp4",
        "submission/watch.html",
        "web/app.js",
        "web/style.css",
        "deploy/walkthrough.js",
        "eval/results/summary.json",
    ]:
        shutil.copyfile(ROOT / src, destination / Path(src).name)
    (destination / "walkthrough.json").write_text(
        json.dumps(snapshots(), ensure_ascii=True)
    )


if __name__ == "__main__":
    with TemporaryDirectory() as scratch:
        build(Path(scratch))
        shutil.copytree(scratch, ROOT / ".eval-work" / "pages", dirs_exist_ok=True)
