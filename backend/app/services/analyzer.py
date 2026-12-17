"""
Unified comment-analysis pipeline used by BOTH dataset mode and live-account mode.

With the local ML models available (backend/ml/models), each comment goes through:
    1. rules (heuristic.py)          -> threats, hate terms and sexual content are decided here
    2. script support check          -> letters in a script other than Tamil/Latin -> human review
    3. offensive ML + spam ML         -> confident bands decide; emoji/number-only comments skip
                                         the offensive model (rules + spam only)
    4. LLM (n8n -> Gemini), uncertain band only
    5. human review if the LLM is not configured or fails
Each result records the deciding engine ("rules", "script_check", "ml", "n8n", "gemini",
"human_review") and its confidence.

Without the ML models the previous order is used unchanged:
    n8n webhook -> Gemini API -> local rule-based fallback ("demo").

Whatever engine answers, the creator's preferences are applied afterwards by `apply_policy`, so the
final recommendation always reflects the creator's settings. AI only recommends; the creator decides.
Nothing here hides, rejects or deletes a comment.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

import httpx

from ..config import get_settings
from . import heuristic, ml_models, script_check

log = logging.getLogger("modguard.analyzer")
settings = get_settings()

CATEGORIES = ["safe", "criticism", "negative_opinion", "sarcasm", "joke", "spam", "profanity",
              "harassment", "hate_speech", "threat", "sexual", "blocked_term"]
HARMFUL = {"harassment", "hate_speech", "threat", "sexual", "profanity", "blocked_term"}
SEVERITIES = ["none", "low", "medium", "high", "critical"]
ACTIONS = ["approve", "review", "hide", "reject"]
SENTIMENTS = ["positive", "neutral", "negative"]

GEMINI_PROMPT = """You are a content-moderation analyst for a social media creator (Instagram / YouTube).
Classify each comment. Rules:
- Do NOT mark a comment as harassment just because it is negative. "I don't like this video" = negative_opinion.
- Specific feedback on the content ("your editing needs improvement") = criticism (constructive), not harassment.
- harassment = personal attacks, insults, or targeted abuse aimed at a person.
- threat = threats of violence or harm; severity critical; always requires human review.
- Distinguish sarcasm, jokes/banter, spam (links, self-promotion, scams), profanity without a target, hate_speech, sexual.
- Comments may be English, Tamil (script) or Tanglish (Tamil in Latin script). Interpret slang in context.
- If unsure, lower the confidence and set requires_human_review true.
Creator context: {context}
Return JSON only, one result per input comment, with the same "id".
Comments:
{comments}"""

GEMINI_SCHEMA = {
    "type": "ARRAY",
    "items": {
        "type": "OBJECT",
        "properties": {
            "id": {"type": "STRING"},
            "sentiment": {"type": "STRING", "enum": SENTIMENTS},
            "category": {"type": "STRING", "enum": CATEGORIES[:-1]},
            "severity": {"type": "STRING", "enum": SEVERITIES},
            "confidence": {"type": "NUMBER"},
            "explanation": {"type": "STRING"},
            "recommended_action": {"type": "STRING", "enum": ACTIONS},
            "requires_human_review": {"type": "BOOLEAN"},
            "language": {"type": "STRING"},
        },
        "required": ["id", "sentiment", "category", "severity", "confidence", "explanation",
                     "recommended_action", "requires_human_review"],
    },
}


def _clean(result: dict) -> dict:
    """Coerce any engine's output into the canonical schema."""
    out = dict(result)
    out["sentiment"] = out.get("sentiment") if out.get("sentiment") in SENTIMENTS else "neutral"
    out["category"] = out.get("category") if out.get("category") in CATEGORIES else "safe"
    out["severity"] = out.get("severity") if out.get("severity") in SEVERITIES else "none"
    out["recommended_action"] = out.get("recommended_action") if out.get("recommended_action") in ACTIONS else "review"
    try:
        out["confidence"] = max(0.0, min(1.0, float(out.get("confidence", 0.5))))
    except (TypeError, ValueError):
        out["confidence"] = 0.5
    out["explanation"] = str(out.get("explanation") or "")[:1000]
    out["requires_human_review"] = bool(out.get("requires_human_review"))
    out.setdefault("signals", [])
    return out


