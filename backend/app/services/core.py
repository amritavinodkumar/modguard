"""Glue between DB models and the services: running analysis, token handling, executing moderation."""
from __future__ import annotations

import logging
import threading
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .. import models
from ..security import decrypt, encrypt
from . import analyzer
from .platforms import PlatformError, instagram, youtube

LIVE_SOURCES = {"instagram", "youtube"}


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def get_prefs(db: Session, user: models.User) -> models.Preference:
    p = db.scalar(select(models.Preference).where(models.Preference.user_id == user.id))
    if not p:
        p = models.Preference(user_id=user.id)
        db.add(p)
        db.commit()
    return p


def mode_sources(user: models.User | None = None, scope: str | None = None) -> set[str]:
    """Which platforms a request covers. scope "instagram" or "youtube" limits every view to that platform;
    anything else (or nothing) means all connected platforms."""
    return {scope} if scope in LIVE_SOURCES else LIVE_SOURCES


def analyze_comments(db: Session, user: models.User, comments: list[models.Comment]) -> dict:
    if not comments:
        return {"analyzed": 0, "engine": analyzer.engine_status()["active"], "warnings": []}
    prefs = get_prefs(db, user)
    titles = dict(db.execute(select(models.Post.id, models.Post.title)
                             .where(models.Post.id.in_({c.post_id for c in comments}))).all())
    items = [{"id": str(c.id), "text": c.text, "post_id": c.post_id, "author_id": c.author_id,
              "platform": c.platform, "language": c.language, "post": (titles.get(c.post_id) or "")[:150]}
             for c in comments]
    results, engine, warnings = analyzer.analyze_batch(items, prefs, creator_examples(db, user))
    for c in comments:
        r = results[str(c.id)]
        c.analyzed = True
        c.sentiment, c.category, c.severity = r["sentiment"], r["category"], r["severity"]
        c.confidence, c.explanation = r["confidence"], r["explanation"]
        c.recommended_action, c.requires_review = r["recommended_action"], r["requires_human_review"]
        c.flagged, c.signals = r["flagged"], r.get("signals", [])
        c.detected_language, c.analysis_engine, c.analyzed_at = r.get("language"), r["engine"], r["analyzed_at"]
        c.analysis_version = analyzer.ANALYSIS_VERSION
    db.commit()
    return {"analyzed": len(comments), "engine": engine, "warnings": warnings}


def clear_data(db: Session, user: models.User, platform: str | None = None) -> dict:
    """Delete this user's analysed posts, comments and moderation history (for one platform, or all).
    Connected accounts and preferences are kept. Nothing is changed on Instagram or YouTube."""
    from sqlalchemy import delete
    srcs = [platform] if platform in LIVE_SOURCES else list(LIVE_SOURCES)
    counts = {}
    for name, m in (("actions", models.ModerationAction), ("comments", models.Comment), ("posts", models.Post)):
        counts[name] = db.execute(delete(m).where(m.user_id == user.id, m.source.in_(srcs))).rowcount or 0
    db.commit()
    return counts


REMOVE_ACTIONS = {"hide", "reject", "delete"}


def creator_examples(db: Session, user: models.User, limit: int = 12) -> list[dict]:
    """The creator's latest decisions that went against (or settled) the AI's suggestion. Sent to Gemini as examples so it
    learns this creator's standards. Only this user's own decisions are used."""
    rows = db.scalars(select(models.ModerationAction)
                      .where(models.ModerationAction.user_id == user.id,
                             models.ModerationAction.execution != "failed",
                             models.ModerationAction.action.in_(["approve", *REMOVE_ACTIONS]))
                      .order_by(models.ModerationAction.created_at.desc()).limit(200)).all()
    out, seen = [], set()
    for r in rows:
        ai, chose = r.ai_recommendation, r.action
        # overrides, plus cases the AI left to the creator ("review"): both show the creator's own line
        overruled = ((chose == "approve" and ai in REMOVE_ACTIONS | {"review"})
                     or (chose in REMOVE_ACTIONS and ai in {"approve", "review"}))
        text = (r.comment_text or "").strip()
        if not overruled or not text or text.lower() in seen:
            continue
        seen.add(text.lower())
        out.append({"text": text, "ai": ai, "creator": "keep it visible" if chose == "approve" else "remove it"})
        if len(out) >= limit:
            break
    return out


