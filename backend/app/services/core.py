"""Glue between DB models and the services: running analysis, token handling, executing moderation."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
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


def mode_sources(user: models.User | None = None) -> set[str]:
    """MODGUARD now works on connected accounts only (demo and dataset modes were removed)."""
    return LIVE_SOURCES


def analyze_comments(db: Session, user: models.User, comments: list[models.Comment]) -> dict:
    if not comments:
        return {"analyzed": 0, "engine": analyzer.engine_status()["active"], "warnings": []}
    prefs = get_prefs(db, user)
    titles = dict(db.execute(select(models.Post.id, models.Post.title)
                             .where(models.Post.id.in_({c.post_id for c in comments}))).all())
    items = [{"id": str(c.id), "text": c.text, "post_id": c.post_id, "author_id": c.author_id,
              "platform": c.platform, "language": c.language, "post": (titles.get(c.post_id) or "")[:150]}
             for c in comments]
    results, engine, warnings = analyzer.analyze_batch(items, prefs)
    for c in comments:
        r = results[str(c.id)]
        c.analyzed = True
        c.sentiment, c.category, c.severity = r["sentiment"], r["category"], r["severity"]
        c.confidence, c.explanation = r["confidence"], r["explanation"]
        c.recommended_action, c.requires_review = r["recommended_action"], r["requires_human_review"]
        c.flagged, c.signals = r["flagged"], r.get("signals", [])
        c.detected_language, c.analysis_engine, c.analyzed_at = r.get("language"), r["engine"], r["analyzed_at"]
    db.commit()
    return {"analyzed": len(comments), "engine": engine, "warnings": warnings}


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
