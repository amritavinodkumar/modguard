"""Connected Instagram / YouTube accounts and live comment retrieval."""
import logging
import threading

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models
from ..config import get_settings
from ..database import get_db
from ..security import decrypt, get_current_user
from ..services.core import account_token, analyze_comments, clear_data, now, refresh_in_background
from ..services.ingest import existing_hashes, get_or_create_post, parse_ts, store_comment
from ..services.platforms import PlatformError, instagram, parse_youtube_id, youtube

router = APIRouter(prefix="/api/accounts", tags=["accounts"])
log = logging.getLogger("modguard.sync")
settings = get_settings()


def acct_out(a: models.ConnectedAccount) -> dict:
    # NOTE: tokens are never serialised.
    return {"platform": a.platform, "external_id": a.external_id, "username": a.username, "display_name": a.display_name,
            "profile_picture": a.profile_picture, "account_type": a.account_type, "followers": a.followers,
            "media_count": a.media_count, "status": a.status, "last_error": a.last_error, "scopes": a.scopes,
            "token_expires_at": a.token_expires_at.isoformat() if a.token_expires_at else None,
            "connected_at": a.connected_at.isoformat()}


def _get(db, user, platform) -> models.ConnectedAccount:
    a = db.scalar(select(models.ConnectedAccount).where(models.ConnectedAccount.user_id == user.id,
                                                        models.ConnectedAccount.platform == platform))
    if not a:
        raise HTTPException(404, f"No {platform} account connected")
    return a


def _perr(e: PlatformError):
    raise HTTPException(e.status if 400 <= e.status < 600 and e.status != 401 else 400, e.message)


@router.get("")
def list_accounts(user=Depends(get_current_user), db: Session = Depends(get_db)):
    accts = db.scalars(select(models.ConnectedAccount).where(models.ConnectedAccount.user_id == user.id)).all()
    return {"accounts": [acct_out(a) for a in accts],
            "configured": {"instagram": settings.instagram_configured, "youtube": settings.youtube_configured},
            "setup_hints": settings.is_dev}


@router.delete("/{platform}")
def disconnect(platform: str, user=Depends(get_current_user), db: Session = Depends(get_db)):
    a = _get(db, user, platform)
    if platform == "youtube":
        tok = decrypt(a.refresh_token_enc) or decrypt(a.access_token_enc)
        if tok:
            try:
                youtube.revoke(tok)
            except Exception:  # noqa: BLE001 — revocation is best-effort
                pass
    db.delete(a)
    db.commit()
    cleared = clear_data(db, user, platform)  # disconnecting removes that platform's comments, posts and history
    note = ("Instagram access removed from MODGUARD. To fully revoke it, remove MODGUARD in Instagram → Settings → Website permissions → Apps and websites (or in Meta Business Suite)."
            if platform == "instagram" else "Google access revoked and removed from MODGUARD.")
    return {"message": note + f" Its data was deleted from MODGUARD ({cleared['comments']} comments, {cleared['posts']} posts).",
            "cleared": cleared}


@router.post("/{platform}/refresh")
def refresh_profile(platform: str, user=Depends(get_current_user), db: Session = Depends(get_db)):
    a = _get(db, user, platform)
    try:
        tok = account_token(db, a)
        if platform == "instagram":
            p = instagram.profile(tok, a.external_id)
            a.username, a.display_name = p.get("username", a.username), p.get("name") or a.display_name
            a.followers, a.media_count = p.get("followers_count"), p.get("media_count")
            a.profile_picture = p.get("profile_picture_url", a.profile_picture)
        else:
            ch = youtube.channel(tok)
            if ch:
                a.display_name, a.followers, a.media_count = ch["title"], ch["subscribers"], ch["video_count"]
                a.profile_picture = ch["thumbnail"]
        db.commit()
    except PlatformError as e:
        _perr(e)
    return acct_out(a)


@router.get("/{platform}/media")
def media(platform: str, cursor: str | None = None, user=Depends(get_current_user), db: Session = Depends(get_db)):
    a = _get(db, user, platform)
    try:
        tok = account_token(db, a)
        if platform == "instagram":
            return instagram.media(tok, a.external_id, after=cursor)
        ch = youtube.channel(tok)
        if not ch or not ch.get("uploads"):
            return {"items": [], "next": None}
        return youtube.videos(tok, ch["uploads"], cursor)
    except PlatformError as e:
        _perr(e)


class FetchIn(BaseModel):
    platform: str = Field(pattern="^(instagram|youtube)$")
    media_id: str | None = None
    url: str | None = None
    max_comments: int = Field(300, ge=1, le=2000)
    analyze: bool = True