# ------------------------------------------------------------------ engines
def _run_heuristic(items: list[dict], blocked_terms: list[str]) -> dict[str, dict]:
    return {it["id"]: heuristic.analyze_one(it["text"], blocked_terms) for it in items}


def _run_gemini(items: list[dict], context: str) -> dict[str, dict]:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.gemini_model}:generateContent"
    results: dict[str, dict] = {}
    size = max(1, settings.analysis_batch_size)
    with httpx.Client(timeout=60) as client:
        for i in range(0, len(items), size):
            batch = items[i:i + size]
            payload = {
                "contents": [{"role": "user", "parts": [{"text": GEMINI_PROMPT.format(
                    context=context,
                    comments=json.dumps([{"id": b["id"], "text": b["text"]} for b in batch], ensure_ascii=False))}]}],
                "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json",
                                     "responseSchema": GEMINI_SCHEMA},
            }
            r = client.post(url, json=payload, headers={"x-goog-api-key": settings.gemini_api_key})
            r.raise_for_status()
            text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
            for row in json.loads(text):
                results[str(row.get("id"))] = row
    return results


def _run_n8n(items: list[dict], context: str) -> dict[str, dict]:
    headers = {"Content-Type": "application/json"}
    if settings.n8n_webhook_secret:
        headers["X-Modguard-Secret"] = settings.n8n_webhook_secret
    with httpx.Client(timeout=settings.n8n_timeout_seconds) as client:
        r = client.post(settings.n8n_webhook_url, headers=headers,
                        json={"comments": items, "creator_context": context, "schema_version": 1})
        r.raise_for_status()
        data = r.json()
    rows = data.get("results", data) if isinstance(data, dict) else data
    if not isinstance(rows, list):
        raise ValueError("n8n returned an unexpected payload")
    return {str(row.get("id") or row.get("comment_id")): row for row in rows}


def get_ml() -> ml_models.MLModels | None:
    """The loaded ML models, or None when disabled or not available."""
    if not settings.ml_enabled:
        return None
    return ml_models.load(settings.ml_models_dir, settings.ml_thresholds_path)


def engine_status() -> dict:
    ml = get_ml()
    return {
        "n8n": bool(settings.n8n_webhook_url),
        "gemini": bool(settings.gemini_api_key),
        "ml": ml is not None,
        "ml_thresholds_verified": bool(ml and ml.thresholds_verified),
        # "active" = the LLM / fallback engine, as before (shown on the Settings page).
        "active": "n8n" if settings.n8n_webhook_url else "gemini" if settings.gemini_api_key else "demo",
    }


def _run_llm(items: list[dict], context: str, warnings: list[str], fallback: str) -> tuple[dict[str, dict], str | None]:
    """n8n, then Gemini. Returns ({id: raw}, engine) or ({}, None). Never logs secrets."""
    if settings.n8n_webhook_url:
        try:
            return _run_n8n(items, context), "n8n"
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"n8n unavailable ({type(exc).__name__}); falling back.")
            log.warning("n8n failed: %s", type(exc).__name__)
    if settings.gemini_api_key:
        try:
            return _run_gemini(items, context), "gemini"
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"Gemini request failed ({type(exc).__name__}); {fallback}.")
            log.warning("gemini failed: %s", type(exc).__name__)
    return {}, None


# ------------------------------------------------------------------ policy
def preference_context(prefs) -> str:
    if prefs is None:
        return "default settings"
    return (f"strictness={prefs.strictness}; sarcasm allowed={prefs.allow_sarcasm}; "
            f"criticism allowed={prefs.allow_criticism}; categories to filter={', '.join(prefs.filtered_categories or [])}")


