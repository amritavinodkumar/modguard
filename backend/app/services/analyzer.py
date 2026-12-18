"""
Comment-analysis pipeline for comments fetched from connected accounts (and the quick text test).

Engine order:  n8n webhook (if configured) -> Gemini API (if key configured) -> local rule-based fallback.
Whatever engine answers, the creator's preferences are applied afterwards by `apply_policy`, so the
final recommendation always reflects the creator's settings. AI only recommends; the creator decides.
"""
from __future__ import annotations

import json
import logging
import threading
import time
from datetime import datetime, timezone

import httpx

from ..config import get_settings
from . import heuristic

log = logging.getLogger("modguard.analyzer")
settings = get_settings()

CATEGORIES = ["safe", "criticism", "negative_opinion", "sarcasm", "joke", "spam", "profanity",
              "harassment", "hate_speech", "threat", "sexual", "blocked_term"]
# Raise this whenever the rules or the AI prompt change: comments still waiting for a decision that were
# analysed by an older version are then re-analysed automatically, so improvements reach existing comments.
ANALYSIS_VERSION = 5

HARMFUL = {"harassment", "hate_speech", "threat", "sexual", "profanity", "blocked_term"}
SEVERITIES = ["none", "low", "medium", "high", "critical"]
ACTIONS = ["approve", "review", "hide", "reject"]
SENTIMENTS = ["positive", "neutral", "negative"]

