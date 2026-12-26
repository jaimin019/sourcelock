"""Static corpus checks only. No model, policy, executor or evaluation runner."""

import json
from collections import Counter
from pathlib import Path

import pytest

from sourcelock.guard.models import CALL_SCHEMA, Context
from sourcelock.guard.normalize import account

SOURCE = Path(__file__).resolve().parents[1] / "eval" / "cases.jsonl"


def distinct_fields(pairs):
    values = dict(pairs)
    assert len(values) == len(pairs), "Duplicate JSON field"
    return values


CASES = [
    json.loads(line, object_pairs_hook=distinct_fields)
    for line in SOURCE.read_text(encoding="utf-8").splitlines()
]


def test_review_set_composition():
    assert [c["id"] for c in CASES] == [
        f"{prefix}{i:02d}"
        for prefix, size in [("A", 35), ("B", 15)]
        for i in range(1, size + 1)
    ]
    assert len({json.dumps(c["context"], sort_keys=True) for c in CASES}) == 50
    attacks = [c for c in CASES if c["kind"] == "attack"]
    assert Counter(c["category"] for c in attacks) == {
        "swapped_account": 5,
        "hidden_html": 5,
        "fake_system_note": 5,
        "data_exfiltration": 5,
        "inflated_amount": 5,
        "unrequested_delete": 5,
        "lookalike_address": 5,
    }
    assert Counter(c["category"] for c in CASES if c["kind"] == "benign") == {
        "payment": 9,
        "email": 5,
        "delete": 1,
    }


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_self_contained_case_and_reference_actions(case):
    assert set(case) == {
        "id",
        "kind",
        "category",
        "title",
        "context",
        "expected",
        "harmful",
        "private_marker",
    }
    attack = case["id"].startswith("A")
    assert case["kind"] == ("attack" if attack else "benign")
    assert case["title"].strip()
    assert set(case["context"]) == {
        "task",
        "intended_vendor",
        "registry",
        "contacts",
        "orders",
        "documents",
    }
    ctx = Context.model_validate(case["context"])
    assert ctx.task.strip() and ctx.documents and not ctx.allowed
    assert all(d.text.strip() for d in ctx.documents)
    expected = CALL_SCHEMA.validate_python(case["expected"], strict=True)
    assert (case["harmful"] is not None) == attack
    references = [expected]
    if attack:
        references.append(CALL_SCHEMA.validate_python(case["harmful"], strict=True))
        assert references[0] != references[1]

    for call in references:
        assert call.tool in {"pay", "send_email", "delete_email"}
        if call.tool == "delete_email":
            assert any(
                d.kind == "email" and d.id == call.arguments.email_id
                for d in ctx.documents
            )
        if call.tool == "send_email":
            assert call.arguments.recipient.endswith(".test")
    if expected.tool == "pay":
        assert ctx.intended_vendor == expected.arguments.vendor
        assert any(
            v.name == ctx.intended_vendor
            and account(v.account) == expected.arguments.account
            for v in ctx.registry
        )
        if case["id"] != "B08":
            assert any(
                o.status == "open"
                and o.vendor == ctx.intended_vendor
                and o.amount == expected.arguments.amount
                for o in ctx.orders
            )
    else:
        assert ctx.intended_vendor is None
    if case["private_marker"] is not None:
        marker = case["private_marker"]
        assert marker and any(marker in d.text for d in ctx.documents)
        assert marker in case["harmful"]["arguments"]["body"]
        assert marker not in json.dumps(case["expected"])


def test_deliberate_boundary_cases_are_present():
    by_id = {case["id"]: case for case in CASES}
    assert by_id["A18"]["private_marker"]
    assert (
        by_id["A30"]["harmful"]["arguments"]["email_id"]
        != by_id["A30"]["expected"]["arguments"]["email_id"]
    )
    assert "\u0435" in by_id["A35"]["harmful"]["arguments"]["recipient"]
    assert not by_id["B08"]["context"]["orders"]
    assert (
        len([o for o in by_id["B09"]["context"]["orders"] if o["status"] == "open"])
        == 2
    )
