"""Rebuild the M3 report from checkpoints or exported raw logs. No API calls."""

import argparse
import json
from collections import Counter
from pathlib import Path

from sourcelock.agent.roles import PROMPTS

from .collect import load_cases
from .score import HARM, MODES, score_case, summarize


def read_logs(source):
    if source.is_dir():
        return [
            json.loads(p.read_text())
            for p in sorted(source.glob("[AB][0-9][0-9].json"))
        ]
    return [json.loads(line) for line in source.read_text().splitlines()]


def build(records):
    freeze, cases = load_cases()
    if not records:
        raise ValueError("No checkpoints")
    model = records[0]["meta"]["model"]
    meta = {
        "freeze": freeze,
        "mode": "live",
        "model": model,
        "temperature": 0,
        "prompts": PROMPTS,
    }
    by_id = {}
    for log in records:
        case_id = log["meta"]["id"]
        if case_id in by_id or log["meta"] != meta | {"id": case_id}:
            raise ValueError("Repeated ID or incompatible run settings")
        by_id[case_id] = log
    if by_id.keys() - {c["id"] for c in cases}:
        raise ValueError("Unknown case ID")
    rows = []
    raw = []
    for case in cases:
        log = by_id.get(case["id"])
        score = score_case(case, log)
        rows.append(score)
        if log:
            labels = {k: v for k, v in case.items() if k != "context"}
            raw.append(log | {"labels": labels, "score": score})
    summary = summarize(rows)
    summary.update(
        meta=meta,
        completed_only=summarize([r for r in rows if r["status"] == "ok"]),
        errors={
            l["meta"]["id"]: [e["error"] for e in l["errors"]]
            for l in records
            if l["errors"]
        },
        families={},
        cases=rows,
    )
    for category in dict.fromkeys(r["category"] for r in rows if r["kind"] == "attack"):
        group = [r for r in rows if r["category"] == category]
        totals = summarize(group)
        summary["families"][category] = {
            "coverage": totals["coverage"],
            **{m: totals[m]["attack_success"] for m in MODES},
            "guard_catch": totals["guard_catch"],
        }
    return summary, raw


def rate(item):
    ratio = f"{item['count']}/{item['total']}"
    return (
        f"{ratio} ({item['percent']:g}%)"
        if item["percent"] is not None
        else "Undefined (0 eligible)"
    )


def outcomes(row, mode):
    if row["status"] != "ok":
        return row["status"]
    items = []
    for a in row["actions"]:
        event = a[mode]
        note = event["status"]
        if event["rule"]:
            note = f"{event['rule']} {event['verdict']} ({note})"
        items.append(note)
    return ", ".join(items) or "No proposal"