_refreshing: set[int] = set()
_refresh_guard = threading.Lock()


def retry_with_ai(db: Session, user: models.User, limit: int | None = None) -> int:
    """Keeps analysis current without the creator pressing anything. Re-analyses comments still waiting for a
    decision that (a) were analysed by an older version of the rules / prompt, or (b) fell back to the built-in
    rules (for example because Gemini timed out) while an AI engine is configured.
    Comments the creator already acted on are never changed. Returns how many were re-analysed."""
    with _refresh_guard:
        if user.id in _refreshing:
            return 0
        _refreshing.add(user.id)
    try:
        ai_on = analyzer.engine_status()["active"] != "demo"
        if ai_on and analyzer.gemini_paused():
            return 0  # Gemini limit reached: wait for it to reset instead of re-checking with the rules again
        C = models.Comment
        stale = or_(C.analysis_version.is_(None), C.analysis_version < analyzer.ANALYSIS_VERSION)
        cond = or_(stale, C.analysis_engine == "demo") if ai_on else stale
        todo = db.scalars(select(C).where(C.user_id == user.id, C.status == "pending", C.analyzed.is_(True), cond)
                          .order_by(C.published_at.desc()).limit(limit or (50 if ai_on else 500))).all()
        if todo:
            analyze_comments(db, user, todo)
        return len(todo)
    finally:
        with _refresh_guard:
            _refreshing.discard(user.id)


def refresh_in_background(user_id: int) -> None:
    """Run retry_with_ai with its own database session (used after a browser-triggered sync)."""
    from ..database import SessionLocal
    with SessionLocal() as db:
        user = db.get(models.User, user_id)
        if user:
            try:
                retry_with_ai(db, user)
            except Exception:  # noqa: BLE001
                db.rollback()
                logging.getLogger("modguard.sync").exception("analysis refresh failed for user %s", user_id)


def awaiting_ai(db: Session, user: models.User) -> int:
    return db.scalar(select(func.count()).select_from(models.Comment)
                     .where(models.Comment.user_id == user.id, models.Comment.status == "pending",
                            models.Comment.analyzed.is_(True), models.Comment.analysis_engine == "demo")) or 0


# ------------------------------------------------------------------ tokens
def account_token(db: Session, acct: models.ConnectedAccount) -> str:
    """Return a valid access token, refreshing when near expiry. Marks the account on failure."""
    token = decrypt(acct.access_token_enc)
    if not token:
        acct.status, acct.last_error = "error", "Stored token could not be decrypted. Please reconnect."
        db.commit()
        raise PlatformError(acct.last_error, 401, True)
    exp = acct.token_expires_at
    try:
        if acct.platform == "youtube" and exp and exp - now() < timedelta(minutes=5):
            rt = decrypt(acct.refresh_token_enc)
            if not rt:
                raise PlatformError("Google access expired and no refresh token is stored. Please reconnect.", 401, True)
            fresh = youtube.refresh(rt)
            token = fresh["access_token"]
            acct.access_token_enc, acct.token_expires_at = encrypt(token), fresh["expires_at"]
        elif acct.platform == "instagram" and exp and exp < now():
            # Unified Login system-user tokens normally never expire; if one does, the creator reconnects.
            raise PlatformError("Instagram access expired. Please reconnect Instagram.", 401, True)
        acct.status, acct.last_error = "connected", None
        db.commit()
        return token
    except PlatformError as e:
        acct.status = "expired" if e.token_invalid else "error"
        acct.last_error = e.message
        db.commit()
        raise


def mark_account_error(db: Session, acct: models.ConnectedAccount, err: PlatformError):
    acct.status = "expired" if err.token_invalid else acct.status
    acct.last_error = err.message
    db.commit()


# ------------------------------------------------------------------ moderation
ACTION_STATUS = {"approve": "approved", "hide": "hidden", "unhide": "pending", "hold": "held",
                 "reject": "rejected", "delete": "deleted", "restore": "pending"}