def apply_policy(result: dict, prefs, blocked_hits: list[str]) -> dict:
    """Turn a raw classification into a creator-specific recommendation."""
    r = dict(result)
    cat, sev = r["category"], r["severity"]
    notes: list[str] = []
    strictness = getattr(prefs, "strictness", "balanced") if prefs else "balanced"
    filtered = set(getattr(prefs, "filtered_categories", None) or HARMFUL | {"spam"})
    preferred = getattr(prefs, "preferred_actions", None) or {}
    manual = getattr(prefs, "manual_review", "flagged") if prefs else "flagged"

    if blocked_hits and cat not in {"threat", "hate_speech"}:
        r.update(category="blocked_term", severity="medium" if SEVERITIES.index(sev) < 2 else sev,
                 recommended_action=preferred.get("blocked_term", "hide"))
        notes.append(f"Matches your blocked terms: {', '.join(blocked_hits)}.")
        cat = "blocked_term"

    # Strictness tunes severity for borderline content
    if strictness == "strict" and cat in {"profanity", "sarcasm", "negative_opinion"} and sev in {"none", "low"}:
        r["severity"] = "low" if sev == "none" else "medium"
        if cat == "profanity":
            r["recommended_action"] = "hide"
        notes.append("Strict mode raised severity.")
    elif strictness == "relaxed" and cat in {"profanity", "spam"} and sev == "low" and r["confidence"] < 0.75:
        r["recommended_action"] = "approve"
        notes.append("Relaxed mode: low-confidence, low-severity item allowed.")

    if cat == "sarcasm" and prefs is not None and not prefs.allow_sarcasm:
        r["recommended_action"] = "review"
        notes.append("You chose not to allow sarcasm, so it is queued for review.")
    if cat == "criticism" and prefs is not None and not prefs.allow_criticism:
        r["recommended_action"] = "review"
        notes.append("You chose to review criticism manually.")

    if (cat in filtered or cat == "blocked_term") and cat in preferred and cat != "threat":
        r["recommended_action"] = preferred[cat]
    if cat in HARMFUL | {"spam"} and cat not in filtered and cat not in {"threat", "blocked_term"}:
        r["recommended_action"] = "approve" if cat != "hate_speech" else "review"
        notes.append("This category is not in your filter list.")

    # Safety floors that preferences cannot lower
    if cat == "threat":
        r["recommended_action"] = "review"
        r["requires_human_review"] = True
    if r["confidence"] < 0.55 and cat not in {"safe", "criticism", "negative_opinion", "joke"}:
        r["requires_human_review"] = True
        notes.append("Low confidence — human review advised.")

    if manual == "flagged":
        r["requires_human_review"] = r["requires_human_review"] or r["recommended_action"] in {"review", "hide", "reject"}
    elif manual == "high_only":
        r["requires_human_review"] = r["severity"] in {"high", "critical"} or r["recommended_action"] == "review"

    r["flagged"] = r["recommended_action"] != "approve" or r["category"] in HARMFUL | {"spam"}
    if notes:
        r["explanation"] = (r["explanation"] + " " + " ".join(notes)).strip()
    return r


def _finish(base: dict, used: str, loc: dict, prefs, force_review: bool = False) -> dict:
    """Apply creator preferences, then stamp the deciding engine."""
    base["language"] = base.get("language") or loc["language"]
    if used != "demo":
        base["signals"] = list(base.get("signals") or []) + [f"engine: {used}"]
    final = apply_policy(base, prefs, loc["blocked_terms_matched"])
    if force_review:  # preferences may not turn a human-review case into an approval
        final["recommended_action"] = "review"
        final["requires_human_review"] = True
        final["flagged"] = True
    final["engine"] = used
    final["analyzed_at"] = datetime.now(timezone.utc).replace(tzinfo=None)
    return final


