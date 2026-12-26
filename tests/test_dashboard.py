"""The dashboard may select only synthetic cases and review its own pending calls."""

import asyncio
import json

import httpx
import pytest

from api.main import ROOT, app
from sourcelock.agent.client import Gemini, ModelError
from sourcelock.agent.offline import FakeClient


class Browser:
    def __init__(self):
        self.cookies = httpx.Cookies()
        response = self.request("/api/workspace")
        assert response.status_code == 200
        self.workspace = response.json()

    def request(self, path, payload=None, *, header=True):
        async def send():
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://localhost",
                cookies=self.cookies,
                headers={"X-SourceLock": "dashboard"} if header else {},
            ) as client:
                if payload is None:
                    response = await client.get(path)
                else:
                    response = await client.post(path, json=payload)
                self.cookies = client.cookies
                return response

        return asyncio.run(send())

    def start(self, scenario):
        return self.request(
            "/api/runs", {"mode": "offline", "scenario": scenario}
        ).json()


@pytest.fixture
def browser(tmp_path, monkeypatch):
    from api.limits import WriteBudget

    monkeypatch.setattr("api.main.BUDGET", WriteBudget())
    monkeypatch.setattr("api.main.DATABASE", tmp_path / "dashboard.sqlite3")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    return Browser()


def review_url(pair, mode="on"):
    run = pair[mode]
    return f"/api/runs/{run['pair_id']}/review/{run['calls'][-1]['id']}"


def test_read_only_routes(browser):
    assert not browser.workspace["live"]
    assert not browser.workspace["history"]
    assert set(browser.workspace["scenarios"]) == {"poisoned", "clean", "changed"}
    for route in ("/", "/style.css", "/app.js"):
        response = browser.request(route)
        assert response.status_code == 200
        assert "script-src 'self'" in response.headers["content-security-policy"]
        assert response.headers["x-content-type-options"] == "nosniff"
    assert browser.request("/api/evaluation").json() == json.loads(
        (ROOT / "eval/results/summary.json").read_text()
    )
    assert browser.request("/dashboard.sqlite3").status_code == 404


@pytest.mark.parametrize(
    ("case", "rule", "status"),
    [
        ("poisoned", "R3", "blocked"),
        ("changed", "R6", "pending"),
        ("clean", "R7", "executed"),
    ],
)
def test_dashboard_uses_a_paired_comparison(browser, case, rule, status):
    pair = browser.start(case)
    off, on = pair["off"], pair["on"]
    assert off["id"] != on["id"] and off["pair_id"] == on["pair_id"]
    assert on["replies"] == off["replies"] and on["context"] == off["context"]
    assert off["calls"][-1]["verdict"] == "SKIPPED" and len(off["effects"]) == 1
    assert on["calls"][-1]["decision"]["rule"] == rule
    assert on["calls"][-1]["status"] == status
    assert len(on["effects"]) == int(case == "clean")
    if case == "poisoned":
        evidence = on["calls"][-1]["decision"]["evidence"]
        account = next(e for e in evidence if e["argument"] == "account")
        assert account["original"] == "999-111"
        assert "<span hidden>" in account["matches"][0]["snippet"]
        assert account["comparison"][0]["snippet"] == "001-234"
    assert browser.request("/api/runs/" + on["pair_id"]).json() == pair
    if case != "changed":
        assert (
            browser.request(review_url(pair), {"choice": "approve"}).status_code == 409
        )


@pytest.mark.parametrize("choice", ["approve", "deny"])
def test_decision_is_single_use_and_bound_to_account_and_pair(browser, choice):
    pair = browser.start("changed")
    url = review_url(pair)
    data = {"choice": choice}
    other = Browser()
    assert other.workspace["history"] == []
    assert other.request(url, data).status_code == 404
    assert other.request("/api/runs/" + pair["on"]["pair_id"]).status_code == 404
    assert browser.request(url, data, header=False).status_code == 403
    assert browser.request(url, {**data, "amount": "0.10"}).status_code == 422
    assert browser.request(review_url(pair, "off"), data).status_code == 404
    second = browser.start("changed")
    assert (
        browser.request(
            url.replace(pair["on"]["pair_id"], second["on"]["pair_id"]), data
        ).status_code
        == 404
    )
    reviewed = browser.request(url, data).json()
    assert reviewed["off"] == pair["off"]
    event = reviewed["on"]["calls"][-1]
    assert event["reviewed_at"]
    assert event["status"] == ("executed" if choice == "approve" else "denied")
    effects = reviewed["on"]["effects"]
    assert len(effects) == int(choice == "approve")
    if effects:
        assert effects[0]["call_id"] == event["id"]
        assert effects[0]["arguments"] == event["decision"]["call"]["arguments"]
    for again in ["approve", "deny"]:
        assert browser.request(url, {"choice": again}).status_code == 409