GEMINI_PROMPT = """You are an experienced, fair content-moderation analyst for a social media creator (Instagram / YouTube).
For EACH comment, think about (1) who it is aimed at: the creator as a person, or the content; (2) what the writer
most likely means, not just the literal words; (3) how it would feel to the person reading it. Then classify it.

Categories (pick the single best one):
- safe: supportive, neutral, questions, requests, friendly banter.
- criticism: specific feedback about the content ("the audio is too quiet", "intro is too long"). Stays visible.
- negative_opinion: dislike without attacking anyone ("not for me", "boring video"). Stays visible.
- sarcasm: mocking irony about the content, where the literal words are positive but the meaning is negative
  ("Wow, another 20 minute intro. Great." / "Oh perfect, the mic is broken again." / "10/10 would waste my time again").
- joke: humour or playful teasing with no real put-down ("Bro said 5 minutes and talked for 20 😂", "I'm dead 😂").
- harassment: anything that demeans, belittles or targets the PERSON, INCLUDING when it uses polite or plain English
  and no swear words. Treat these as harassment:
  * indirect put-downs and insinuations: "This is exactly why you have no friends", "We all know why nobody picked you",
    "Who let you near a camera?", "Why do you even bother?", "Not everyone is meant to be a creator, sweetie",
    "Must be nice to get famous without any talent", "Cute that you think anyone cares", "You peaked in 2019".
  * comparisons, sarcastic congratulations and appearance jabs: "Even a beginner plays better than you",
    "Congratulations on being the worst player", "It's okay, talent isn't for everyone", "Look at your face",
    "Buy a mirror", "You play like a bot". (But "That was a close match" and "Congrats on the win!" are safe.)
  * backhanded compliments that sting through gender, age, looks or low expectations: "Pretty good for a girl",
    "You'd be pretty if you smiled more", "So brave to post this with that voice".
  * veiled appearance or intelligence insults: "I'm not saying you're ugly, but the filter is working overtime".
  * shaming: "Your parents must be so disappointed", "You should be ashamed".
  * mockery framed as a joke: "lol", "jk", "no offence" or 😂 do NOT cancel an insult ("You're so ugly lol jk" is harassment).
  * mocking rhetorical questions in Tamil/Tanglish: "Unakku idhuve periya achievement ah?" (is this a big achievement for you?).
- threat: threats of violence or harm, including veiled ones ("watch your back", "I know where you live"). Severity critical.
- hate_speech: attacks on a protected group (race, religion, caste, gender, sexuality, disability, nationality).
- sexual: unsolicited sexual remarks. spam: links, self-promotion, scams, giveaways. profanity: swearing with no target.

Severity guide:
- Telling someone they are unwanted or should disappear ("No one would miss you", "The world would be better without
  you", "Do everyone a favour and delete your account") = harassment, severity HIGH, requires_human_review true.
  These can be linked to self-harm; never treat them as mild.
- Indirect put-downs and shaming = medium. Backhanded compliments and light belittling = low. Always set
  requires_human_review true for indirect cases: they depend on context the creator knows best.

Do NOT over-flag:
- Negative is not harmful. Honest dislike or criticism of the content is never harassment.
- Slang praise is positive: "you killed it", "crazy talented", "who let you cook this hard 🔥", "imagine being this
  talented 😍", "I'm dead 😂", "this is sick". "Don't ever delete your account, we love you!" is safe.
- Teasing between fans with no put-down is a joke, not harassment.
- Short neutral replies ("Hello", "First", one emoji) are safe.

Other rules:
- Comments may be English, Tamil (script) or Tanglish (Tamil in Latin script). Interpret slang in context.
- Use the post title (when given) to understand sarcasm and references.
- confidence is how sure you are (0-1). If the meaning is genuinely ambiguous, lower it and set requires_human_review true.
- explanation: one or two plain sentences saying what the comment means and why it got this label. For sarcasm and
  indirect harm, state the real meaning (e.g. "Sarcastic: complains the intro is too long").
- recommended_action: approve (keep visible), review (creator should look), hide (reversible), reject (remove).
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


class GeminiError(Exception):
    """A Gemini API failure with a human-readable hint (never contains the API key)."""


FALLBACK_MODEL = "gemini-flash-latest"  # Google's always-current Flash alias
# A moderation tool must be able to read abusive text, so Gemini's own content filters are relaxed
# for classification. The model only labels comments; it never generates harmful content.
SAFETY_OFF = [{"category": c, "threshold": "BLOCK_NONE"} for c in (
    "HARM_CATEGORY_HARASSMENT", "HARM_CATEGORY_HATE_SPEECH",
    "HARM_CATEGORY_SEXUALLY_EXPLICIT", "HARM_CATEGORY_DANGEROUS_CONTENT")]


def _gemini_hint(code: int, status: str, message: str, model: str) -> str:
    m = (message or "").lower()
    if code == 400 and ("api key" in m or status == "INVALID_ARGUMENT" and "key" in m):
        return "API key not valid. Copy it again from Google AI Studio into GEMINI_API_KEY (no spaces or quotes)."
    if code == 403:
        return f"Key not allowed to use the Gemini API ({message}). Create the key in Google AI Studio, or enable the Generative Language API for its project."
    if code == 404:
        return f"Model '{model}' not found. Set GEMINI_MODEL in backend/.env to a current model, e.g. {FALLBACK_MODEL}."
    if code == 429:
        return "Gemini rate limit reached."
    if code >= 500:
        return f"Gemini service error {code}. Try again shortly."
    return f"HTTP {code} {status}: {message}"


class RateLimited(GeminiError):
    """Google refused because of the per-minute or per-day free-tier limit."""
    def __init__(self, daily: bool, wait: float):
        self.daily, self.wait = daily, wait
        super().__init__("Gemini's free daily quota is used up" if daily else "Gemini's free per-minute limit was reached")


def _rate_limit_info(err: dict) -> tuple[bool, float]:
    """(is the daily quota used up, seconds Google asks us to wait) from a 429 error body."""
    daily, wait = False, 60.0
    for d in err.get("details") or []:
        for v in d.get("violations") or []:
            if "perday" in str(v.get("quotaId", "")).lower():
                daily = True
        delay = d.get("retryDelay")
        if isinstance(delay, str) and delay.endswith("s"):
            try:
                wait = max(5.0, float(delay[:-1]))
            except ValueError:
                pass
    if "per day" in str(err.get("message", "")).lower():
        daily = True
    return daily, (3600.0 if daily else wait)


# Pacing shared by every request from this server, so bursts never exceed the free tier's per-minute limit.
_gate = threading.Lock()
_last_call = [0.0]
_pause = {"until": 0.0, "daily": False}


def _wait_turn() -> None:
    if time.time() < _pause["until"]:
        raise RateLimited(_pause["daily"], _pause["until"] - time.time())
    with _gate:
        gap = 60.0 / max(1, settings.gemini_requests_per_minute)
        delay = _last_call[0] + gap - time.monotonic()
        if delay > 0:
            time.sleep(delay)
        _last_call[0] = time.monotonic()


def gemini_paused() -> bool:
    return time.time() < _pause["until"]


def _gemini_call(client: httpx.Client, model: str, payload: dict) -> str:
    _wait_turn()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    r = client.post(url, json=payload, headers={"x-goog-api-key": settings.gemini_api_key})
    if r.status_code >= 400:
        try:
            err = r.json().get("error", {})
        except ValueError:
            err = {}
        if r.status_code == 429:
            daily, wait = _rate_limit_info(err)
            raise RateLimited(daily, wait)
        raise GeminiError(_gemini_hint(r.status_code, err.get("status", ""), err.get("message", r.text[:200]), model)) \
            if r.status_code != 404 else GeminiError("404")
    data = r.json()
    cands = data.get("candidates") or []
    if not cands or not cands[0].get("content", {}).get("parts"):
        reason = (cands[0].get("finishReason") if cands else None) or data.get("promptFeedback", {}).get("blockReason") or "empty response"
        raise GeminiError(f"Gemini returned no result ({reason}).")
    return cands[0]["content"]["parts"][0]["text"]


GEMINI_TIMEOUT = 120      # seconds per request; a thinking model can take a while on a full batch
GEMINI_MAX_BATCH = 10     # small batches answer faster and a failure costs fewer comments
TRANSIENT = (httpx.TimeoutException, httpx.TransportError)
# When the configured model's free daily quota is used up, this lighter model (which has its own quota) is tried.
QUOTA_FALLBACK_MODEL = "gemini-flash-lite-latest"


def _gemini_payload(batch: list[dict], context: str, thinking: bool) -> dict:
    gen = {"temperature": 0.1, "responseMimeType": "application/json", "responseSchema": GEMINI_SCHEMA}
    if thinking:
        # Enough reasoning to read sarcasm and indirect put-downs, without the long waits that caused timeouts
        gen["thinkingConfig"] = {"thinkingBudget": 1024}
    return {
        "contents": [{"role": "user", "parts": [{"text": GEMINI_PROMPT.format(
            context=context,
            comments=json.dumps([{"id": b["id"], "text": b["text"], **({"post": b["post"]} if b.get("post") else {})}
                                 for b in batch], ensure_ascii=False))}]}],
        "safetySettings": SAFETY_OFF,
        "generationConfig": gen,
    }


class _Model:
    """The model name shared by all batches; switches once to the fallback alias if the configured one is gone."""
    def __init__(self):
        self.name = settings.gemini_model or FALLBACK_MODEL
        self.thinking = True
        self.tried_lite = False


def _gemini_batch(client: httpx.Client, model: _Model, batch: list[dict], context: str, depth: int = 0) -> dict[str, dict]:
    """Classify one batch. Slow or flaky requests are retried, splitting the batch in half so one stubborn
    request never costs more than a few comments."""
    try:
        try:
            text = _gemini_call(client, model.name, _gemini_payload(batch, context, model.thinking))
        except GeminiError as e:
            msg = str(e)
            if msg == "404" and model.name != FALLBACK_MODEL:
                log.warning("Gemini model %s not found; using %s. Set GEMINI_MODEL to silence this.", model.name, FALLBACK_MODEL)
                model.name = FALLBACK_MODEL
                text = _gemini_call(client, model.name, _gemini_payload(batch, context, model.thinking))
            elif msg == "404":
                raise GeminiError(_gemini_hint(404, "NOT_FOUND", "", model.name))
            elif isinstance(e, RateLimited) and e.daily and model.name != QUOTA_FALLBACK_MODEL and not model.tried_lite:
                # the daily quota is per model: carry on with the lighter model's separate quota
                model.tried_lite = True
                log.warning("Gemini daily quota used up for %s; trying %s", model.name, QUOTA_FALLBACK_MODEL)
                model.name = QUOTA_FALLBACK_MODEL
                try:
                    text = _gemini_call(client, model.name, _gemini_payload(batch, context, model.thinking))
                except GeminiError as e2:
                    if str(e2) == "404":
                        raise RateLimited(True, 3600) from None
                    raise
            elif model.thinking and "thinking" in msg.lower():
                model.thinking = False  # model without a thinking budget setting
                text = _gemini_call(client, model.name, _gemini_payload(batch, context, False))
            else:
                raise
        rows = json.loads(text)
        out = {str(r.get("id")): r for r in rows if isinstance(r, dict)}
        missing = [b for b in batch if b["id"] not in out]
        if missing and len(missing) < len(batch) and depth < 3:  # model skipped a few: ask again for just those
            out.update(_gemini_batch(client, model, missing, context, depth + 1))
        return out
    except RateLimited as e:
        # Never retry into a limit (splitting would only send more requests): pause the AI and let the
        # background job re-check these comments once the limit has reset.
        _pause["until"], _pause["daily"] = time.time() + e.wait, e.daily
        raise
    except (*TRANSIENT, json.JSONDecodeError, GeminiError) as e:
        retryable = isinstance(e, (TRANSIENT, json.JSONDecodeError)) or any(
            k in str(e) for k in ("service error", "MAX_TOKENS", "empty response", "malformed"))
        if not retryable or depth >= 3:
            raise
        if len(batch) > 1:
            mid = len(batch) // 2
            return {**_gemini_batch(client, model, batch[:mid], context, depth + 1),
                    **_gemini_batch(client, model, batch[mid:], context, depth + 1)}
        return _gemini_batch(client, model, batch, context, depth + 1)


def _run_gemini(items: list[dict], context: str) -> tuple[dict[str, dict], list[str]]:
    """Returns (results by id, error messages). Each batch succeeds or fails on its own, so a single slow
    request no longer sends every comment to the rule-based fallback."""
    size = max(1, min(settings.analysis_batch_size, GEMINI_MAX_BATCH))
    batches = [items[i:i + size] for i in range(0, len(items), size)]
    model = _Model()
    results: dict[str, dict] = {}
    errors: list[str] = []

    # Batches go one after another, paced by _wait_turn, so a big backlog never trips the per-minute limit.
    with httpx.Client(timeout=httpx.Timeout(GEMINI_TIMEOUT, connect=15)) as client:
        for batch in batches:
            if gemini_paused():  # limit reached: the rest use the rules now and are retried automatically later
                errors.append(str(RateLimited(_pause["daily"], 0)))
                break
            try:
                results.update(_gemini_batch(client, model, batch, context))
            except Exception as exc:  # noqa: BLE001
                reason = str(exc) if isinstance(exc, GeminiError) else f"{type(exc).__name__}: {exc}"[:200]
                errors.append(reason)
                log.warning("gemini batch failed: %s", reason)
    stamp = datetime.now(timezone.utc).isoformat()
    if results:
        GEMINI_HEALTH["last_ok"] = stamp
    if errors:
        GEMINI_HEALTH["last_error"], GEMINI_HEALTH["last_error_at"] = errors[0][:200], stamp
    return results, errors


# What the last Gemini calls did, shown in Settings so problems are visible without reading server logs.
GEMINI_HEALTH: dict = {"last_ok": None, "last_error": None, "last_error_at": None}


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


def engine_status() -> dict:
    return {
        "n8n": bool(settings.n8n_webhook_url),
        "gemini": bool(settings.gemini_api_key),
        "active": "n8n" if settings.n8n_webhook_url else "gemini" if settings.gemini_api_key else "demo",
        "gemini_last_ok": GEMINI_HEALTH["last_ok"],
        "gemini_last_error": GEMINI_HEALTH["last_error"],
        "gemini_last_error_at": GEMINI_HEALTH["last_error_at"],
        "gemini_paused_until": datetime.fromtimestamp(_pause["until"], timezone.utc).isoformat() if gemini_paused() else None,
        "gemini_pause_daily": _pause["daily"] if gemini_paused() else False,
    }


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


def examples_context(examples: list[dict] | None) -> str:
    """The creator's own past corrections, so the model follows their standards (few-shot examples)."""
    if not examples:
        return ""
    lines = [f'- {json.dumps(e["text"][:160], ensure_ascii=False)} -> the AI suggested {e["ai"]}, the creator chose {e["creator"]}'
             for e in examples]
    return ("\nThis creator's earlier decisions that differed from the AI. Treat similar comments the same way "
            "(they are examples of the creator's standards, not comments to classify):\n" + "\n".join(lines))


