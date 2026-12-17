"""ML pipeline: script check, real-model predictions, confident vs uncertain routing,
Gemini missing / failing -> human review, and creator confirmation still required."""
import json
import shutil
import subprocess
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.services import analyzer, ml_models
from app.services.ml_models import Band
from app.services.script_check import check

MODELS_DIR = Path(get_settings().ml_models_dir)
THRESHOLDS = Path(get_settings().ml_thresholds_path)
FAKE_KEY = "test-key-must-never-appear"


# ------------------------------------------------------------------ script support check
@pytest.mark.parametrize("text,status", [
    ("நீ எப்படி இருக்க?", "supported"),             # Tamil only
    ("Nee epdi irukka?", "supported"),              # Tanglish (Latin)
    ("How are you?", "supported"),                  # English (Latin)
    ("நீ super ah irukka", "supported"),            # Tamil + Latin mix
    ("നീ എങ്ങനെ ഇരിക്കുന്നു?", "unsupported"),      # Malayalam only
    ("तुम कैसे हो?", "unsupported"),                 # Devanagari only
    ("😂😂🔥🔥", "no_letters"),                      # emoji only: NOT unsupported
    ("123 !!! 👍", "no_letters"),                    # numbers / punctuation only
    ("நீ எப்படி ഇരിക്കുന്നു", "unsupported"),        # Tamil + Malayalam mix
])
def test_script_check(text, status):
    assert check(text).status == status


def test_script_check_counts_letters_only():
    r = check("Super!! 😂 100% ✅")
    assert r.status == "supported" and r.scripts == {"LATIN": 5}
    assert check("நீ எப்படி ഇരിക്കുന്നു").unsupported_scripts == ["MALAYALAM"]


# ------------------------------------------------------------------ real models (skipped if not trained)
@pytest.fixture(scope="module")
def real_ml():
    m = ml_models.load(str(MODELS_DIR), str(THRESHOLDS))
    if m is None:
        pytest.skip("ML model files not found in backend/ml/models (gitignored; run scripts/train_eval.py)")
    return m


@pytest.mark.parametrize("text,band", [
    ("you are a fucking idiot", "positive"),
    ("nee oru loosu da, otha", "positive"),
    ("Semma video bro, vera level!", "negative"),
    ("நீ super ah irukka", "negative"),
])
def test_real_offensive_predictions(real_ml, text, band):
    assert real_ml.predict([text])[0]["offensive_band"] == band


@pytest.mark.parametrize("text,band", [
    ("Check out my channel and subscribe!! http://bit.ly/x", "positive"),
    ("Please subscribe to my channel, I make music videos too", "positive"),
    ("Semma video bro, vera level!", "negative"),
])
def test_real_spam_predictions(real_ml, text, band):
    assert real_ml.predict([text])[0]["spam_band"] == band


def test_real_pipeline_end_to_end(real_ml, monkeypatch):
    monkeypatch.setattr(analyzer, "get_ml", lambda: real_ml)
    items = [{"id": "off", "text": "you are a fucking idiot"},
             {"id": "spam", "text": "Check out my channel and subscribe!! http://bit.ly/x"},
             {"id": "ml_ok", "text": "நீ super ah irukka"},
             {"id": "mal", "text": "നീ എങ്ങനെ ഇരിക്കുന്നു?"}]
    res, engine, _ = analyzer.analyze_batch(items)
    assert engine == "ml"
    assert res["off"]["engine"] == "ml" and res["off"]["category"] in {"harassment", "profanity"}
    assert res["spam"]["engine"] == "ml" and res["spam"]["category"] == "spam"
    assert res["ml_ok"]["engine"] == "ml" and res["ml_ok"]["recommended_action"] == "approve"
    assert res["mal"]["engine"] == "script_check" and res["mal"]["requires_human_review"]


# ------------------------------------------------------------------ routing with a fake model
class FakeML:
    """Returns fixed probabilities per text; records what it was asked."""
    offensive_band = Band(0.2, 0.8)
    spam_band = Band(0.3, 0.7)

    def __init__(self, probs: dict[str, tuple[float, float]], default=(0.05, 0.05)):
        self.probs, self.default, self.seen = probs, default, []

    def predict(self, texts):
        self.seen += texts
        out = []
        for t in texts:
            o, s = self.probs.get(t, self.default)
            out.append({"p_offensive": o, "p_spam": s,
                        "offensive_band": self.offensive_band.of(o), "spam_band": self.spam_band.of(s)})
        return out


@pytest.fixture
def fake(monkeypatch):
    def install(probs, default=(0.05, 0.05)):
        m = FakeML(probs, default)
        monkeypatch.setattr(analyzer, "get_ml", lambda: m)
        return m
    return install


