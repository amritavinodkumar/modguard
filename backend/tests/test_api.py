"""End-to-end API tests against a temporary SQLite database."""
import os
import tempfile

os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{tempfile.mkdtemp()}/test.db"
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
        # the creator picked this video for analysis (sync only follows posts that were chosen)
        db.add(models.Post(user_id=uid, source="youtube", platform="youtube", external_id="vid1", title="Video one",
                           url="https://youtu.be/vid1"))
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


# ---------------------------------------------------------------- Instagram (Unified Login), Meta API simulated
def fake_meta(requests_seen):
    """httpx transport that answers like graph.facebook.com for one Instagram professional account."""
    import json as _json

    import httpx

    def handler(req: httpx.Request):
        requests_seen.append((req.method, req.url.path, dict(req.url.params)))
        p = req.url.path
        if p.endswith("/oauth/access_token"):
            return httpx.Response(200, json={"access_token": "SUAT", "token_type": "bearer"})
        if p.endswith("/me/assigned_instagram_accounts"):
            return httpx.Response(200, json={"data": [{"id": "1789", "username": "creator"}]})
        if p.endswith("/me"):
            return httpx.Response(200, json={"client_business_id": "555"})
        if p.endswith("/1789/media"):
            return httpx.Response(200, json={"data": [{"id": "m1", "caption": "My post", "media_type": "IMAGE",
                                                       "permalink": "https://www.instagram.com/p/ABC/", "media_url": "x.jpg",
                                                       "timestamp": "2026-01-01T10:00:00+0000", "comments_count": 6}]})
        if p.endswith("/1789"):
            return httpx.Response(200, json={"id": "1789", "username": "creator", "name": "Creator",
                                             "followers_count": 10, "media_count": 1})
        if p.endswith("/m1/comments"):
            return httpx.Response(200, json={"data": [
                {"id": f"ig{i}", "text": t, "timestamp": "2026-01-01T11:00:00+0000", "username": a,
                 "from": {"id": f"u{a}", "username": a}, "hidden": False} for i, (t, a) in enumerate(COMMENTS)]})
        if req.method in ("POST", "DELETE") and p.split("/")[-1].startswith("ig"):
            return httpx.Response(200, json={"success": True})
        return httpx.Response(404, content=_json.dumps({"error": {"message": f"unexpected {p}"}}))
    return httpx.MockTransport(handler)


def test_instagram_unified_login_connect_sync_and_moderate(monkeypatch):
    from urllib.parse import parse_qs, urlparse

    import httpx

    from app.config import get_settings
    from app.services import platforms

    s = get_settings()
    for k, v in {"meta_app_id": "123", "meta_app_secret": "shh", "instagram_config_id": "cfg9",
                 "instagram_redirect_uri": "https://example.ngrok-free.app/api/oauth/instagram/callback"}.items():
        monkeypatch.setattr(s, k, v)
    seen = []
    transport = fake_meta(seen)
    real_client = httpx.Client
    monkeypatch.setattr(platforms.httpx, "Client", lambda **kw: real_client(transport=transport, **kw))

    h = register("ig@example.com")
    r = c.get("/api/oauth/instagram/start?purpose=connect", headers=h)
    assert r.status_code == 200, r.text
    url = urlparse(r.json()["authorize_url"])
    q = parse_qs(url.query)
    assert url.netloc == "www.facebook.com" and q["config_id"] == ["cfg9"] and q["client_id"] == ["123"]
    assert "shh" not in r.json()["authorize_url"]  # the app secret never leaves the backend

    r = c.get(f"/api/oauth/instagram/callback?code=abc&state={q['state'][0]}", follow_redirects=False)
    assert r.status_code == 302 and "connected=instagram" in r.headers["location"], r.headers["location"]
    tok_req = next(x for x in seen if x[1].endswith("/oauth/access_token"))
    assert tok_req[1].startswith("/v27.0/") and tok_req[2]["client_secret"] == "shh" and tok_req[2]["code"] == "abc"
    acct = c.get("/api/accounts", headers=h).json()
    assert any(a["platform"] == "instagram" and a["username"] == "creator" for a in acct["accounts"])

    r = c.post("/api/accounts/sync", headers=h).json()
    assert r["new"] == 0 and r["accounts"][0]["posts_checked"] == 0  # nothing is analysed until a post is chosen
    r = c.post("/api/accounts/fetch-comments", headers=h, json={"platform": "instagram", "media_id": "m1"})
    assert r.status_code == 200, r.text
    assert c.get("/api/comments?limit=50", headers=h).json()["total"] == 6
    r = c.post("/api/accounts/sync", headers=h).json()
    assert r["new"] == 0 and r["accounts"][0]["posts_checked"] == 1 and r["accounts"][0]["error"] is None
    spam = [x["id"] for x in c.get("/api/comments?category=spam&limit=5", headers=h).json()["items"]]
    r = c.post("/api/moderation/actions", headers=h, json={"comment_ids": spam[:1], "action": "hide", "confirm": True}).json()
    assert r["succeeded"][0]["execution"] == "platform"
    hide = [x for x in seen if x[0] == "POST"][-1]
    assert hide[2]["hide"] == "true" and hide[1].startswith("/v27.0/ig")


