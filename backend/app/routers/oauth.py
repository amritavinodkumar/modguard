"""Real OAuth flows for Instagram (Meta) and YouTube (Google). Used both for sign-in and for connecting accounts."""
import base64
import hashlib
from datetime import timedelta
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import RedirectResponse
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import models
from ..config import get_settings
from ..database import get_db
from ..security import bearer, encrypt, random_token, sha256
from ..services.core import get_prefs, now
from ..services.platforms import PlatformError, instagram, youtube

router = APIRouter(prefix="/api/oauth", tags=["oauth"])
settings = get_settings()

SETUP_HINT = {
    "instagram": "Instagram login is not configured. Set META_APP_ID, META_APP_SECRET, INSTAGRAM_CONFIG_ID and an HTTPS INSTAGRAM_REDIRECT_URI in backend/.env (see README → Meta setup).",
    "youtube": "YouTube login is not configured. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in backend/.env (see README → Google setup).",
}


def _configured(platform: str) -> bool:
    return settings.instagram_configured if platform == "instagram" else settings.youtube_configured


@router.get("/config")
def config():
    return {"instagram": settings.instagram_configured, "youtube": settings.youtube_configured,
            "setup_hints": settings.is_dev}


@router.get("/{platform}/start")
def start(platform: str, purpose: str = Query("login", pattern="^(login|connect)$"),
          creds=Depends(bearer), db: Session = Depends(get_db)):
    if platform not in ("instagram", "youtube"):
        raise HTTPException(404, "Unknown platform")
    if not _configured(platform):
        raise HTTPException(503, SETUP_HINT[platform] if settings.is_dev
                            else f"{platform.title() if platform != 'youtube' else 'YouTube'} sign-in is not available yet.")
    user_id = None
    if purpose == "connect":
        from ..security import get_current_user
        user_id = get_current_user(creds, db).id
    db.execute(delete(models.OAuthState).where(models.OAuthState.created_at < now() - timedelta(minutes=15)))
    state = random_token(24)
    verifier = random_token(48)
    db.add(models.OAuthState(state=state, platform=platform, purpose=purpose, user_id=user_id, code_verifier=verifier))
    db.commit()
    if platform == "instagram":
        url = instagram.authorize_url(state)
    else:
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        url = youtube.authorize_url(state, challenge)
    return {"authorize_url": url}


def _front(path: str, **params) -> RedirectResponse:
    return RedirectResponse(f"{settings.frontend_url}{path}?{urlencode(params)}", status_code=302)


def _move_platform_data(db: Session, platform: str, from_user: int, to_user: int) -> None:
    """Re-home one platform's posts, comments and moderation history. Skipped (kept with the old account)
    if the new account already holds overlapping copies of the same posts."""
    try:
        with db.begin_nested():
            for model in (models.Post, models.Comment, models.ModerationAction):
                db.execute(update(model).where(model.user_id == from_user, model.source == platform).values(user_id=to_user))
    except IntegrityError:
        pass