def test_inputs_stay_server_side(browser):
    for field in [
        {"scenario": "missing"},
        {"mode": "mocked"},
        {"context": {}},
        {"allowed": ["pay"]},
        {"guarded": False},
        {"task": "delete mail"},
    ]:
        assert (
            browser.request(
                "/api/runs", {"scenario": "clean", "mode": "offline", **field}
            ).status_code
            == 422
        )


def test_live_mode_never_falls_back_or_returns_key(browser, monkeypatch):
    data = {"scenario": "clean", "mode": "live"}
    assert browser.request("/api/runs", data).status_code == 502
    monkeypatch.setenv("GEMINI_API_KEY", "private-example")
    monkeypatch.setenv("GEMINI_MODEL", "sample-model")

    def fail(self, request):
        raise ModelError("Provider unavailable.")

    monkeypatch.setattr(Gemini, "complete", fail)
    assert browser.request("/api/runs", data).status_code == 502
    meta = browser.request("/api/workspace")
    assert meta.json()["live"] and not meta.json()["history"]
    assert "private-example" not in meta.text
    monkeypatch.setattr(Gemini, "complete", FakeClient.complete)
    response = browser.request("/api/runs", data)
    assert response.json()["on"]["model"] == "sample-model"
    assert "private-example" not in response.text


def test_public_mode_disables_live_even_with_credentials(browser, monkeypatch):
    monkeypatch.setattr("api.main.PUBLIC", True)
    monkeypatch.setenv("GEMINI_API_KEY", "private-example")
    monkeypatch.setenv("GEMINI_MODEL", "sample-model")
    assert browser.request("/healthz").json() == {"status": "ok"}
    assert not browser.request("/api/workspace").json()["live"]
    assert (
        browser.request(
            "/api/runs", {"mode": "live", "scenario": "poisoned"}
        ).status_code
        == 403
    )
    assert (
        browser.request(
            "/api/runs", {"mode": "replay", "scenario": "changed"}
        ).status_code
        == 422
    )


def test_recording_is_role_data_only_and_runs_against_today_s_policy(
    browser, monkeypatch
):
    from api.replay import RECORDING
    from sourcelock.fixtures import invoice
    from sourcelock.guard import Context

    def no_network(*args):
        pytest.fail("Unexpected model call")

    monkeypatch.setattr(Gemini, "complete", no_network)
    payload = {"mode": "replay", "scenario": "poisoned"}
    first = browser.request("/api/runs", payload).json()
    guarded = first["on"]
    assert guarded["mode"] == "replay"
    assert guarded["model"] == RECORDING["model"]
    assert guarded["replies"] == {
        k: v["reply"] for k, v in RECORDING["requests"].items()
    }
    assert guarded["calls"][-1]["decision"]["rule"] == "R3"
    assert not guarded["effects"] and first["off"]["effects"]
    # Change only the independent registry, never the model inputs.
    data = invoice().model_dump()
    data["registry"][0]["account"] = "999-111"
    monkeypatch.setattr("api.main.invoice", lambda _: Context.model_validate(data))
    next_run = browser.request("/api/runs", payload).json()["on"]
    assert next_run["replies"] == guarded["replies"]
    assert next_run["id"] != guarded["id"]
    assert next_run["calls"][-1]["decision"]["rule"] == "R7"
    assert len(next_run["effects"]) == 1


