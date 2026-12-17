"""Comment storage for fetched platform comments, with timestamp parsing and de-duplication."""
from __future__ import annotations

import hashlib
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models


def parse_ts(value) -> datetime | None:
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)) or (isinstance(value, str) and value.strip().isdigit()):
        v = float(value)
        if v > 1e12:
            v /= 1000
        try:
            return datetime.utcfromtimestamp(v)
        except (OverflowError, OSError, ValueError):
            return None
    s = str(value).strip().replace("Z", "+00:00")
    for fn in (datetime.fromisoformat,):
        try:
            d = fn(s)
            return d.replace(tzinfo=None) if d.tzinfo is None else d.astimezone().replace(tzinfo=None)
        except ValueError:
            pass
    for f in ("%d/%m/%Y %H:%M", "%d/%m/%Y", "%m/%d/%Y %H:%M", "%Y-%m-%d %H:%M:%S", "%d-%m-%Y"):
        try:
            return datetime.strptime(s, f)
        except ValueError:
            pass
    return None


def content_hash(*parts) -> str:
    return hashlib.sha256("\x1f".join(str(p or "") for p in parts).encode()).hexdigest()


def get_or_create_post(db: Session, user_id: int, *, source: str, platform: str, external_id: str, title: str = "",
                       url: str = "", dataset_id: int | None = None, thumbnail: str = "", published_at=None) -> models.Post:
    post = db.scalar(select(models.Post).where(models.Post.user_id == user_id, models.Post.source == source,
                                               models.Post.external_id == external_id))
    if post:
        if title and not post.title:
            post.title = title
        return post
    post = models.Post(user_id=user_id, source=source, platform=platform, external_id=external_id,
                       title=title or external_id, url=url, dataset_id=dataset_id, thumbnail=thumbnail,
                       published_at=published_at)
    db.add(post)
    db.flush()
    return post


def store_comment(db: Session, user_id: int, post: models.Post, *, text: str, author_id: str, author_name: str = "",
                  external_id: str | None = None, published_at=None, language: str | None = None,
                  label: str | None = None, dataset_id: int | None = None, existing: set[str] | None = None) -> models.Comment | None:
    """Insert a comment; return None if it is a duplicate."""
    h = content_hash(post.source, post.external_id, external_id or "", author_id, text.strip(),
                     published_at.isoformat() if published_at and not external_id else "", "" if external_id or published_at else post.id)
    if existing is not None:
        if h in existing:
            return None
        existing.add(h)
    elif db.scalar(select(models.Comment.id).where(models.Comment.user_id == user_id, models.Comment.content_hash == h)):
        return None
    c = models.Comment(user_id=user_id, post_id=post.id, platform=post.platform, source=post.source,
                       dataset_id=dataset_id, external_id=external_id, content_hash=h, author_id=author_id or "unknown",
                       author_name=author_name or author_id or "unknown", text=text.strip()[:5000],
                       language=language, dataset_label=label, published_at=published_at)
    db.add(c)
    return c


def existing_hashes(db: Session, user_id: int) -> set[str]:
    return set(db.scalars(select(models.Comment.content_hash).where(models.Comment.user_id == user_id)))
