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
