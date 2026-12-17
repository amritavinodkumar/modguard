"""
Official platform API clients.

Instagram: "Instagram API with Unified Login" (Facebook Login for Business, graph.facebook.com). Meta's recommended
setup for new apps: the creator logs in with Instagram or Facebook on Meta's own page and picks a business portfolio
and Instagram professional account. MODGUARD receives a Business Integration System User access token.
Permissions used: instagram_basic, instagram_manage_comments.

YouTube: Google OAuth 2.0 + YouTube Data API v3. Scope youtube.force-ssl is required to read comment threads on
your own videos and to call comments.setModerationStatus.

No scraping, no browser automation, no password handling. Tokens are only ever used server-side.
"""
from __future__ import annotations

import urllib.parse
from datetime import datetime, timedelta, timezone

import httpx

from ..config import get_settings

settings = get_settings()
TIMEOUT = httpx.Timeout(30)


class PlatformError(Exception):
    def __init__(self, message: str, status: int = 400, token_invalid: bool = False):
        super().__init__(message)
        self.message = message
        self.status = status
        self.token_invalid = token_invalid


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _raise_for(r: httpx.Response, platform: str):
    if r.status_code < 400:
        return
    try:
        err = r.json().get("error", {})
        msg = err.get("message") if isinstance(err, dict) else str(err)
        code = err.get("code") if isinstance(err, dict) else None
        reason = ""
        if isinstance(err, dict) and err.get("errors"):
            reason = err["errors"][0].get("reason", "")
    except Exception:  # noqa: BLE001
        msg, code, reason = r.text[:300], None, ""
    invalid = r.status_code == 401 or code == 190 or reason in {"authError", "invalid_grant"}
    if reason == "quotaExceeded":
        msg = "YouTube API daily quota exceeded. Try again after the quota resets (midnight Pacific Time)."
    raise PlatformError(f"{platform} API error: {msg or r.status_code}", status=r.status_code, token_invalid=invalid)


# =================================================================== INSTAGRAM
class Instagram:
    DIALOG_URL = "https://www.facebook.com/dialog/oauth"
    MEDIA_FIELDS = "id,caption,media_type,permalink,timestamp,comments_count,like_count,thumbnail_url,media_url"

    @property
    def graph(self) -> str:
        return f"https://graph.facebook.com/{settings.meta_graph_version}"

    def _get(self, c: httpx.Client, path: str, token: str, **params) -> dict:
        r = c.get(f"{self.graph}/{path}", params={"access_token": token, **params})
        _raise_for(r, "Instagram")
        return r.json()

    def authorize_url(self, state: str) -> str:
        q = {"client_id": settings.meta_app_id, "config_id": settings.instagram_config_id,
             "redirect_uri": settings.instagram_redirect_uri, "response_type": "code", "state": state,
             "prompt": "login"}  # always offer both "Log in with Instagram" and "Log in with Facebook"
        return f"{self.DIALOG_URL}?{urllib.parse.urlencode(q)}"

    def exchange_code(self, code: str) -> dict:
        """Code -> Business Integration System User access token, plus the Instagram account(s) the creator shared."""
        with httpx.Client(timeout=TIMEOUT) as c:
            r = c.get(f"{self.graph}/oauth/access_token",
                      params={"client_id": settings.meta_app_id, "client_secret": settings.meta_app_secret,
                              "redirect_uri": settings.instagram_redirect_uri, "code": code})
            _raise_for(r, "Instagram")
            d = r.json()
            token = d["access_token"]
            accounts = self._get(c, "me/assigned_instagram_accounts", token, fields="id,username").get("data", [])
            try:
                business_id = self._get(c, "me", token, fields="client_business_id").get("client_business_id")
            except PlatformError:
                business_id = None
        if not accounts:
            raise PlatformError("No Instagram professional account was shared with MODGUARD. Try again and select your "
                                "Instagram account when Meta asks which assets to share.")
        expires = d.get("expires_in")
        return {"access_token": token, "accounts": accounts, "business_id": business_id,
                # System-user tokens from this configuration normally never expire
                "expires_at": _now() + timedelta(seconds=int(expires)) if expires else None,
                "scopes": "instagram_basic,instagram_manage_comments"}

    def profile(self, token: str, ig_id: str) -> dict:
        with httpx.Client(timeout=TIMEOUT) as c:
            return self._get(c, ig_id, token, fields="id,username,name,profile_picture_url,followers_count,media_count")

    def media(self, token: str, ig_id: str, limit: int = 25, after: str | None = None) -> dict:
        params = {"fields": self.MEDIA_FIELDS, "limit": limit}
        if after:
            params["after"] = after
        with httpx.Client(timeout=TIMEOUT) as c:
            d = self._get(c, f"{ig_id}/media", token, **params)
        items = [{"id": m["id"], "title": (m.get("caption") or "Untitled post")[:120], "url": m.get("permalink", ""),
                  "thumbnail": m.get("thumbnail_url") or (m.get("media_url") if m.get("media_type") == "IMAGE" else ""),
                  "published_at": m.get("timestamp"), "comments_count": m.get("comments_count", 0),
                  "media_type": m.get("media_type")} for m in d.get("data", [])]
        return {"items": items, "next": d.get("paging", {}).get("cursors", {}).get("after") if d.get("paging", {}).get("next") else None}

    def comments(self, token: str, media_id: str, max_items: int = 500) -> list[dict]:
        out: list[dict] = []
        url = f"{self.graph}/{media_id}/comments"
        params = {"access_token": token, "fields": "id,text,timestamp,username,from,hidden", "limit": 50}
        with httpx.Client(timeout=TIMEOUT) as c:
            while url and len(out) < max_items:
                r = c.get(url, params=params)
                _raise_for(r, "Instagram")
                d = r.json()
                for m in d.get("data", []):
                    frm = m.get("from") or {}
                    out.append({"external_id": m["id"], "text": m.get("text", ""),
                                "author_id": frm.get("id") or m.get("username") or "unknown",
                                "author_name": m.get("username") or frm.get("username", ""),
                                "published_at": m.get("timestamp"), "hidden": m.get("hidden", False)})
                url = d.get("paging", {}).get("next")
                params = None  # the next URL already contains the query
        return out

    def find_media_by_url(self, token: str, ig_id: str, post_url: str) -> dict | None:
        """The API cannot look up arbitrary posts by URL; we match against the creator's own media."""
        norm = post_url.split("?")[0].rstrip("/")
        after = None
        for _ in range(8):
            page = self.media(token, ig_id, limit=50, after=after)
            for m in page["items"]:
                if m["url"].split("?")[0].rstrip("/") == norm:
                    return m
            after = page["next"]
            if not after:
                break
        return None

    def set_hidden(self, token: str, comment_id: str, hidden: bool) -> None:
        with httpx.Client(timeout=TIMEOUT) as c:
            r = c.post(f"{self.graph}/{comment_id}", params={"access_token": token, "hide": str(hidden).lower()})
            _raise_for(r, "Instagram")

    def delete(self, token: str, comment_id: str) -> None:
        with httpx.Client(timeout=TIMEOUT) as c:
            r = c.delete(f"{self.graph}/{comment_id}", params={"access_token": token})
            _raise_for(r, "Instagram")


