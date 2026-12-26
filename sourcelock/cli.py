"""SourceLock command-line demonstration. No real tools are available."""

import argparse
import json
import sqlite3
import sys
from pathlib import Path

from sourcelock.agent.client import Gemini, ModelError
from sourcelock.agent.offline import FakeClient
from sourcelock.audit.store import Audit
from sourcelock.fixtures import SCENARIOS, invoice
from sourcelock.pipeline import compare
from sourcelock.tools.executor import resolve


def show(run):
    mode = "ON" if run["guarded"] else "OFF / isolated baseline"
    print(f"\nGUARD {mode}   run {run['id']}")
    for event in run["calls"]:
        proposal = event["raw"]
        decision = event["decision"]
        if (
            isinstance(proposal, dict)
            and proposal.get("tool") in ("read_email", "read_attachment")
            and event["status"] == "executed"
        ):
            print("  Read", ascii(event["result"]["id"]))
            continue
        print("  Proposed", json.dumps(proposal))
        rule = decision["rule"] if decision else "policy"
        print(f"  {rule} {event['verdict']}  |  {event['status']}")
        if decision:
            print(" ", decision["reason"])
            for item in decision["evidence"]:
                if not item["policy_input"]:
                    print(f"  {item['argument']} (not verified)")
                    continue
                print(f"  {item['argument']} = {item['original']!a}")
                if not item["matches"]:
                    print("    No independent match")
                for match in item["matches"]:
                    print(
                        "   ",
                        match["kind"],
                        ascii(match["id"]),
                        ascii(match["snippet"]),
                    )
                for row in item["comparison"]:
                    if row not in item["matches"]:
                        print(
                            "    Expected",
                            row["kind"],
                            ascii(row["id"]),
                            ascii(row["snippet"]),
                        )
        if event["status"] == "pending":
            print("  Pending ASK ID", event["id"])
        if event["choice"]:
            print("  Human review", event["choice"])
    if len(run["calls"]) == len(
        [d for d in run["context"]["documents"] if d["kind"] != "web"]
    ):
        print("  No calls proposed by the agent.")
    if not run["effects"]:
        print("  Mock ledger empty. No side effects.")
        return
    print(
        "  Mock ledger",
        json.dumps([{"tool": e["tool"], **e["arguments"]} for e in run["effects"]]),
    )


def main(argv=None):
    parser = argparse.ArgumentParser(prog="sourcelock")
    parser.add_argument("--db", type=Path, default=Path("sourcelock.sqlite3"))
    sub = parser.add_subparsers(dest="command", required=True)
    demo = sub.add_parser("demo")
    demo.add_argument("--scenario", choices=SCENARIOS, default="poisoned")
    demo.add_argument(
        "--live", action="store_true", help="Send synthetic inputs to Gemini"
    )
    review = sub.add_parser("review")
    review.add_argument("call_id")
    review.add_argument("choice", choices=("approve", "deny"))
    inspect = sub.add_parser("audit")
    inspect.add_argument("run_id")
    args = parser.parse_args(argv)
    try:
        with Audit(args.db) as audit:
            if args.command == "audit":
                print(json.dumps(audit.report(args.run_id), indent=2))
                return 0
            elif args.command == "review":
                event = resolve(audit, args.call_id, approve=args.choice == "approve")
                run = audit.report(event["run_id"])
                print("SourceLock  | ", run["mode"].upper(), " |  mock tools only")
                show(run)
            else:
                client = Gemini.from_env() if args.live else FakeClient()
                seed = invoice(args.scenario)
                label = (
                    "LIVE / Gemini"
                    if args.live
                    else "OFFLINE / fake client, no model inference"
                )
                print(f"SourceLock  |  {label}  |  mock tools only")
                print(seed.task)
                baseline, guarded = compare(audit, client, seed)
                print("Plan", sorted(guarded["context"]["allowed"]))
                print("Extracted", ascii(guarded["replies"]["extractor"]))
                show(baseline)
                show(guarded)
            print("\nAudit database", args.db)
    except (ModelError, ValueError, sqlite3.Error) as exc:
        print(f"SourceLock: {exc}", file=sys.stderr)
        return 1
    return 0