def test_connecting_moves_platform_account_between_modguard_users(monkeypatch):
    """A channel linked to an older MODGUARD account moves (with its comments) to the account that connects it."""
    from urllib.parse import parse_qs, urlparse

    from app.config import get_settings
    from app.routers import oauth

    from sqlalchemy import delete

    from app import models
    from app.database import SessionLocal
    with SessionLocal() as db:  # earlier tests link the same fake channel; start from one real-world-like link
        for m in (models.ModerationAction, models.Comment, models.Post, models.ConnectedAccount):
            db.execute(delete(m).where(m.platform == "youtube") if m is models.ConnectedAccount else delete(m).where(m.source == "youtube"))
        db.commit()
    h_old, fake = connect_youtube("first@example.com", monkeypatch)
    assert c.post("/api/accounts/sync", headers=h_old).json()["new"] == 6

    class FakeGoogle(FakeYouTube):
        def authorize_url(self, state, challenge):
            return f"https://accounts.google.com/o/oauth2/v2/auth?state={state}"

        def exchange_code(self, code, verifier):
            return {"access_token": "tok2", "refresh_token": "rt", "expires_at": None, "scopes": "youtube.force-ssl"}

        def userinfo(self, tok):
            return {"email": "first@example.com"}

        def channel(self, tok):
            return {"id": "UC1", "uploads": "UU1", "title": "Test channel", "custom_url": "@test", "thumbnail": "",
                    "subscribers": 1, "video_count": 1}

    monkeypatch.setattr(oauth, "youtube", FakeGoogle())
    s = get_settings()
    monkeypatch.setattr(s, "google_client_id", "id")
    monkeypatch.setattr(s, "google_client_secret", "secret")

    h_new = register("second@example.com")
    url = c.get("/api/oauth/youtube/start?purpose=connect", headers=h_new).json()["authorize_url"]
    state = parse_qs(urlparse(url).query)["state"][0]
    r = c.get(f"/api/oauth/youtube/callback?code=x&state={state}", follow_redirects=False)
    assert "connected=youtube" in r.headers["location"], r.headers["location"]
    assert [a["platform"] for a in c.get("/api/accounts", headers=h_new).json()["accounts"]] == ["youtube"]
    assert c.get("/api/accounts", headers=h_old).json()["accounts"] == []
    assert c.get("/api/comments", headers=h_new).json()["total"] == 6
    assert c.get("/api/comments", headers=h_old).json()["total"] == 0


def test_username_login_and_sign_in_details():
    r = c.post("/api/auth/register", json={"name": "Una", "email": "una@example.com", "username": "@Una.Creates", "password": "secret123"})
    assert r.status_code == 200, r.text
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert r.json()["user"]["username"] == "una.creates" and r.json()["user"]["has_password"]
    # sign in with username (any case, optional @) or email
    for ident in ("una.creates", "@UNA.creates", "UNA@example.com"):
        assert c.post("/api/auth/login", json={"identifier": ident, "password": "secret123"}).status_code == 200, ident
    assert c.post("/api/auth/login", json={"email": "una@example.com", "password": "secret123"}).status_code == 200  # old clients
    assert c.post("/api/auth/login", json={"identifier": "una.creates", "password": "nope"}).status_code == 401
    assert c.post("/api/auth/register", json={"name": "Xa", "email": "x2@example.com", "username": "una.creates", "password": "secret123"}).status_code == 409
    assert c.post("/api/auth/register", json={"name": "Xa", "email": "x3@example.com", "username": "a b", "password": "secret123"}).status_code == 422
    # rename, then change password with the current one
    assert c.put("/api/auth/profile", headers=h, json={"name": "Una", "username": "una_live"}).json()["username"] == "una_live"
    assert c.put("/api/auth/password", headers=h, json={"current_password": "wrong", "new_password": "newpass123"}).status_code == 400
    assert c.put("/api/auth/password", headers=h, json={"current_password": "secret123", "new_password": "newpass123"}).status_code == 200
    assert c.post("/api/auth/login", json={"identifier": "una_live", "password": "newpass123"}).status_code == 200