# =================================================================== YOUTUBE
class YouTube:
    AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
    TOKEN_URL = "https://oauth2.googleapis.com/token"
    REVOKE_URL = "https://oauth2.googleapis.com/revoke"
    API = "https://www.googleapis.com/youtube/v3"
    SCOPES = ["openid", "email", "profile", "https://www.googleapis.com/auth/youtube.force-ssl"]

    def authorize_url(self, state: str, code_challenge: str) -> str:
        q = {"client_id": settings.google_client_id, "redirect_uri": settings.google_redirect_uri,
             "response_type": "code", "scope": " ".join(self.SCOPES), "state": state, "access_type": "offline",
             "prompt": "select_account consent", "include_granted_scopes": "true",
             "code_challenge": code_challenge, "code_challenge_method": "S256"}
        return f"{self.AUTH_URL}?{urllib.parse.urlencode(q)}"

    def exchange_code(self, code: str, verifier: str) -> dict:
        with httpx.Client(timeout=TIMEOUT) as c:
            r = c.post(self.TOKEN_URL, data={"code": code, "client_id": settings.google_client_id,
                                             "client_secret": settings.google_client_secret,
                                             "redirect_uri": settings.google_redirect_uri,
                                             "grant_type": "authorization_code", "code_verifier": verifier})
            _raise_for(r, "Google")
            d = r.json()
        return {"access_token": d["access_token"], "refresh_token": d.get("refresh_token"),
                "expires_at": _now() + timedelta(seconds=int(d.get("expires_in", 3600))), "scopes": d.get("scope", "")}

    def refresh(self, refresh_token: str) -> dict:
        with httpx.Client(timeout=TIMEOUT) as c:
            r = c.post(self.TOKEN_URL, data={"client_id": settings.google_client_id,
                                             "client_secret": settings.google_client_secret,
                                             "refresh_token": refresh_token, "grant_type": "refresh_token"})
            _raise_for(r, "Google")
            d = r.json()
        return {"access_token": d["access_token"], "expires_at": _now() + timedelta(seconds=int(d.get("expires_in", 3600)))}

    def revoke(self, token: str) -> None:
        with httpx.Client(timeout=TIMEOUT) as c:
            c.post(self.REVOKE_URL, params={"token": token})

    def _get(self, token: str, path: str, params: dict) -> dict:
        with httpx.Client(timeout=TIMEOUT) as c:
            r = c.get(f"{self.API}/{path}", params=params, headers={"Authorization": f"Bearer {token}"})
            _raise_for(r, "YouTube")
            return r.json()

    def userinfo(self, token: str) -> dict:
        with httpx.Client(timeout=TIMEOUT) as c:
            r = c.get("https://openidconnect.googleapis.com/v1/userinfo", headers={"Authorization": f"Bearer {token}"})
            _raise_for(r, "Google")
            return r.json()

    def channel(self, token: str) -> dict | None:
        d = self._get(token, "channels", {"part": "snippet,statistics,contentDetails", "mine": "true"})
        items = d.get("items", [])
        if not items:
            return None
        ch = items[0]
        sn, st = ch["snippet"], ch.get("statistics", {})
        return {"id": ch["id"], "title": sn.get("title", ""), "custom_url": sn.get("customUrl", ""),
                "thumbnail": sn.get("thumbnails", {}).get("default", {}).get("url", ""),
                "subscribers": int(st["subscriberCount"]) if st.get("subscriberCount") else None,
                "video_count": int(st.get("videoCount", 0)),
                "uploads": ch.get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads")}

    def videos(self, token: str, uploads_playlist: str, page_token: str | None = None) -> dict:
        params = {"part": "snippet,contentDetails", "playlistId": uploads_playlist, "maxResults": 25}
        if page_token:
            params["pageToken"] = page_token
        d = self._get(token, "playlistItems", params)
        items = [{"id": it["contentDetails"]["videoId"], "title": it["snippet"].get("title", ""),
                  "url": f"https://www.youtube.com/watch?v={it['contentDetails']['videoId']}",
                  "thumbnail": it["snippet"].get("thumbnails", {}).get("medium", {}).get("url", ""),
                  "published_at": it["contentDetails"].get("videoPublishedAt") or it["snippet"].get("publishedAt")}
                 for it in d.get("items", [])]
        return {"items": items, "next": d.get("nextPageToken")}

    def video_meta(self, token: str, video_id: str) -> dict | None:
        d = self._get(token, "videos", {"part": "snippet", "id": video_id})
        if not d.get("items"):
            return None
        sn = d["items"][0]["snippet"]
        return {"id": video_id, "title": sn.get("title", ""), "channel_id": sn.get("channelId"),
                "url": f"https://www.youtube.com/watch?v={video_id}", "published_at": sn.get("publishedAt"),
                "thumbnail": sn.get("thumbnails", {}).get("medium", {}).get("url", "")}

    def comments(self, token: str, video_id: str, max_items: int = 500, moderation_status: str = "published") -> list[dict]:
        out, page = [], None
        while len(out) < max_items:
            params = {"part": "snippet", "videoId": video_id, "maxResults": 100, "textFormat": "plainText",
                      "moderationStatus": moderation_status}
            if page:
                params["pageToken"] = page
            d = self._get(token, "commentThreads", params)  # 1 quota unit per page
            for th in d.get("items", []):
                top = th["snippet"]["topLevelComment"]
                sn = top["snippet"]
                out.append({"external_id": top["id"], "text": sn.get("textOriginal") or sn.get("textDisplay", ""),
                            "author_id": (sn.get("authorChannelId") or {}).get("value") or sn.get("authorDisplayName", "unknown"),
                            "author_name": sn.get("authorDisplayName", ""), "published_at": sn.get("publishedAt")})
            page = d.get("nextPageToken")
            if not page:
                break
        return out

    def set_moderation_status(self, token: str, comment_id: str, status: str) -> None:
        """status: heldForReview | published | rejected. Only works on comments on the authorised channel."""
        with httpx.Client(timeout=TIMEOUT) as c:
            r = c.post(f"{self.API}/comments/setModerationStatus",
                       params={"id": comment_id, "moderationStatus": status},
                       headers={"Authorization": f"Bearer {token}"})
            _raise_for(r, "YouTube")


instagram = Instagram()
youtube = YouTube()


def parse_youtube_id(url: str) -> str | None:
    import re
    m = re.search(r"(?:v=|youtu\.be/|shorts/|embed/|live/)([A-Za-z0-9_-]{11})", url)
    if m:
        return m.group(1)
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", url.strip()):
        return url.strip()
    return None