# A model can miss what a fixed rule catches (and vice versa). When the rules see serious harm that the model
# called harmless, the comment is not relabelled, but it is sent to the creator for a look.
SERIOUS = {"threat", "hate_speech", "harassment", "spam"}


def _second_opinion(base: dict, loc: dict) -> dict:
    if base["category"] in HARMFUL | {"spam"} or loc["category"] not in SERIOUS:
        return base
    if SEVERITIES.index(loc["severity"]) < SEVERITIES.index("medium"):
        return base
    out = dict(base)
    out["requires_human_review"] = True
    if out["recommended_action"] == "approve":
        out["recommended_action"] = "review"
    out["explanation"] = (out["explanation"] + f" The built-in rules disagree and see possible "
                          f"{loc['category'].replace('_', ' ')}, so please check it.").strip()
    out["signals"] = list(out.get("signals") or []) + [f"rules: {loc['category']}"]
    return out


def analyze_batch(items: list[dict], prefs=None, examples: list[dict] | None = None
                  ) -> tuple[dict[str, dict], str, list[str]]:
    """items: [{"id": str, "text": str}] -> ({id: result}, engine_used, warnings)"""
    warnings: list[str] = []
    blocked = list(getattr(prefs, "blocked_terms", None) or [])
    context = preference_context(prefs) + examples_context(examples)
    local = _run_heuristic(items, blocked)  # always computed: provides blocked-term hits + fallback
    raw: dict[str, dict] = {}
    engine = "demo"

    if settings.n8n_webhook_url:
        try:
            raw = _run_n8n(items, context)
            engine = "n8n"
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"n8n unavailable ({type(exc).__name__}); falling back.")
            log.warning("n8n failed: %s", exc)
    if not raw and settings.gemini_api_key:
        raw, errors = _run_gemini(items, context)
        if raw:
            engine = "gemini"
        if errors:
            missed = sum(1 for it in items if it["id"] not in raw)
            warnings.append(f"Gemini could not analyse {missed} of {len(items)} comment(s) ({errors[0].rstrip('.')}). "
                            "Built-in rules were used for those for now; MODGUARD retries them with Gemini automatically in the background.")

    out: dict[str, dict] = {}
    for it in items:
        loc = local[it["id"]]
        got = raw.get(it["id"])
        base = _clean(got) if got else _clean(loc)
        used = engine if got else "demo"
        base["language"] = base.get("language") or loc["language"]
        if used != "demo":
            base["signals"] = list(base.get("signals") or []) + [f"engine: {used}"]
            base = _second_opinion(base, loc)
        final = apply_policy(base, prefs, loc["blocked_terms_matched"])
        final["engine"] = used
        final["analyzed_at"] = datetime.now(timezone.utc).replace(tzinfo=None)
        out[it["id"]] = final
    return out, engine, warnings