@router.post("/fetch-comments")
def fetch_comments(body: FetchIn, user=Depends(get_current_user), db: Session = Depends(get_db)):
    a = _get(db, user, body.platform)
    try:
        tok = account_token(db, a)
        if body.platform == "instagram":
            meta = None
            if body.media_id:
                page = instagram.media(tok, a.external_id, limit=50)
                meta = next((m for m in page["items"] if m["id"] == body.media_id), {"id": body.media_id, "title": "", "url": ""})
            elif body.url:
                meta = instagram.find_media_by_url(tok, a.external_id, body.url)
                if not meta:
                    raise HTTPException(404, "That post was not found among your account's media. The Instagram API only allows reading comments on your own professional account's posts.")
            else:
                raise HTTPException(422, "Provide a media_id or post URL")
            raw = instagram.comments(tok, meta["id"], body.max_comments)
        else:
            vid = body.media_id or (parse_youtube_id(body.url) if body.url else None)
            if not vid:
                raise HTTPException(422, "Provide a video ID or a valid YouTube URL")
            meta = youtube.video_meta(tok, vid)
            if not meta:
                raise HTTPException(404, "Video not found")
            if meta.get("channel_id") and meta["channel_id"] != a.external_id:
                raise HTTPException(403, "This video does not belong to your connected channel. MODGUARD only moderates comments on your own channel.")
            raw = youtube.comments(tok, vid, body.max_comments)
    except PlatformError as e:
        _perr(e)
    new = _store(db, user, body.platform, meta, raw)
    res = {"post_id": _post_id(db, user, body.platform, meta), "fetched": len(raw), "new": len(new),
           "duplicates": len(raw) - len(new)}
    if body.analyze:
        res.update(analyze_comments(db, user, new))
    return res


def _store(db: Session, user, platform: str, meta: dict, raw: list[dict]) -> list[models.Comment]:
    post = get_or_create_post(db, user.id, source=platform, platform=platform, external_id=meta["id"],
                              title=meta.get("title", ""), url=meta.get("url", ""), thumbnail=meta.get("thumbnail", ""),
                              published_at=parse_ts(meta.get("published_at")))
    hashes = existing_hashes(db, user.id)
    new = []
    for r in raw:
        if not r["text"].strip():
            continue
        c = store_comment(db, user.id, post, text=r["text"], author_id=r["author_id"], author_name=r["author_name"],
                          external_id=r["external_id"], published_at=parse_ts(r["published_at"]), existing=hashes)
        if c:
            if r.get("hidden"):
                c.status = "hidden"
            new.append(c)
    db.commit()
    return new


def _post_id(db: Session, user, platform: str, meta: dict) -> int | None:
    return db.scalar(select(models.Post.id).where(models.Post.user_id == user.id, models.Post.source == platform,
                                                  models.Post.external_id == meta["id"]))


SYNC_MAX_POSTS = 6        # cap per account per sync (YouTube: ~1 quota unit per post)
SYNC_COMMENTS_PER_POST = 100


_sync_guard = threading.Lock()
_syncing: set[int] = set()  # user ids with a sync in progress (browser timer and background job must not overlap)


def sync_user(db: Session, user: models.User, background: bool = False) -> dict:
    """Pull new comments for the posts the creator has analysed (on every connected account) and analyse them.
    Used by the dashboard timer (POST /sync) and by the server's background job."""
    with _sync_guard:
        if user.id in _syncing:
            return {"synced_at": now().isoformat() + "Z", "accounts": [], "new": 0, "analyzed": 0, "skipped": True}
        _syncing.add(user.id)
    try:
        accts = db.scalars(select(models.ConnectedAccount).where(models.ConnectedAccount.user_id == user.id)).all()
        report, new_all = [], []
        for a in accts:
            entry = {"platform": a.platform, "posts_checked": 0, "new": 0, "error": None}
            if background and a.status == "expired":
                entry["error"] = a.last_error or "Reconnect needed"
                report.append(entry)
                continue  # don't hammer the platform with a token we know is dead
            try:
                # Only posts the creator chose and analysed are kept up to date; nothing else is fetched or analysed.
                tracked = db.scalars(select(models.Post).where(models.Post.user_id == user.id, models.Post.source == a.platform)
                                     .order_by(models.Post.created_at.desc()).limit(SYNC_MAX_POSTS)).all()
                if not tracked:
                    report.append(entry)
                    continue
                tok = account_token(db, a)
                metas = [{"id": p.external_id, "title": p.title, "url": p.url, "thumbnail": p.thumbnail} for p in tracked]
                for m in metas:
                    raw = (youtube.comments(tok, m["id"], SYNC_COMMENTS_PER_POST) if a.platform == "youtube"
                           else instagram.comments(tok, m["id"], SYNC_COMMENTS_PER_POST))
                    new = _store(db, user, a.platform, m, raw)
                    entry["new"] += len(new)
                    new_all += new
                entry["posts_checked"] = len(metas)
            except PlatformError as e:
                db.rollback()
                entry["error"] = e.message
            except Exception as e:  # noqa: BLE001 — a network blip on one platform must not break the other
                db.rollback()
                log.warning("sync %s for user %s failed: %r", a.platform, user.id, e)
                entry["error"] = f"Could not reach {'YouTube' if a.platform == 'youtube' else 'Instagram'} right now ({type(e).__name__}). Will retry on the next sync."
            report.append(entry)
        res = {"synced_at": now().isoformat() + "Z", "accounts": report, "new": len(new_all)}
        res.update(analyze_comments(db, user, new_all))
        return res
    finally:
        with _sync_guard:
            _syncing.discard(user.id)


@router.post("/sync")
def sync(background: BackgroundTasks, user=Depends(get_current_user), db: Session = Depends(get_db)):
    """Called by the dashboard on a timer (and the Sync button) so the app stays current without manual fetching.
    Afterwards, outdated or rule-only analyses are refreshed in the background."""
    res = sync_user(db, user)
    background.add_task(refresh_in_background, user.id)
    return res


@router.post("/reset")
def reset_workspace(platform: str | None = None, user=Depends(get_current_user), db: Session = Depends(get_db)):
    """Start fresh: delete analysed comments, posts and history (all platforms, or one). Accounts stay connected."""
    return {"cleared": clear_data(db, user, platform)}
