"""Connected Instagram / YouTube accounts and live comment retrieval."""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models
from ..config import get_settings
from ..database import get_db
from ..security import decrypt, get_current_user
from ..services.core import account_token, analyze_comments
from ..services.ingest import existing_hashes, get_or_create_post, parse_ts, store_comment
from ..services.platforms import PlatformError, instagram, parse_youtube_id, youtube

router = APIRouter(prefix="/api/accounts", tags=["accounts"])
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
            "configured": {"instagram": settings.instagram_configured, "youtube": settings.youtube_configured}}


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
    note = ("Instagram access removed from MODGUARD. You can also remove the app in Instagram → Settings → Website permissions."
            if platform == "instagram" else "Google access revoked and removed from MODGUARD.")
    return {"message": note}


@router.post("/{platform}/refresh")
def refresh_profile(platform: str, user=Depends(get_current_user), db: Session = Depends(get_db)):
    a = _get(db, user, platform)
    try:
        tok = account_token(db, a)
        if platform == "instagram":
            p = instagram.profile(tok)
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
            return instagram.media(tok, after=cursor)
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
                page = instagram.media(tok, limit=50)
                meta = next((m for m in page["items"] if m["id"] == body.media_id), {"id": body.media_id, "title": "", "url": ""})
            elif body.url:
                meta = instagram.find_media_by_url(tok, body.url)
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
    post = get_or_create_post(db, user.id, source=body.platform, platform=body.platform, external_id=meta["id"],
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
    res = {"post_id": post.id, "fetched": len(raw), "new": len(new), "duplicates": len(raw) - len(new)}
    if body.analyze:
        res.update(analyze_comments(db, user, new))
    return res