def run(*texts, prefs=None):
    res, engine, warnings = analyzer.analyze_batch([{"id": str(i), "text": t} for i, t in enumerate(texts)], prefs)
    return [res[str(i)] for i in range(len(texts))], engine, warnings


def test_confident_offensive(fake):
    fake({"ugh go away": (0.95, 0.05)})
    [r], engine, _ = run("ugh go away")
    assert engine == "ml" and r["engine"] == "ml"
    assert r["category"] in {"harassment", "profanity"} and r["confidence"] == 0.95
    assert r["recommended_action"] != "approve" and r["requires_human_review"]


def test_confident_spam(fake):
    fake({"sub to me pls": (0.05, 0.9)})
    [r], _, _ = run("sub to me pls")
    assert r["engine"] == "ml" and r["category"] == "spam" and r["confidence"] == 0.9


def test_confident_clean_keeps_rules_category(fake):
    fake({"Your editing needs improvement.": (0.05, 0.05)})
    [r], _, _ = run("Your editing needs improvement.")
    assert r["engine"] == "ml" and r["category"] == "criticism"
    assert r["recommended_action"] == "approve" and r["confidence"] == 0.95


def test_rules_ml_disagreement_is_uncertain(fake):
    fake({"you are so stupid": (0.05, 0.05)})  # rules say harassment, model says clean
    [r], _, _ = run("you are so stupid")
    assert r["engine"] == "human_review" and r["requires_human_review"]


def test_threat_decided_by_rules_without_ml(fake):
    m = fake({})
    [r], _, _ = run("I will kill you")
    assert r["engine"] == "rules" and r["category"] == "threat" and r["requires_human_review"]
    assert m.seen == []


def test_unsupported_script_goes_to_human_review(fake):
    m = fake({}, default=(0.01, 0.01))
    [r], _, _ = run("नमस्ते दोस्त")
    assert r["engine"] == "script_check"
    assert r["recommended_action"] == "review" and r["requires_human_review"]
    assert m.seen == []  # models are not run on unsupported scripts


def test_emoji_only_skips_offensive_model(fake):
    fake({"😂😂🔥": (0.99, 0.05)})  # offensive model would say yes, but must be ignored
    [r], _, _ = run("😂😂🔥")
    assert r["engine"] == "ml" and r["category"] not in {"harassment", "profanity"}
    assert "ml offensive: skipped (no letters)" in r["signals"]


def test_emoji_only_spam_still_checked(fake):
    fake({"🔥🔥🔥": (0.99, 0.95)})
    [r], _, _ = run("🔥🔥🔥")
    assert r["category"] == "spam"


def test_uncertain_without_gemini_goes_to_human_review(fake):
    fake({"hmm ok": (0.5, 0.05)})
    [r], engine, warnings = run("hmm ok")
    assert engine == "ml" and r["engine"] == "human_review"
    assert r["recommended_action"] == "review" and r["requires_human_review"]
    assert "Gemini is not configured" in r["explanation"]
    assert any("need human review" in w for w in warnings)


def test_uncertain_with_failing_gemini_goes_to_human_review(fake, monkeypatch):
    fake({"hmm ok": (0.5, 0.05)})
    monkeypatch.setattr(analyzer.settings, "gemini_api_key", FAKE_KEY)

    def boom(items, context):
        raise httpx.ConnectError("network down")
    monkeypatch.setattr(analyzer, "_run_gemini", boom)
    [r], _, warnings = run("hmm ok")
    assert r["engine"] == "human_review" and r["requires_human_review"]
    assert any("Gemini request failed (ConnectError)" in w for w in warnings)
    assert FAKE_KEY not in repr(r) and FAKE_KEY not in repr(warnings)


def test_gemini_only_sees_uncertain_comments(fake, monkeypatch):
    fake({"hmm ok": (0.5, 0.05), "ugh go away": (0.95, 0.05)})
    monkeypatch.setattr(analyzer.settings, "gemini_api_key", FAKE_KEY)
    sent = []

    def gemini(items, context):
        sent.extend(items)
        return {i["id"]: {"id": i["id"], "sentiment": "neutral", "category": "safe", "severity": "none",
                          "confidence": 0.9, "explanation": "Fine.", "recommended_action": "approve",
                          "requires_human_review": False} for i in items}
    monkeypatch.setattr(analyzer, "_run_gemini", gemini)
    (unsure, confident, clean), _, _ = run("hmm ok", "ugh go away", "Nice video")
    assert [s["text"] for s in sent] == ["hmm ok"]
    assert unsure["engine"] == "gemini" and unsure["confidence"] == 0.9
    assert confident["engine"] == "ml" and clean["engine"] == "ml"


