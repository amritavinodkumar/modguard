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