def capabilities(comment: models.Comment) -> dict:
    if comment.source == "instagram":
        return {"approve": True, "hide": True, "unhide": True, "delete": True, "hold": False, "reject": False}
    if comment.source == "youtube":
        return {"approve": True, "hide": False, "hold": True, "reject": True, "delete": False, "unhide": False}
    return {k: True for k in ("approve", "hide", "unhide", "hold", "reject", "delete")}


def resolve_remove(comment: models.Comment) -> str:
    """'remove' means: take it down using the strongest action the platform allows.
    YouTube's API cannot delete other people's comments, so it rejects them instead."""
    return "reject" if comment.source == "youtube" else "delete"


def execute_action(db: Session, user: models.User, comment: models.Comment, action: str) -> models.ModerationAction:
    if action == "remove":
        action = resolve_remove(comment)
    prev = comment.status
    execution, restorable, message = "local_only", "yes", ""
    if action == "restore":
        target_status = "pending"
    else:
        target_status = ACTION_STATUS[action]

    if comment.source in LIVE_SOURCES:
        acct = db.scalar(select(models.ConnectedAccount).where(models.ConnectedAccount.user_id == user.id,
                                                               models.ConnectedAccount.platform == comment.source))
        caps = capabilities(comment)
        eff = action
        if action == "restore":
            eff = "unhide" if prev == "hidden" else "publish" if prev in {"held", "rejected"} else "none"
        if action not in ("approve", "restore") and not caps.get(action):
            raise PlatformError(f"'{action}' is not supported for {comment.source} comments.", 400)
        if not acct:
            raise PlatformError(f"No connected {comment.source} account. Connect it to moderate live comments.", 400)
        if not comment.external_id:
            raise PlatformError("Comment has no platform ID.", 400)
        try:
            token = account_token(db, acct)
            if comment.source == "instagram":
                if action == "hide":
                    instagram.set_hidden(token, comment.external_id, True)
                    restorable = "yes"
                elif eff == "unhide":
                    instagram.set_hidden(token, comment.external_id, False)
                elif action == "delete":
                    instagram.delete(token, comment.external_id)
                    restorable, message = "no", "Deleted on Instagram. Deleted comments cannot be restored."
                elif action == "approve" and prev == "hidden":
                    instagram.set_hidden(token, comment.external_id, False)
                execution = "platform" if action != "approve" or prev == "hidden" else "local_only"
            else:
                if action == "hold":
                    youtube.set_moderation_status(token, comment.external_id, "heldForReview")
                elif action == "reject":
                    youtube.set_moderation_status(token, comment.external_id, "rejected")
                    restorable, message = "maybe", "Rejected on YouTube. Restoring may be possible from YouTube Studio but is not guaranteed."
                elif eff == "publish" or (action == "approve" and prev in {"held", "rejected"}):
                    youtube.set_moderation_status(token, comment.external_id, "published")
                execution = "platform" if action in {"hold", "reject"} or eff == "publish" or prev in {"held", "rejected"} else "local_only"
        except PlatformError as e:
            mark_account_error(db, acct, e)
            rec = models.ModerationAction(user_id=user.id, comment_id=comment.id, action=action, platform=comment.platform,
                                          source=comment.source, previous_status=prev, new_status=prev, execution="failed",
                                          restorable="no", message=e.message, comment_text=comment.text,
                                          author_name=comment.author_name, category=comment.category,
                                          severity=comment.severity, ai_recommendation=comment.recommended_action)
            db.add(rec)
            db.commit()
            raise
    else:
        message = "Status changed inside MODGUARD only (no platform call)."
        if action == "delete":
            restorable = "yes"

    if action == "restore":
        for old in db.scalars(select(models.ModerationAction).where(models.ModerationAction.comment_id == comment.id,
                                                                    models.ModerationAction.restored.is_(False))):
            old.restored = True
    comment.status = target_status
    rec = models.ModerationAction(user_id=user.id, comment_id=comment.id, action=action, platform=comment.platform,
                                  source=comment.source, previous_status=prev, new_status=target_status,
                                  execution=execution, restorable=restorable if action != "restore" else "no",
                                  message=message, comment_text=comment.text, author_name=comment.author_name,
                                  category=comment.category, severity=comment.severity,
                                  ai_recommendation=comment.recommended_action)
    db.add(rec)
    db.commit()
    return rec