def test_gemini_missing_result_goes_to_human_review(fake, monkeypatch):
    fake({"hmm ok": (0.5, 0.05)})
    monkeypatch.setattr(analyzer.settings, "gemini_api_key", FAKE_KEY)
    monkeypatch.setattr(analyzer, "_run_gemini", lambda items, context: {})
    [r], _, _ = run("hmm ok")
    assert r["engine"] == "human_review" and "did not return a result" in r["explanation"]


class RelaxedPrefs:
    strictness = "relaxed"
    filtered_categories = ["threat"]  # spam/profanity/etc. NOT filtered -> policy would approve them
    allow_sarcasm = True
    allow_criticism = True
    blocked_terms: list = []
    preferred_actions = {"spam": "approve"}
    manual_review = "high_only"


def test_preferences_cannot_approve_human_review_cases(fake):
    fake({"hmm ok": (0.5, 0.5)})
    [r, s], _, _ = run("hmm ok", "नमस्ते", prefs=RelaxedPrefs())
    for x in (r, s):
        assert x["recommended_action"] == "review" and x["requires_human_review"]


def test_legacy_path_when_ml_unavailable(monkeypatch):
    monkeypatch.setattr(analyzer, "get_ml", lambda: None)
    [r], engine, _ = run("Semma video bro, vera level!")
    assert engine == "demo" and r["engine"] == "demo"


def test_missing_model_files_load_as_none(tmp_path):
    assert ml_models.load(str(tmp_path), str(THRESHOLDS)) is None


# ------------------------------------------------------------------ threshold distribution
def test_approved_thresholds_values_outside_models_dir():
    """The approved thresholds, kept outside the gitignored models folder."""
    th = json.loads(THRESHOLDS.read_text(encoding="utf-8"))
    assert (th["offensive"]["low"], th["offensive"]["high"]) == (0.16, 0.87)
    assert (th["spam"]["low"], th["spam"]["high"]) == (0.38, 0.58)
    assert MODELS_DIR not in THRESHOLDS.parents  # not inside the gitignored models folder


def test_approved_thresholds_are_in_a_tracked_file():
    """A fresh clone must have the approved thresholds without any gitignored file.
    Needs a git checkout (skipped in a source export or a CI job without .git)."""
    if not shutil.which("git"):
        pytest.skip("git is not installed: cannot check that thresholds.json is not gitignored")
    inside = subprocess.run(["git", "rev-parse", "--is-inside-work-tree"], cwd=THRESHOLDS.parent,
                            capture_output=True, text=True)
    if inside.returncode != 0 or inside.stdout.strip() != "true":
        pytest.skip("not a git checkout: cannot check that thresholds.json is not gitignored")
    ignored = subprocess.run(["git", "check-ignore", "-q", str(THRESHOLDS)], cwd=THRESHOLDS.parent)
    assert ignored.returncode == 1, (f"backend/ml/thresholds.json must not be gitignored "
                                     f"(git check-ignore exit code {ignored.returncode})")


def test_missing_thresholds_file_disables_ml(tmp_path):
    assert ml_models.load(str(MODELS_DIR), str(tmp_path / "missing.json")) is None


def test_real_models_match_threshold_fingerprints(real_ml):
    assert real_ml.thresholds_verified
    assert (real_ml.offensive_band.low, real_ml.offensive_band.high) == (0.16, 0.87)


def test_fingerprint_mismatch_loads_but_is_flagged(real_ml, tmp_path):
    th = json.loads(THRESHOLDS.read_text(encoding="utf-8"))
    th["model_sha256"]["spam"] = "0" * 64
    other = tmp_path / "thresholds.json"
    other.write_text(json.dumps(th), encoding="utf-8")
    m = ml_models.load(str(MODELS_DIR), str(other))
    assert m is not None and not m.thresholds_verified


# ------------------------------------------------------------------ creator confirmation
def test_ml_never_moderates_and_confirmation_still_required(fake):
    fake({}, default=(0.99, 0.99))  # ML flags everything as offensive
    c = TestClient(app)
    r = c.post("/api/auth/register", json={"name": "Ml", "email": "ml@example.com", "password": "secret123"})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert c.post("/api/sample/load", headers=h).json()["engine"] == "ml"
    items = c.get("/api/comments?limit=500", headers=h).json()["items"]
    assert items and all(i["status"] == "pending" for i in items)  # analysis changed nothing
    assert {i["engine"] for i in items} <= {"ml", "rules", "script_check", "human_review"}
    flagged = [i for i in items if i["recommended_action"] in {"hide", "reject", "review"}]
    assert flagged
    ids = [i["id"] for i in flagged[:3]]
    assert c.post("/api/moderation/actions", headers=h, json={"comment_ids": ids, "action": "hide"}).status_code == 400
    assert c.get("/api/moderation/history", headers=h).json()["total"] == 0
