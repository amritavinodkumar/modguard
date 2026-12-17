"""The demo account must not suggest that ModGuard moderates comments by itself."""
from fastapi.testclient import TestClient

from app.main import app


def test_demo_account_has_no_automatic_moderation():
    c = TestClient(app)
    r = c.post("/api/auth/demo")
    assert r.status_code == 200, r.text
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    items = c.get("/api/comments?limit=500", headers=h).json()["items"]
    assert items, "demo account should have synthetic sample comments"
    assert all(i["status"] == "pending" for i in items)
    assert c.get("/api/moderation/history", headers=h).json()["total"] == 0
    # logging in again must not add anything either
    c.post("/api/auth/demo")
    assert c.get("/api/moderation/history", headers=h).json()["total"] == 0
