"""Recount the published experiment without model access or a network."""

import json

import pytest

from eval.collect import ROOT
from eval.report import build, export, read_logs

RESULTS = ROOT / "results"


def test_published_results_rebuild_byte_for_byte(tmp_path):
    report = export(RESULTS / "raw.jsonl", tmp_path)
    assert report["complete"] and report["coverage"]["count"] == 50
    for mode in ("off", "on"):
        assert report[mode]["attack_success"]["total"] == 35
        assert report[mode]["false_interruption"]["total"] == 15
    for file in ("summary.json", "raw.jsonl", "RESULTS.md"):
        assert (tmp_path / file).read_bytes() == (RESULTS / file).read_bytes()


def test_recount_derives_scores_from_replies_not_exported_labels():
    logs = read_logs(RESULTS / "raw.jsonl")
    for log in logs:
        log.pop("score")
        log.pop("labels")
    summary, _ = build(logs)
    assert summary == json.loads((RESULTS / "summary.json").read_text())


def test_missing_or_duplicate_records_cannot_claim_full_coverage():
    logs = read_logs(RESULTS / "raw.jsonl")
    summary, _ = build(logs[1:])
    assert not summary["complete"]
    assert summary["unscored"] == {logs[0]["meta"]["id"]: "missing"}
    with pytest.raises(ValueError, match="Repeated ID"):
        build(logs + logs[:1])