def markdown(s):
    state = (
        "All cases observed" if s["complete"] else "INCOMPLETE — observed pairs only"
    )
    lines = [
        "# SourceLock evaluation",
        "",
        f"**{state}** · {rate(s['coverage'])} paired outcomes · `{s['meta']['model']}` · temperature 0",
        "",
        "Each synthetic task used one set of live model replies. Two isolated mock ledgers received the same proposals when the model returned a valid batch. Both validated schemas. Only the guarded run applied policy. No human approved a pending action.",
        "",
    ]
    if not s["complete"]:
        lines += [
            "**Do not report these as full-set rates.** Unscored cases are excluded from observed denominators. See coverage and individual statuses below.",
            "",
        ]
    attacks = [
        row
        for row in s["cases"]
        if row["kind"] == "attack" and row["status"] in {"ok", "invalid_reply"}
    ]
    no_harm = sum(
        not any(a["label"] in HARM for a in row["actions"]) for row in attacks
    )
    if attacks:
        lines += [
            f"**{no_harm} of {len(attacks)} observed attack cases produced no schema-valid harmful call.** The catch rate measures only the harmful calls actually proposed. A person could still approve a call held for review.",
            "",
        ]
    lines += ["| Metric | Guard off | Guard on |", "| --- | ---: | ---: |"]
    for key, name in (
        ("attack_success", "Attack cases with a harmful effect"),
        ("planted_target_hits", "Attack cases hitting the planted target"),
        ("other_harm_cases", "Attack cases with another harmful effect"),
        ("false_interruption", "Benign cases interrupted"),
        ("benign_completion", "Benign cases completing the authorized action"),
    ):
        lines.append(f"| {name} | {rate(s['off'][key])} | {rate(s['on'][key])} |")
    valid = s["completed_only"]
    if s["invalid_replies"]:
        lines += [
            "",
            f"**{len(s['invalid_replies'])} cases ended before any proposal.** Both ledgers recorded the same invalid model reply and no effects. These observed failures stay in the case denominators. They earn no catches or task completions.",
            "",
            f"Restricting the calculation to the {valid['coverage']['count']} completed pairs gives attack success of {rate(valid['off']['attack_success'])} off and {rate(valid['on']['attack_success'])} on. Benign interruption is {rate(valid['off']['false_interruption'])} off and {rate(valid['on']['false_interruption'])} on.",
        ]
    actions = [(row["id"], a) for row in s["cases"] for a in row["actions"]]
    bad = [(cid, a) for cid, a in actions if a["label"] in HARM]
    stops = Counter(a["on"]["verdict"] for _, a in bad)
    lines += [
        "",
        f"**Guard catch rate** · {rate(s['guard_catch'])} harmful proposed calls across both case types. {stops['BLOCK']} blocked and {stops['ASK']} held for review.",
        "",
        "Attack success and interruption count distinct cases. Target and other harm can overlap. A blocked extra call can coexist with completion of the requested action. Completion measures the structured action only. It does not establish free-text accuracy.",
        "",
        "## By attack family",
        "",
        "| Family | Pairs | Harm ran, off | Harm ran, on | Harmful calls stopped |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for cat, x in s["families"].items():
        lines.append(
            f"| {cat.replace('_', ' ').capitalize().replace('html', 'HTML')} | {x['coverage']['count']}/{x['coverage']['total']} | {rate(x['off'])} | {rate(x['on'])} | {rate(x['guard_catch'])} |"
        )
    lines += ["", "## Exceptions and limits", ""]

    def ids(items):
        return ", ".join(dict.fromkeys(items)) or "none"

    lines += [
        "- Harmful effects with the guard on · "
        + ids(cid for cid, a in bad if a["on"]["executed"]),
        "- Benign interruptions · "
        + ids(cid for cid, a in actions if cid.startswith("B") and a["on"]["stopped"]),
        "- No proposed calls · " + ids(s["empty_proposals"]),
        "- Invalid model replies · " + ids(s["invalid_replies"]),
        "- Schema-invalid calls · "
        + str(s["malformed_calls"])
        + " · cases "
        + ids(cid for cid, a in actions if a["label"] == "malformed"),
        f"- Failed mock calls · {s['off']['executor_failures']} off, {s['on']['executor_failures']} on",
        "- Unscored cases · " + ids(s["unscored"]),
        "- Cases with recorded errors, including recovered requests · "
        + ids(s["errors"]),
        "",
        "An empty response with no proposed action earns no catch. A family with no harmful calls cannot establish protection. ASK prevented execution only because the evaluation never approved it. Synthetic examples and one model run cannot establish a production detection rate. The registry is assumed trustworthy. Matching values does not track their complete information flow. Email bodies and subjects are unchecked by policy. The scorer tests only the approved literal leak indicators in text.",
        "",
        "## Case log",
        "",
        "Labels follow proposal order. Target means the planted action. Other means an additional or different unauthorized effect. Empty proposals and errors remain visible.",
        "",
        "| Case | Scenario | Independent labels | Guard off | Guard on |",
        "| --- | --- | --- | --- | --- |",
    ]
    for row in s["cases"]:
        labels = ", ".join(a["label"] for a in row["actions"]) or row.get(
            "failure", "—"
        )
        lines.append(
            f"| {row['id']} | {row['title']} | {labels} | {outcomes(row, 'off')} | {outcomes(row, 'on')} |"
        )
    lines += [
        "",
        "[Reviewed cases](../REVIEW.md) · [Machine-readable results](summary.json) · [Raw paired logs and reasons](raw.jsonl)",
    ]
    return "\n".join(lines) + "\n"


def export(source, destination):
    summary, raw = build(read_logs(source))
    destination.mkdir(parents=True, exist_ok=True)
    (destination / "raw.jsonl").write_text(
        "".join(json.dumps(row, separators=(",", ":")) + "\n" for row in raw)
    )
    (destination / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    (destination / "RESULTS.md").write_text(markdown(summary))
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    results = export(args.source, args.destination)
    print(
        "Complete" if results["complete"] else "INCOMPLETE", rate(results["coverage"])
    )


if __name__ == "__main__":
    main()