def test_platform_only_account_can_add_username_and_password():
    """Someone who signed up with Instagram (no email) can add a username + password and sign in directly."""
    from app import models
    from app.database import SessionLocal
    from app.security import create_access_token
    with SessionLocal() as db:
        u = models.User(name="IG person", auth_provider="instagram")
        db.add(u)
        db.commit()
        h = {"Authorization": f"Bearer {create_access_token(u.id)}"}
    me = c.get("/api/auth/me", headers=h).json()
    assert me["has_password"] is False and me["email"] is None
    assert c.put("/api/auth/password", headers=h, json={"new_password": "secret123"}).status_code == 422  # nothing to sign in with yet
    assert c.put("/api/auth/profile", headers=h, json={"name": "IG person", "username": "igperson"}).status_code == 200
    assert c.put("/api/auth/password", headers=h, json={"new_password": "secret123"}).status_code == 200
    assert c.post("/api/auth/login", json={"identifier": "igperson", "password": "secret123"}).status_code == 200


def test_rule_analyzer_on_tricky_comments():
    """Sarcasm, jokes, backhanded compliments and indirect put-downs (hand-written examples, not real data)."""
    from app.services.heuristic import analyze_one
    from tests.tricky_cases import CASES, HARMFUL, OK
    misses = [(t, analyze_one(t)["category"]) for t, want in CASES if analyze_one(t)["category"] not in want]
    assert not misses, misses
    friendly = [t for t, want in CASES if want <= OK]
    assert not [t for t in friendly if analyze_one(t)["category"] in HARMFUL]  # no friendly comment flagged as harassment


def test_background_auto_sync_and_overlap_guard(monkeypatch):
    """The server-side job syncs accounts with nobody logged in; a second sync for the same user is skipped, not doubled."""
    from app import models
    from app.database import SessionLocal
    from app.main import run_auto_sync_once
    from app.routers import accounts

    from sqlalchemy import delete
    with SessionLocal() as db:  # isolate from earlier tests that reuse the fake channel
        for m in (models.ModerationAction, models.Comment, models.Post):
            db.execute(delete(m).where(m.source == "youtube"))
        db.execute(delete(models.ConnectedAccount))
        db.commit()
    h, fake = connect_youtube("auto@example.com", monkeypatch)
    assert run_auto_sync_once() == 6
    assert c.get("/api/comments", headers=h).json()["total"] == 6
    assert run_auto_sync_once() == 0  # nothing new the second time

    uid = c.get("/api/auth/me", headers=h).json()["id"]
    accounts._syncing.add(uid)  # pretend a sync is already running for this user
    try:
        assert c.post("/api/accounts/sync", headers=h).json().get("skipped") is True
    finally:
        accounts._syncing.discard(uid)

    with SessionLocal() as db:  # an expired connection is skipped by the background job instead of retried
        db.query(models.ConnectedAccount).filter_by(user_id=uid).update({"status": "expired", "last_error": "Reconnect"})
        db.commit()
    fake.calls.clear()
    with SessionLocal() as db:
        r = accounts.sync_user(db, db.get(models.User, uid), background=True)
    assert r["accounts"][0]["error"] == "Reconnect" and r["accounts"][0]["posts_checked"] == 0


def test_sync_survives_network_error(monkeypatch):
    h, fake = connect_youtube("flaky@example.com", monkeypatch)
    import httpx
    def boom(*a, **k):
        raise httpx.ConnectError("offline")
    monkeypatch.setattr(fake, "comments", boom)
    r = c.post("/api/accounts/sync", headers=h)
    assert r.status_code == 200 and "Could not reach YouTube" in r.json()["accounts"][0]["error"]


