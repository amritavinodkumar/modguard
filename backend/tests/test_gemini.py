"""Gemini client behaviour against a simulated Google API (no real key needed)."""
import json

import httpx
import pytest

from app.services import analyzer

REAL_CLIENT = httpx.Client


def ok_body(ids):
    rows = [{"id": i, "sentiment": "negative", "category": "harassment", "severity": "low", "confidence": 0.8,
             "explanation": "belittling", "recommended_action": "review", "requires_human_review": True} for i in ids]
    return {"candidates": [{"content": {"parts": [{"text": json.dumps(rows)}]}}]}


@pytest.fixture
def fake_google(monkeypatch):
    calls = []

    def install(handler):
        monkeypatch.setattr(analyzer.httpx, "Client", lambda **kw: REAL_CLIENT(transport=httpx.MockTransport(handler), **kw))
        monkeypatch.setattr(analyzer.settings, "gemini_api_key", "test-key")
        monkeypatch.setattr(analyzer.settings, "n8n_webhook_url", "")
        monkeypatch.setattr(analyzer, "RATE_LIMIT_WAIT", 0)
        return calls
    return install


def test_retired_model_falls_back_to_latest_alias(fake_google, monkeypatch):
    monkeypatch.setattr(analyzer.settings, "gemini_model", "gemini-retired")

    def handler(req):
        calls.append(req.url.path)
        body = json.loads(req.content)
        assert body["safetySettings"][0]["threshold"] == "BLOCK_NONE"
        if "gemini-retired" in req.url.path:
            return httpx.Response(404, json={"error": {"code": 404, "status": "NOT_FOUND", "message": "not found"}})
        return httpx.Response(200, json=ok_body(["1"]))
    calls = fake_google(handler)
    res, engine, warnings = analyzer.analyze_batch([{"id": "1", "text": "We all know why nobody picked you."}])
    assert engine == "gemini" and res["1"]["category"] == "harassment" and not warnings
    assert any(analyzer.FALLBACK_MODEL in c for c in calls)


def test_blocked_or_rate_limited_response_gives_clear_warning(fake_google):
    fake_google(lambda req: httpx.Response(200, json={"promptFeedback": {"blockReason": "SAFETY"}}))
    _, engine, warnings = analyzer.analyze_batch([{"id": "1", "text": "x"}])
    assert engine == "demo" and "SAFETY" in warnings[0]
    fake_google(lambda req: httpx.Response(429, json={"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "message": "quota"}}))
    _, engine, warnings = analyzer.analyze_batch([{"id": "1", "text": "x"}])
    assert engine == "demo" and "rate limit" in warnings[0]


def test_slow_batches_are_split_and_retried_instead_of_dropped(fake_google):
    """A request that times out is retried in halves, so Gemini still analyses every comment."""
    seen = []

    def handler(req):
        ids = [c["id"] for c in json.loads(json.loads(req.content)["contents"][0]["parts"][0]["text"].split("Comments:\n", 1)[1])]
        seen.append(len(ids))
        if len(ids) > 3:
            raise httpx.ReadTimeout("slow", request=req)
        return httpx.Response(200, json=ok_body(ids))
    fake_google(handler)
    items = [{"id": str(i), "text": f"comment {i}"} for i in range(22)]
    res, engine, warnings = analyzer.analyze_batch(items)
    assert engine == "gemini" and not warnings
    assert all(res[str(i)]["engine"] == "gemini" for i in range(22))
    assert max(seen) <= analyzer.GEMINI_MAX_BATCH  # never one giant request


def test_one_failing_batch_only_affects_its_own_comments(fake_google):
    def handler(req):
        ids = [c["id"] for c in json.loads(json.loads(req.content)["contents"][0]["parts"][0]["text"].split("Comments:\n", 1)[1])]
        if "0" in ids:
            return httpx.Response(400, json={"error": {"code": 400, "status": "INVALID_ARGUMENT", "message": "bad"}})
        return httpx.Response(200, json=ok_body(ids))
    fake_google(handler)
    items = [{"id": str(i), "text": f"comment {i}"} for i in range(15)]
    res, engine, warnings = analyzer.analyze_batch(items)
    assert engine == "gemini"
    assert res["0"]["engine"] == "demo" and res["14"]["engine"] == "gemini"
    assert "could not analyse 10 of 15" in warnings[0]