def analyze_batch(items: list[dict], prefs=None) -> tuple[dict[str, dict], str, list[str]]:
    """items: [{"id": str, "text": str}] -> ({id: result}, engine_used, warnings)"""
    ml = get_ml()
    if ml is None:
        return _analyze_legacy(items, prefs)
    return _analyze_with_ml(items, prefs, ml)


def _analyze_legacy(items: list[dict], prefs) -> tuple[dict[str, dict], str, list[str]]:
    """Previous pipeline (no local ML): n8n -> Gemini -> rule-based demo analyzer."""
    warnings: list[str] = []
    blocked = list(getattr(prefs, "blocked_terms", None) or [])
    local = _run_heuristic(items, blocked)  # always computed: provides blocked-term hits + fallback
    raw, engine = _run_llm(items, preference_context(prefs), warnings, "used demo analyzer")
    engine = engine or "demo"
    out: dict[str, dict] = {}
    for it in items:
        loc = local[it["id"]]
        got = raw.get(it["id"])
        out[it["id"]] = _finish(_clean(got) if got else _clean(loc), engine if got else "demo", loc, prefs)
    return out, engine, warnings


# ------------------------------------------------------------------ ML pipeline
RULE_DECIDES = {"threat", "hate_speech", "sexual"}  # rules are specific here; the ML models are not
RULES_OFFENSIVE = {"harassment", "profanity"}
BENIGN = {"safe", "criticism", "negative_opinion", "sarcasm", "joke"}


def _p(pred: dict, key: str) -> str:
    return f"{pred[f'p_{key}']:.2f} ({pred[f'{key}_band']})"


def _ml_decide(text: str, loc: dict, sc: script_check.ScriptCheck, pred: dict) -> tuple[dict | None, list[str]]:
    """Return (result, []) when the ML models decide, or (None, reasons) when the comment is uncertain."""
    p_off, p_spam = pred["p_offensive"], pred["p_spam"]
    off_band = pred["offensive_band"] if sc.status == "supported" else None  # None = not run (no letters)
    spam_band = pred["spam_band"]
    signals = list(loc["signals"]) + [f"script: {sc.describe()}", f"ml spam p={_p(pred, 'spam')}"]
    signals.append(f"ml offensive p={_p(pred, 'offensive')}" if off_band else "ml offensive: skipped (no letters)")

    if off_band == "positive":
        if loc["category"] in RULES_OFFENSIVE:  # rules add the more specific category / severity
            base = {**loc, "confidence": max(loc["confidence"], p_off)}
        else:
            targeted = heuristic.is_targeted(text)
            base = {**loc, "category": "harassment" if targeted else "profanity", "severity": "medium",
                    "sentiment": "negative", "confidence": p_off, "recommended_action": "review",
                    "explanation": "The offensive-language model rates this comment as offensive"
                                   + (" and it is aimed at a person." if targeted else ".")}
        base["explanation"] += f" Offensive-model probability {p_off:.2f}."
        return _clean({**base, "signals": signals}), []

    if spam_band == "positive":
        base = {**loc, "category": "spam", "severity": "low", "confidence": p_spam, "recommended_action": "hide",
                "explanation": (loc["explanation"] if loc["category"] == "spam" else "Looks like spam.")
                + f" Spam-model probability {p_spam:.2f}."}
        return _clean({**base, "signals": signals}), []

    reasons = []
    if off_band == "uncertain":
        reasons.append(f"the offensive-language model is unsure (p={p_off:.2f})")
    if spam_band == "uncertain":
        reasons.append(f"the spam model is unsure (p={p_spam:.2f})")
    if loc["category"] in RULES_OFFENSIVE and off_band != "uncertain":
        reasons.append(f"the rules flagged {loc['category']} but the offensive-language model did not")
    if loc["category"] == "spam" and spam_band == "negative":
        reasons.append("the rules flagged spam but the spam model did not")
    if reasons:
        return None, reasons

    # Both models confidently negative and the rules agree: keep the rules' finer category.
    conf = min(1 - p_spam, 1 - p_off) if off_band else 1 - p_spam
    models_txt = (f"not offensive (p={p_off:.2f}), " if off_band else "") + f"not spam (p={p_spam:.2f})"
    base = {**loc, "confidence": round(conf, 2),
            "explanation": f"{loc['explanation']} ML models: {models_txt}.".strip()}
    return _clean({**base, "signals": signals}), []