def test_password_reset_email_is_sent(monkeypatch):
    from app.routers import auth
    sent = []
    monkeypatch.setattr(auth, "send_email", lambda to, subject, text: sent.append((to, subject, text)) or True)
    register("mailme@example.com")
    r = c.post("/api/auth/forgot-password", json={"email": "mailme@example.com"}).json()
    assert "dev_reset_link" not in r  # emailed, so not shown on screen
    assert sent and sent[0][0] == "mailme@example.com" and "/reset-password?token=" in sent[0][2]
    token = sent[0][2].split("token=")[1].split()[0]
    assert c.post("/api/auth/reset-password", json={"token": token, "password": "brandnew123"}).status_code == 200
    # unknown accounts get the same answer and no email
    assert c.post("/api/auth/forgot-password", json={"email": "nobody@example.com"}).json()["message"] == r["message"]
    assert len(sent) == 1


def test_mailer_talks_smtp(monkeypatch):
    """send_email speaks real SMTP (checked against a stub server object)."""
    import smtplib

    from app.config import get_settings
    from app.services import mailer
    s = get_settings()
    for k, v in {"smtp_host": "smtp.example.com", "smtp_port": 587, "smtp_user": "u", "smtp_password": "p", "smtp_from": "MODGUARD <m@example.com>"}.items():
        monkeypatch.setattr(s, k, v)
    log = []

    class FakeSMTP:
        def __init__(self, host, port, timeout=None): log.append(("connect", host, port))
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def ehlo(self): pass
        def has_extn(self, name): return True
        def starttls(self, context=None): log.append(("starttls",))
        def login(self, u, p): log.append(("login", u))
        def send_message(self, msg): log.append(("send", msg["To"], msg["Subject"]))
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    assert mailer.send_email("x@example.com", "Hi", "body")
    assert log == [("connect", "smtp.example.com", 587), ("starttls",), ("login", "u"), ("send", "x@example.com", "Hi")]


def test_rule_analysed_comments_are_retried_with_ai_and_corrections_learned(monkeypatch):
    """Comments that fell back to the rules get re-analysed by the AI automatically; the creator's overrides
    become examples for the AI."""
    from app import models
    from app.database import SessionLocal
    from app.services import analyzer, core

    h, _ = connect_youtube("retry@example.com", monkeypatch)
    c.post("/api/accounts/sync", headers=h)
    uid = c.get("/api/auth/me", headers=h).json()["id"]
    items = c.get("/api/comments", headers=h).json()["items"]
    assert items and all(i["engine"] == "demo" for i in items)  # no AI key in tests
    st = c.get("/api/analysis/status", headers=h).json()
    assert st["awaiting_ai"] == len(items)

    # creator overrules the AI on one comment
    first = items[0]
    other = "approve" if first["recommended_action"] != "approve" else "hide"
    r = c.post("/api/moderation/actions", headers=h, json={"comment_ids": [first["id"]], "action": other, "confirm": True})
    assert r.status_code == 200 and r.json()["succeeded"]

    seen = {}

    def fake_ai(batch, context):
        seen["context"] = context
        return {b["id"]: {"sentiment": "neutral", "category": "safe", "severity": "none", "confidence": 0.9,
                          "explanation": "ok", "recommended_action": "approve", "requires_human_review": False}
                for b in batch}, []
    monkeypatch.setattr(analyzer.settings, "gemini_api_key", "test-key")
    monkeypatch.setattr(analyzer.settings, "n8n_webhook_url", "")
    monkeypatch.setattr(analyzer, "_run_gemini", fake_ai)
    with SessionLocal() as db:
        fixed = core.retry_with_ai(db, db.get(models.User, uid))
    assert fixed == len(items) - 1  # the comment the creator already handled is left alone
    assert "earlier decisions" in seen["context"] and first["text"][:30] in seen["context"]
    st = c.get("/api/analysis/status", headers=h).json()
    assert st["awaiting_ai"] == 0 and st["learned_examples"] == 1


