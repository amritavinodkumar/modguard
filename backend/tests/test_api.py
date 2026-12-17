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


def test_sample_analysis_moderation_and_isolation():
    h = register("mod@example.com")
    r = c.post("/api/sample/load", headers=h).json()
    assert r["imported"] == 60 and r["analyzed"] == 60
    assert c.post("/api/sample/load", headers=h).json()["imported"] == 0  # de-duplicated
    q = c.get("/api/comments?queue=true", headers=h).json()
    assert q["total"] > 0
    first = q["items"][0]
    assert {"sentiment", "category", "severity", "confidence", "explanation", "recommended_action", "requires_human_review"} <= first.keys()
    assert c.post("/api/moderation/actions", headers=h, json={"comment_ids": [first["id"]], "action": "hide"}).status_code == 400  # needs confirm
    r = c.post("/api/moderation/actions", headers=h, json={"comment_ids": [first["id"]], "action": "hide", "confirm": True}).json()
    assert r["succeeded"][0]["execution"] == "local_only"
    assert c.get("/api/moderation/history", headers=h).json()["total"] == 1
    assert c.get("/api/dashboard", headers=h).json()["totals"]["comments"] == 60
    assert c.get("/api/intelligence", headers=h).json()["summary"]["repeat_authors"] >= 1
    # another user cannot see or moderate these comments
    h2 = register("other@example.com")
    assert c.get("/api/comments", headers=h2).json()["total"] == 0
    assert c.post("/api/moderation/actions", headers=h2, json={"comment_ids": [first["id"]], "action": "approve", "confirm": True}).status_code == 404
    # live mode shows no sample data
    c.put("/api/auth/mode", headers=h, json={"mode": "live"})
    assert c.get("/api/comments", headers=h).json()["total"] == 0


def test_dataset_upload_csv_and_json():
    h = register("ds@example.com")
    csv = "comment,video,user,time,label\nGreat video!,v1,u1,2026-01-01T10:00:00,clean\nYou are an idiot,v1,u2,2026-01-01T10:05:00,toxic\n,v1,u3,,\nGreat video!,v1,u1,2026-01-01T10:00:00,clean\n"
    r = c.post("/api/datasets/upload", headers=h, files={"file": ("c.csv", csv.encode(), "text/csv")})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["column_mapping"]["text"] == "comment" and d["column_mapping"]["post_id"] == "video"
    r = c.post(f"/api/datasets/{d['id']}/import", headers=h, json={"mapping": d["column_mapping"], "analyze": True}).json()
    assert r["imported_rows"] == 2 and r["duplicate_rows"] == 1 and r["skipped_rows"] == 1
    ds = c.get("/api/datasets", headers=h).json()[0]
    assert ds["status"] == "analyzed" and ds["analyzed_rows"] == 2
    j = b'{"comments": [{"text": "nice", "post_id": "p"}, {"text": "spam www.x.io check my profile"}]}'
    d2 = c.post("/api/datasets/upload", headers=h, files={"file": ("c.json", j, "application/json")}).json()
    assert c.post(f"/api/datasets/{d2['id']}/import", headers=h, json={"mapping": d2["column_mapping"]}).json()["imported_rows"] == 2
    assert c.post("/api/datasets/upload", headers=h, files={"file": ("x.exe", b"MZ", "application/octet-stream")}).status_code == 415
    assert c.post("/api/datasets/upload", headers=h, files={"file": ("bad.json", b"{oops", "application/json")}).status_code == 400


def test_bulk_remove_maps_to_platform_action():
    h = register("remove@example.com")
    c.post("/api/sample/load", headers=h)
    ids = [x["id"] for x in c.get("/api/comments?category=spam&limit=5", headers=h).json()["items"]]
    r = c.post("/api/moderation/actions", headers=h, json={"comment_ids": ids, "action": "remove", "confirm": True}).json()
    assert len(r["succeeded"]) == len(ids) and all(x["status"] == "deleted" for x in r["succeeded"])
    hist = c.get("/api/moderation/history", headers=h).json()["items"]
    assert {x["action"] for x in hist} == {"delete"}  # recorded as the concrete action taken