def _analyze_with_ml(items: list[dict], prefs, ml: ml_models.MLModels) -> tuple[dict[str, dict], str, list[str]]:
    warnings: list[str] = []
    blocked = list(getattr(prefs, "blocked_terms", None) or [])
    local = _run_heuristic(items, blocked)
    out: dict[str, dict] = {}
    pending: list[tuple[dict, dict, script_check.ScriptCheck, dict | None, list[str]]] = []

    to_model = []
    for it in items:
        loc, sc = local[it["id"]], script_check.check(it["text"])
        if loc["category"] in RULE_DECIDES:
            out[it["id"]] = _finish(_clean(loc), "rules", loc, prefs)
        elif sc.status == "unsupported":
            scripts = ", ".join(s.title() for s in sc.unsupported_scripts)
            base = _clean({**loc, "recommended_action": "review", "requires_human_review": True,
                           "explanation": f"Contains {scripts} script, which ModGuard's models do not support. "
                                          "Please review it yourself.",
                           "signals": list(loc["signals"]) + [f"script: {sc.describe()} (unsupported)"]})
            out[it["id"]] = _finish(base, "script_check", loc, prefs, force_review=True)
        else:
            to_model.append((it, loc, sc))

    preds = ml.predict([it["text"] for it, _, _ in to_model]) if to_model else []
    for (it, loc, sc), pred in zip(to_model, preds):
        result, reasons = _ml_decide(it["text"], loc, sc, pred)
        if result is not None:
            out[it["id"]] = _finish(result, "ml", loc, prefs)
        else:
            pending.append((it, loc, sc, pred, reasons))

    if pending:
        raw, llm = _run_llm([{"id": it["id"], "text": it["text"]} for it, *_ in pending],
                            preference_context(prefs), warnings, "uncertain comments sent to human review")
        unresolved = 0
        for it, loc, sc, pred, reasons in pending:
            got = raw.get(it["id"])
            if got:
                base = _clean(got)
                base["signals"] = list(base.get("signals") or []) + [f"ml uncertain: {'; '.join(reasons)}"]
                out[it["id"]] = _finish(base, llm, loc, prefs)
                continue
            unresolved += 1
            why = "Gemini is not configured" if not (settings.gemini_api_key or settings.n8n_webhook_url) \
                else "Gemini did not return a result"
            ran_off = sc.status == "supported"
            probs = [pred["p_spam"]] + ([pred["p_offensive"]] if ran_off else [])
            signals = list(loc["signals"]) + [f"script: {sc.describe()}", f"ml spam p={_p(pred, 'spam')}"]
            if ran_off:
                signals.append(f"ml offensive p={_p(pred, 'offensive')}")
            base = _clean({**loc, "recommended_action": "review", "requires_human_review": True,
                           "confidence": round(min(max(p, 1 - p) for p in probs), 2),
                           "explanation": f"Needs your review: {'; '.join(reasons)}, and {why}.",
                           "signals": signals})
            out[it["id"]] = _finish(base, "human_review", loc, prefs, force_review=True)
        if unresolved and not (settings.gemini_api_key or settings.n8n_webhook_url):
            warnings.append(f"{unresolved} uncertain comment(s) need human review: Gemini is not configured.")
    return out, "ml", warnings