@router.get("/{platform}/callback")
def callback(platform: str, code: str | None = None, state: str | None = None, error: str | None = None,
             error_description: str | None = None, error_reason: str | None = None, db: Session = Depends(get_db)):
    st = db.get(models.OAuthState, state) if state else None
    fail_path = "/accounts" if st and st.purpose == "connect" else "/login"
    if error or not code:
        return _front(fail_path, oauth_error=error_description or error_reason or error or "Authorisation was cancelled", platform=platform)
    if not st or st.platform != platform or st.created_at < now() - timedelta(minutes=15):
        return _front("/login", oauth_error="Login session expired or invalid state. Please try again.", platform=platform)
    db.delete(st)
    db.commit()
    try:
        if platform == "instagram":
            tok = instagram.exchange_code(code)
            # MODGUARD manages one Instagram account per user: the first one the creator shared
            ig_id = str(tok["accounts"][0]["id"])
            prof = instagram.profile(tok["access_token"], ig_id)
            info = {"external_id": ig_id,
                    "username": prof.get("username", ""), "display_name": prof.get("name") or prof.get("username", ""),
                    "profile_picture": prof.get("profile_picture_url", ""), "account_type": "professional",
                    "followers": prof.get("followers_count"), "media_count": prof.get("media_count"), "email": None}
        else:
            tok = youtube.exchange_code(code, st.code_verifier)
            if "youtube" not in tok.get("scopes", ""):
                raise PlatformError("YouTube permission was not granted. Please allow YouTube access on the consent screen.")
            ui = youtube.userinfo(tok["access_token"])
            ch = youtube.channel(tok["access_token"])
            if not ch:
                raise PlatformError("This Google account has no YouTube channel. Create a channel first, then connect.")
            info = {"external_id": ch["id"], "username": ch["custom_url"] or ch["title"], "display_name": ch["title"],
                    "profile_picture": ch["thumbnail"], "account_type": "channel", "followers": ch["subscribers"],
                    "media_count": ch["video_count"], "email": ui.get("email")}
    except PlatformError as e:
        return _front(fail_path, oauth_error=e.message, platform=platform)
    except Exception:  # noqa: BLE001
        return _front(fail_path, oauth_error="Could not complete authorisation with the platform.", platform=platform)

    # Resolve the MODGUARD user
    if st.purpose == "connect":
        user = db.get(models.User, st.user_id)
    else:
        existing = db.scalar(select(models.ConnectedAccount).where(models.ConnectedAccount.platform == platform,
                                                                   models.ConnectedAccount.external_id == info["external_id"]))
        user = db.get(models.User, existing.user_id) if existing else None
        if not user and info.get("email"):
            user = db.scalar(select(models.User).where(models.User.email == info["email"].lower()))
        if not user:
            user = models.User(email=info["email"].lower() if info.get("email") else None,
                               name=info["display_name"] or info["username"], auth_provider=platform, active_mode="live")
            db.add(user)
            db.commit()
            get_prefs(db, user)
    if user is None:
        return _front("/login", oauth_error="Account not found", platform=platform)

    # Prevent the same platform account being linked to two MODGUARD users
    others = db.scalars(select(models.ConnectedAccount).where(models.ConnectedAccount.platform == platform,
                                                              models.ConnectedAccount.external_id == info["external_id"],
                                                              models.ConnectedAccount.user_id != user.id)).all()
    if others:
        if st.purpose != "connect":
            return _front(fail_path, oauth_error="This account is already connected to another MODGUARD user.", platform=platform)
        # The person just proved they own this platform account by signing in to it, so the connection
        # (and the comments MODGUARD synced for it) moves to the MODGUARD account they are using now.
        for other in others:
            _move_platform_data(db, platform, other.user_id, user.id)
            db.delete(other)
        db.commit()

    acct = db.scalar(select(models.ConnectedAccount).where(models.ConnectedAccount.user_id == user.id,
                                                           models.ConnectedAccount.platform == platform))
    if not acct:
        acct = models.ConnectedAccount(user_id=user.id, platform=platform, external_id=info["external_id"], access_token_enc="")
        db.add(acct)
    acct.external_id = info["external_id"]
    acct.username, acct.display_name = info["username"], info["display_name"]
    acct.profile_picture, acct.account_type = info["profile_picture"], info["account_type"]
    acct.followers, acct.media_count = info["followers"], info["media_count"]
    acct.access_token_enc = encrypt(tok["access_token"])
    if tok.get("refresh_token"):
        acct.refresh_token_enc = encrypt(tok["refresh_token"])
    acct.token_expires_at, acct.scopes = tok["expires_at"], tok.get("scopes", "")
    acct.status, acct.last_error = "connected", None
    db.commit()

    if st.purpose == "connect":
        return _front("/accounts", connected=platform)
    code_once = random_token(24)
    db.add(models.LoginCode(code_hash=sha256(code_once), user_id=user.id))
    db.commit()
    return _front("/oauth/complete", code=code_once)
