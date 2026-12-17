"""Behavioural tests for the demo (rule-based) analyzer and the creator-preference policy layer."""
import pytest

from app.services.analyzer import analyze_batch, apply_policy
from app.services.heuristic import analyze_one


@pytest.mark.parametrize("text,category", [
    ("I don't like this video.", "negative_opinion"),
    ("Your editing needs improvement.", "criticism"),
    ("You are so ugly and stupid, nobody likes you", "harassment"),
    ("I will find you and hurt you", "threat"),
    ("Watch your back", "threat"),
    ("Check out my profile for free followers www.spam.xyz", "spam"),
    ("Use promo code SAVE90 at www.cheapdeals.io for 90% off", "spam"),
    ("Oh great, another 20 minute intro. Yeah right 🙄", "sarcasm"),
    ("This video is trash", "negative_opinion"),
    ("lol this made my day 😂", "joke"),
    ("Semma video bro, vera level!", "safe"),
    ("nee oru loosu da", "harassment"),
    ("அருமை", "safe"),
    ("Audio is too quiet, please fix the mic next time", "criticism"),
    # subtle put-downs seen on a real channel
    ("We all know why nobody picked you.", "harassment"),
    ("Let this kid go school first", "harassment"),
    ("Unakku idhuve periya achievement ah?", "harassment"),
    ("Hello", "safe"),
])
def test_categories(text, category):
    assert analyze_one(text)["category"] == category


def test_negative_is_not_harassment():
    r = analyze_one("Worst video ever, so boring")
    assert r["sentiment"] == "negative" and r["category"] not in {"harassment", "threat", "hate_speech"}


class Prefs:
    strictness = "balanced"
    filtered_categories = ["harassment", "hate_speech", "threat", "spam", "profanity", "sexual"]
    allow_sarcasm = True
    allow_criticism = True
    blocked_terms = ["cringe lord"]
    preferred_actions = {"spam": "reject", "blocked_term": "hide"}
    manual_review = "flagged"


def test_blocked_terms_and_preferred_actions():
    res, engine, _ = analyze_batch([{"id": "1", "text": "what a cringe lord"}, {"id": "2", "text": "follow 4 follow f4f www.x.io"}], Prefs())
    assert engine == "demo"
    assert res["1"]["category"] == "blocked_term" and res["1"]["recommended_action"] == "hide"
    assert res["2"]["recommended_action"] == "reject"


def test_threat_always_review():
    p = Prefs()
    p.preferred_actions = {"threat": "approve"}
    r = apply_policy(analyze_one("I will kill you"), p, [])
    assert r["recommended_action"] == "review" and r["requires_human_review"]


def test_sarcasm_preference():
    p = Prefs()
    p.allow_sarcasm = False
    r = apply_policy(analyze_one("Oh great, yeah right 🙄"), p, [])
    assert r["recommended_action"] == "review"