def test_outdated_analysis_is_refreshed_automatically(monkeypatch):
    """Comments analysed by an older version (e.g. 'Shitty work! Yuck' left as Safe 50%) are re-analysed with the
    current rules on the next sync, without the creator doing anything."""
    from app import models
    from app.database import SessionLocal

    h, _ = connect_youtube("stale@example.com", monkeypatch)
    c.post("/api/accounts/sync", headers=h)
    uid = c.get("/api/auth/me", headers=h).json()["id"]
    with SessionLocal() as db:
        cm = db.query(models.Comment).filter_by(user_id=uid).first()
        cm.text = "Shitty work! Yuck"
        cm.sentiment, cm.category, cm.severity, cm.confidence = "neutral", "safe", "none", 0.5
        cm.recommended_action, cm.flagged, cm.analysis_version = "approve", False, None
        cid = cm.id
        db.commit()
    c.post("/api/accounts/sync", headers=h)  # the refresh runs as a background task after the response
    got = next(i for i in c.get("/api/comments?page_size=100", headers=h).json()["items"] if i["id"] == cid)
    assert got["category"] != "safe" and got["recommended_action"] != "approve" and got["sentiment"] == "negative"


def test_platform_scope_limits_every_view(monkeypatch):
    """Choosing Instagram or YouTube shows only that platform's comments, posts, stats and history."""
    from app import models
    from app.database import SessionLocal

    h, _ = connect_youtube("scope@example.com", monkeypatch)
    c.post("/api/accounts/sync", headers=h)
    uid = c.get("/api/auth/me", headers=h).json()["id"]
    with SessionLocal() as db:  # add one Instagram post + comment next to the YouTube ones
        p = models.Post(user_id=uid, source="instagram", platform="instagram", external_id="ig-scope-1", title="IG post")
        db.add(p); db.flush()
        db.add(models.Comment(user_id=uid, post_id=p.id, source="instagram", platform="instagram", external_id="igc-1",
                              text="you are an idiot", author_name="x", content_hash="scope-ig-1", analyzed=True,
                              category="harassment", severity="medium", flagged=True, status="pending"))
        db.commit()
    all_ = c.get("/api/comments?limit=500", headers=h).json()["items"]
    ig = c.get("/api/comments?limit=500&scope=instagram", headers=h).json()["items"]
    yt = c.get("/api/comments?limit=500&scope=youtube", headers=h).json()["items"]
    assert {i["platform"] for i in ig} == {"instagram"} and {i["platform"] for i in yt} == {"youtube"}
    assert len(ig) + len(yt) == len(all_)
    assert {p["platform"] for p in c.get("/api/posts?scope=instagram", headers=h).json()} == {"instagram"}
    assert c.get("/api/dashboard?scope=instagram", headers=h).json()["totals"]["comments"] == 1
    assert c.get("/api/moderation/history?scope=instagram", headers=h).json()["total"] == 0


def test_disconnect_deletes_that_platforms_data_and_reset_starts_fresh(monkeypatch):
    from app import models
    from app.database import SessionLocal

    h, _ = connect_youtube("wipe@example.com", monkeypatch)
    c.post("/api/accounts/sync", headers=h)
    uid = c.get("/api/auth/me", headers=h).json()["id"]
    with SessionLocal() as db:  # an analysed Instagram post next to the YouTube one
        p = models.Post(user_id=uid, source="instagram", platform="instagram", external_id="ig-w", title="IG")
        db.add(p); db.flush()
        db.add(models.Comment(user_id=uid, post_id=p.id, source="instagram", platform="instagram", external_id="igw1",
                              text="hello", author_name="x", content_hash="wipe-ig-1", analyzed=True, status="pending"))
        db.commit()
    first = c.get("/api/comments?scope=youtube", headers=h).json()["items"][0]
    c.post("/api/moderation/actions", headers=h, json={"comment_ids": [first["id"]], "action": "approve", "confirm": True})
    assert c.get("/api/dashboard", headers=h).json()["totals"]["comments"] == 7

    r = c.delete("/api/accounts/youtube", headers=h).json()
    assert r["cleared"]["comments"] == 6 and r["cleared"]["actions"] == 1
    assert c.get("/api/comments?scope=youtube", headers=h).json()["total"] == 0
    assert c.get("/api/moderation/history", headers=h).json()["total"] == 0
    assert c.get("/api/comments?scope=instagram", headers=h).json()["total"] == 1  # the other platform is untouched

    assert c.post("/api/accounts/reset", headers=h).json()["cleared"]["comments"] == 1
    assert c.get("/api/dashboard", headers=h).json()["totals"]["comments"] == 0
    assert c.get("/api/posts", headers=h).json() == []
