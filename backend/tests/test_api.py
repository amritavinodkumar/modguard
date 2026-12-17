"""End-to-end API tests against a temporary SQLite database."""
import os
import tempfile

os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test.db"
os.environ["GEMINI_API_KEY"] = ""
os.environ["N8N_WEBHOOK_URL"] = ""

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

c = TestClient(app)


def register(email="a@example.com"):
    r = c.post("/api/auth/register", json={"name": "Alice", "email": email, "password": "secret123"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_auth_flow():
    h = register("auth@example.com")
    assert c.post("/api/auth/register", json={"name": "Al", "email": "auth@example.com", "password": "secret123"}).status_code == 409
    assert c.post("/api/auth/login", json={"email": "auth@example.com", "password": "wrong"}).status_code == 401
    assert c.post("/api/auth/login", json={"email": "auth@example.com", "password": "secret123"}).status_code == 200
    assert c.post("/api/auth/register", json={"name": "B", "email": "bad", "password": "x"}).status_code == 422
    assert c.get("/api/auth/me").status_code == 401
    assert c.get("/api/auth/me", headers=h).json()["email"] == "auth@example.com"
    r = c.post("/api/auth/forgot-password", json={"email": "auth@example.com"}).json()
    token = r["dev_reset_link"].split("token=")[1]
    assert c.post("/api/auth/reset-password", json={"token": token, "password": "newpass123"}).status_code == 200
    assert c.post("/api/auth/login", json={"email": "auth@example.com", "password": "newpass123"}).status_code == 200


def test_oauth_not_configured():
    assert c.get("/api/oauth/instagram/start").status_code == 503
    assert c.get("/api/oauth/youtube/start").status_code == 503


COMMENTS = [
    ("Great video, loved the editing!", "fan1"), ("You are an idiot and nobody likes you", "troll"),
    ("Check my profile for free followers www.spam.io", "bot"), ("Your editing needs improvement.", "critic"),
    ("you are an idiot lol", "troll"), ("Free followers here www.spam.io", "bot2"),
]


class FakeYouTube:
    """Stands in for Google's API: records calls instead of making them."""
    def __init__(self):
        self.calls = []

    def channel(self, tok):
        return {"uploads": "UU1", "title": "Test channel"}

    def videos(self, tok, playlist, page=None):
        return {"items": [{"id": "vid1", "title": "Video one", "url": "https://youtu.be/vid1"}], "next": None}

    def comments(self, tok, vid, max_items=100, moderation_status="published"):
        return [{"external_id": f"c{i}", "text": t, "author_id": a, "author_name": a, "published_at": "2026-01-01T10:00:00Z"}
                for i, (t, a) in enumerate(COMMENTS)]

    def set_moderation_status(self, tok, cid, status):
        self.calls.append((cid, status))


def connect_youtube(email, monkeypatch):
    """Registers a user with a connected (fake) YouTube channel and syncs its comments."""
    from datetime import datetime, timedelta

    from app import models
    from app.database import SessionLocal
    from app.routers import accounts
    from app.security import encrypt
    from app.services import core

    fake = FakeYouTube()
    monkeypatch.setattr(accounts, "youtube", fake)
    monkeypatch.setattr(core, "youtube", fake)
    h = register(email)
    uid = c.get("/api/auth/me", headers=h).json()["id"]
    with SessionLocal() as db:
        db.add(models.ConnectedAccount(user_id=uid, platform="youtube", external_id="UC1", username="test",
                                       access_token_enc=encrypt("tok"),
                                       token_expires_at=datetime.utcnow() + timedelta(hours=1)))
        db.commit()
    return h, fake


def test_sync_analysis_moderation_and_isolation(monkeypatch):
    h, fake = connect_youtube("mod@example.com", monkeypatch)
    r = c.post("/api/accounts/sync", headers=h).json()
    assert r["new"] == 6 and r["analyzed"] == 6 and r["accounts"][0]["error"] is None
    assert c.post("/api/accounts/sync", headers=h).json()["new"] == 0  # de-duplicated
    q = c.get("/api/comments?queue=true", headers=h).json()
    assert q["total"] > 0
    first = q["items"][0]
    assert {"sentiment", "category", "severity", "confidence", "explanation", "recommended_action", "requires_human_review"} <= first.keys()
    assert c.post("/api/moderation/actions", headers=h, json={"comment_ids": [first["id"]], "action": "hold"}).status_code == 400  # needs confirm
    r = c.post("/api/moderation/actions", headers=h, json={"comment_ids": [first["id"]], "action": "hold", "confirm": True}).json()
    assert r["succeeded"][0]["execution"] == "platform" and fake.calls[-1][1] == "heldForReview"
    assert c.get("/api/moderation/history", headers=h).json()["total"] == 1
    assert c.get("/api/dashboard", headers=h).json()["totals"]["comments"] == 6
    assert c.get("/api/intelligence", headers=h).json()["summary"]["repeat_authors"] >= 1
    # another user cannot see or moderate these comments
    h2 = register("other@example.com")
    assert c.get("/api/comments", headers=h2).json()["total"] == 0
    assert c.post("/api/moderation/actions", headers=h2, json={"comment_ids": [first["id"]], "action": "approve", "confirm": True}).status_code == 404


def test_bulk_remove_maps_to_platform_action(monkeypatch):
    h, fake = connect_youtube("remove@example.com", monkeypatch)
    c.post("/api/accounts/sync", headers=h)
    ids = [x["id"] for x in c.get("/api/comments?category=spam&limit=5", headers=h).json()["items"]]
    assert ids
    r = c.post("/api/moderation/actions", headers=h, json={"comment_ids": ids, "action": "remove", "confirm": True}).json()
    assert len(r["succeeded"]) == len(ids) and all(x["status"] == "rejected" for x in r["succeeded"])
    assert {s for _, s in fake.calls} == {"rejected"}  # YouTube cannot delete others' comments: reject instead
    hist = c.get("/api/moderation/history", headers=h).json()["items"]
    assert {x["action"] for x in hist} == {"reject"}  # recorded as the concrete action taken


def test_demo_and_dataset_endpoints_removed():
    h = register("gone@example.com")
    assert c.post("/api/auth/demo").status_code in (404, 405)
    assert c.post("/api/sample/load", headers=h).status_code in (404, 405)
    assert c.get("/api/datasets", headers=h).status_code == 404


def test_cleanup_purges_offline_data():
    from app import models
    from app.database import SessionLocal
    from app.services.cleanup import purge_offline_data
    with SessionLocal() as db:
        u = models.User(email="demo@modguard.local", name="Demo", auth_provider="demo", is_demo=True)
        db.add(u)
        db.flush()
        p = models.Post(user_id=u.id, source="sample", platform="instagram", external_id="s1", title="t")
        db.add(p)
        db.flush()
        db.add(models.Comment(user_id=u.id, post_id=p.id, platform="instagram", source="sample", content_hash="x",
                              author_id="a", author_name="a", text="hi"))
        db.commit()
    purge_offline_data()
    with SessionLocal() as db:
        assert db.query(models.User).filter_by(email="demo@modguard.local").count() == 0
        assert db.query(models.Comment).filter(models.Comment.source.in_(["sample", "dataset"])).count() == 0
