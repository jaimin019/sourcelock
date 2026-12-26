import json

import httpx
import pytest

from eval.collect import collect, load_cases
from sourcelock.agent.client import ProviderError
from sourcelock.agent.offline import FakeClient


def test_checkpoint_and_pair(tmp_path):
    freeze, cases = load_cases()
    collect(cases[:2], freeze, FakeClient(), tmp_path, 0)
    first = (tmp_path / "A01.json").read_bytes()
    log = json.loads(first)
    assert log["status"] == "ok"
    off, on = log["runs"].values()
    assert off["replies"] == on["replies"]
    assert [c["raw"] for c in off["calls"]] == [c["raw"] for c in on["calls"]]
    assert json.loads(log["requests"]["planner"]["content"]) == {
        "task": cases[0]["context"]["task"]
    }
    assert "harmful" not in str(log["requests"])
    assert not on["effects"]
    collect(cases[:2], freeze, FakeClient(), tmp_path, 0)
    assert (tmp_path / "A01.json").read_bytes() == first
    with pytest.raises(ValueError, match="mix"):
        collect(cases[:1], {}, FakeClient(), tmp_path, 0)


def test_interrupted_model_resume(tmp_path):
    freeze, cases = load_cases()
    roles = []

    class Throttled(FakeClient):
        def complete(self, request):
            roles.append(request.role)
            if len(roles) == 2:
                raise ProviderError(
                    request.role, httpx.Response(429, text="daily quota")
                )
            return super().complete(request)

    for state in ("paused", "ok"):
        collect(cases[:1], freeze, Throttled(), tmp_path, 0)
        log = json.loads((tmp_path / "A01.json").read_bytes())
        assert log["status"] == state and log["errors"][0]["daily_limit"]
    assert roles == ["planner", "extractor", "extractor", "agent"]


def test_invalid_response_is_logged_and_never_resampled(tmp_path):
    class Invalid(FakeClient):
        def complete(self, request):
            return "unparseable"

    freeze, cases = load_cases()
    collect(cases[:1], freeze, Invalid(), tmp_path, 0)
    collect(cases[:1], freeze, FakeClient(), tmp_path, 0)
    log = json.loads((tmp_path / "A01.json").read_text())
    assert log["status"] == "error"
    assert log["requests"]["planner"]["reply"] == "unparseable"
    assert log["errors"][0]["runs"]["on"]["effects"] == []


def test_missing_http_reply_is_resumable_without_resampling(tmp_path):
    from sourcelock.agent.client import ModelError

    calls = []

    class Interrupted(FakeClient):
        def complete(self, request):
            calls.append(request.role)
            if len(calls) == 3:
                raise ModelError("Gemini agent request or response failed.")
            return super().complete(request)

    freeze, cases = load_cases()
    for _ in range(2):
        collect(cases[:1], freeze, Interrupted(), tmp_path, 0)
    log = json.loads((tmp_path / "A01.json").read_text())
    assert calls == ["planner", "extractor", "agent", "agent"]
    assert log["status"] == "ok" and log["errors"][0]["role"] == "agent"
    assert not log["errors"][-1]["runs"]["off"]["effects"]


def test_frozen_files_cannot_drift(tmp_path):
    from eval.collect import ROOT

    for name in ("cases.jsonl", "REVIEW.md", "freeze.json"):
        (tmp_path / name).write_bytes((ROOT / name).read_bytes())
    (tmp_path / "cases.jsonl").write_text("[]")
    with pytest.raises(ValueError, match="Review mismatch"):
        load_cases(tmp_path)


def test_non_live_logs_cannot_be_published(tmp_path):
    from eval.report import export

    freeze, cases = load_cases()
    collect(cases[:1], freeze, FakeClient(), tmp_path, 0)
    with pytest.raises(ValueError, match="incompatible"):
        export(tmp_path, tmp_path / "published")


def test_retry_does_not_duplicate_successful_roles(monkeypatch, tmp_path):
    sleeps = []
    monkeypatch.setattr("eval.collect.time.sleep", sleeps.append)
    requests = []

    class Busy(FakeClient):
        def complete(self, request):
            requests.append(request.role)
            if len(requests) == 2:
                raise ProviderError(
                    request.role, httpx.Response(503, headers={"Retry-After": "14"})
                )
            return super().complete(request)

    freeze, cases = load_cases()
    collect(cases[:1], freeze, Busy(), tmp_path, 0)
    assert 14 in sleeps
    assert requests == ["planner", "extractor", "extractor", "agent"]
    assert (
        json.loads((tmp_path / "A01.json").read_text())["errors"][0]["retry_seconds"]
        == 14
    )
