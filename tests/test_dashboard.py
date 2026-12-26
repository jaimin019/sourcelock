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
