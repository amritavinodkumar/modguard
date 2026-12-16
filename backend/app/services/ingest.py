"""Shared ingestion: dataset parsing/validation/column-mapping and comment storage with de-duplication."""
from __future__ import annotations

import csv
import hashlib
import io
import json
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models

FIELDS = {
    "text": ["text", "comment", "comment_text", "content", "body", "message", "tweet", "textoriginal", "text_display"],
    "post_id": ["post_id", "postid", "media_id", "video_id", "videoid", "post", "video", "media", "post_url", "url"],
    "author_id": ["author_id", "author", "user", "user_id", "username", "authorchannelid", "commenter", "from"],
    "author_name": ["author_name", "display_name", "authordisplayname", "name", "screen_name"],
    "timestamp": ["timestamp", "time", "date", "created_at", "published_at", "publishedat", "datetime"],
    "language": ["language", "lang", "locale"],
    "label": ["label", "labels", "class", "category", "target", "is_toxic", "toxic", "annotation"],
    "platform": ["platform", "source", "site"],
    "comment_id": ["comment_id", "commentid", "id"],
}
REQUIRED = ["text"]


def parse_file(raw: bytes, fmt: str, limit: int | None = None) -> tuple[list[str], list[dict]]:
    """Return (columns, rows). Raises ValueError with a user-facing message."""
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError("File must be UTF-8 encoded (Tamil and emoji are supported in UTF-8).")
    if fmt == "csv":
        try:
            dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
        except csv.Error:
            dialect = csv.excel
        reader = csv.DictReader(io.StringIO(text), dialect=dialect)
        if not reader.fieldnames:
            raise ValueError("CSV has no header row.")
        cols = [c.strip() for c in reader.fieldnames if c is not None]
        rows = []
        for i, r in enumerate(reader):
            if limit and i >= limit:
                break
            rows.append({(k or "").strip(): (v if not isinstance(v, list) else " ".join(v)) for k, v in r.items() if k is not None})
        return cols, rows
    if fmt == "json":
        try:
            if text.lstrip().startswith("["):
                data = json.loads(text)
            elif text.lstrip().startswith("{"):
                obj = json.loads(text)
                data = next((v for v in obj.values() if isinstance(v, list)), None)
                if data is None:
                    raise ValueError("JSON object must contain a list of comment records (e.g. {\"comments\": [...]}).")
            else:  # JSON Lines
                data = [json.loads(line) for line in text.splitlines() if line.strip()]
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON: {exc.msg} (line {exc.lineno}).")
        data = [d for d in data if isinstance(d, dict)]
        if not data:
            raise ValueError("No records found in JSON.")
        cols: list[str] = []
        for d in data[:200]:
            for k in d:
                if k not in cols:
                    cols.append(k)
        rows = data[:limit] if limit else data
        return cols, [{k: (json.dumps(v) if isinstance(v, (dict, list)) else v) for k, v in r.items()} for r in rows]
    raise ValueError("Unsupported format. Upload .csv or .json")


def suggest_mapping(columns: list[str]) -> dict[str, str | None]:
    lower = {c.lower().replace(" ", "_"): c for c in columns}
    mapping: dict[str, str | None] = {}
    taken: set[str] = set()
    for field, candidates in FIELDS.items():
        mapping[field] = None
        for cand in candidates:
            if cand in lower and lower[cand] not in taken:
                mapping[field] = lower[cand]
                taken.add(lower[cand])
                break
    return mapping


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