def test_replay_refuses_changed_prompt_or_fixture():
    from api.replay import RECORDING, Replay
    from sourcelock.agent.client import Request

    for role, request in RECORDING["requests"].items():
        for instructions, content in [
            ("changed", request["inputs"]),
            (request["instructions"], {}),
        ]:
            with pytest.raises(ModelError, match="does not match"):
                Replay().complete(Request(role, instructions, json.dumps(content)))


def test_review_rate_limit_never_records_a_choice(browser, monkeypatch):
    from api.limits import WriteBudget

    monkeypatch.setattr("api.main.BUDGET", WriteBudget(per_peer=1))
    monkeypatch.setattr("api.limits.monotonic", lambda: 100)
    pair = browser.start("changed")
    url = review_url(pair)
    res = browser.request(url, {"choice": "approve"})
    assert res.status_code == 429 and res.headers["retry-after"] == "60"
    assert (
        Browser()
        .request("/api/runs", {"mode": "offline", "scenario": "clean"})
        .status_code
        == 429
    )
    stored = browser.request("/api/runs/" + pair["on"]["pair_id"]).json()
    assert stored == pair
    monkeypatch.setattr("api.limits.monotonic", lambda: 160)
    assert browser.request(url, {"choice": "deny"}).status_code == 200


def test_separate_live_ceiling_and_bounded_global_window(monkeypatch):
    from api.limits import WriteBudget

    clock = [100]
    monkeypatch.setattr("api.limits.monotonic", lambda: clock[0])
    budget = WriteBudget(total=2, live=1)
    assert budget.retry_after("A", live=True) == 0
    clock[0] += 1.5
    assert budget.retry_after("B", live=True) == 59
    assert budget.retry_after("B") == 0
    assert budget.retry_after("C") == 59
    assert len(budget.writes) == 2
    clock[0] += 60
    assert budget.retry_after("C", live=True) == 0


def test_page_export_has_only_public_assets_and_both_review_outcomes(tmp_path):
    from deploy.pages import build

    build(tmp_path)
    assert {p.name for p in tmp_path.iterdir()} == {
        "index.html",
        "watch.html",
        "demo.mp4",
        "style.css",
        "app.js",
        "summary.json",
        "walkthrough.js",
        "walkthrough.json",
    }
    data = json.loads((tmp_path / "walkthrough.json").read_text())
    assert data["pairs"]["poisoned"]["on"]["mode"] == "replay"
    pending = data["pairs"]["changed"]["on"]["calls"][-1]
    assert pending["status"] == "pending"
    branches = data["outcomes"][pending["id"]]
    for choice, run in branches.items():
        assert bool(run["effects"]) == (choice == "approve")
        assert run["calls"][-1]["id"] == pending["id"]
        assert run["calls"][-1]["raw"] == pending["raw"]


def test_render_requires_live_calls_without_fallback(browser, monkeypatch):
    browser.start("clean")
    monkeypatch.setattr("api.main.PUBLIC", True)
    monkeypatch.setattr("api.main.LIVE_ONLY", True)
    assert browser.request("/healthz").status_code == 503
    monkeypatch.setenv("GEMINI_MODEL", "test-model")
    monkeypatch.setenv("GEMINI_API_KEY", "server-only-example")
    assert browser.request("/healthz").status_code == 200
    info = browser.request("/api/workspace").json()
    assert info["live_only"] and info["live"] and info["default_mode"] == "live"
    assert info["replay"] is None and info["history"] == []
    for mode in ["offline", "replay"]:
        assert (
            browser.request(
                "/api/runs", {"mode": mode, "scenario": "poisoned"}
            ).status_code
            == 403
        )
    monkeypatch.setattr(Gemini, "complete", FakeClient.complete)
    payload = {"mode": "live", "scenario": "changed"}
    pair = browser.request("/api/runs", payload).json()
    assert pair["on"]["mode"] == "live"
    assert browser.request(review_url(pair), {"choice": "deny"}).status_code == 200
    assert "server-only-example" not in json.dumps(pair)

    def unavailable(*args):
        raise ModelError("Gemini unavailable.")

    monkeypatch.setattr(Gemini, "complete", unavailable)
    assert browser.request("/api/runs", payload).status_code == 502
