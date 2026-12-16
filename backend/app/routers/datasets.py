"""Dataset Management: upload -> validate/preview -> map columns -> import -> analyse."""
import re
import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import models
from ..config import BASE_DIR, get_settings
from ..database import SessionLocal, get_db
from ..security import get_current_user
from ..services.core import analyze_comments
from ..services.ingest import FIELDS, existing_hashes, get_or_create_post, parse_file, parse_ts, store_comment, suggest_mapping

router = APIRouter(prefix="/api/datasets", tags=["datasets"])
settings = get_settings()
UPLOAD_DIR = BASE_DIR / "uploads"


def ds_out(d: models.Dataset) -> dict:
    return {"id": d.id, "filename": d.filename, "format": d.file_format, "status": d.status, "columns": d.columns,
            "column_mapping": d.column_mapping, "total_rows": d.total_rows, "imported_rows": d.imported_rows,
            "duplicate_rows": d.duplicate_rows, "skipped_rows": d.skipped_rows, "analyzed_rows": d.analyzed_rows,
            "messages": d.messages, "created_at": d.created_at.isoformat(), "updated_at": d.updated_at.isoformat()}


def _own(db, user, ds_id) -> models.Dataset:
    d = db.get(models.Dataset, ds_id)
    if not d or d.user_id != user.id:
        raise HTTPException(404, "Dataset not found")
    return d


@router.get("/fields")
def fields():
    return {"fields": list(FIELDS), "required": ["text"]}


@router.get("")
def list_datasets(user=Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(models.Dataset).where(models.Dataset.user_id == user.id).order_by(models.Dataset.id.desc())).all()
    return [ds_out(d) for d in rows]


@router.post("/upload")
async def upload(file: UploadFile = File(...), user=Depends(get_current_user), db: Session = Depends(get_db)):
    name = Path(file.filename or "upload").name
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in ("csv", "json", "jsonl"):
        raise HTTPException(415, "Only .csv, .json or .jsonl files are accepted")
    fmt = "csv" if ext == "csv" else "json"
    raw = await file.read(settings.max_upload_mb * 1024 * 1024 + 1)
    if len(raw) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"File exceeds {settings.max_upload_mb} MB limit")
    if not raw.strip():
        raise HTTPException(400, "File is empty")
    if b"\x00" in raw[:4096]:
        raise HTTPException(400, "File looks binary, not CSV/JSON text")
    try:
        cols, rows = parse_file(raw, fmt)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if not rows:
        raise HTTPException(400, "No data rows found")
    user_dir = UPLOAD_DIR / str(user.id)
    user_dir.mkdir(parents=True, exist_ok=True)
    stored = user_dir / f"{uuid.uuid4().hex}.{fmt}"
    stored.write_bytes(raw)
    mapping = suggest_mapping(cols)
    msgs = []
    if not mapping["text"]:
        msgs.append("Could not detect the comment text column — please map it manually.")
    d = models.Dataset(user_id=user.id, filename=re.sub(r"[^\w.\- ]", "_", name)[:200], file_format=fmt,
                       stored_path=str(stored), status="validated", columns=cols, column_mapping=mapping,
                       total_rows=len(rows), messages=msgs)
    db.add(d)
    db.commit()
    return {**ds_out(d), "preview": rows[:15]}


@router.get("/{ds_id}/preview")
def preview(ds_id: int, user=Depends(get_current_user), db: Session = Depends(get_db)):
    d = _own(db, user, ds_id)
    _, rows = parse_file(Path(d.stored_path).read_bytes(), d.file_format, limit=15)
    return {**ds_out(d), "preview": rows}


class ImportIn(BaseModel):
    mapping: dict[str, str | None]
    default_platform: str = "other"
    analyze: bool = True


def _analyze_bg(user_id: int, ds_id: int):
    db = SessionLocal()
    try:
        user = db.get(models.User, user_id)
        d = db.get(models.Dataset, ds_id)
        comments = db.scalars(select(models.Comment).where(models.Comment.dataset_id == ds_id,
                                                           models.Comment.analyzed.is_(False))).all()
        for i in range(0, len(comments), 200):
            analyze_comments(db, user, comments[i:i + 200])
            d.analyzed_rows = min(len(comments), i + 200)
            db.commit()
        d.analyzed_rows = db.scalar(select(func.count()).where(models.Comment.dataset_id == ds_id,
                                                               models.Comment.analyzed.is_(True)))
        d.status = "analyzed"
        db.commit()
    except Exception as e:  # noqa: BLE001
        d = db.get(models.Dataset, ds_id)
        d.status = "failed"
        d.messages = (d.messages or []) + [f"Analysis failed: {type(e).__name__}"]
        db.commit()
    finally:
        db.close()


@router.post("/{ds_id}/import")
def import_dataset(ds_id: int, body: ImportIn, bg: BackgroundTasks, user=Depends(get_current_user),
                   db: Session = Depends(get_db)):
    d = _own(db, user, ds_id)
    if d.status in ("importing", "analyzing"):
        raise HTTPException(409, "Dataset is already being processed")
    m = {k: v for k, v in body.mapping.items() if k in FIELDS and v}
    if not m.get("text"):
        raise HTTPException(422, "Map the comment text column before importing")
    bad = [v for v in m.values() if v not in d.columns]
    if bad:
        raise HTTPException(422, f"Unknown column(s): {', '.join(bad)}")
    d.status, d.column_mapping = "importing", m
    db.commit()
    _, rows = parse_file(Path(d.stored_path).read_bytes(), d.file_format)
    hashes = existing_hashes(db, user.id)
    posts: dict[str, models.Post] = {}
    imported = dupes = skipped = 0
    bad_ts = 0
    plat_default = body.default_platform if body.default_platform in ("instagram", "youtube") else "other"
    for idx, r in enumerate(rows):
        text = str(r.get(m["text"]) or "").strip()
        if not text or text.lower() in ("nan", "null", "none"):
            skipped += 1
            continue
        post_key = str(r.get(m.get("post_id", ""), "") or "").strip() or "unassigned"
        platform = str(r.get(m.get("platform", ""), "") or "").strip().lower() or plat_default
        if platform not in ("instagram", "youtube"):
            platform = plat_default
        pk = f"ds{d.id}:{post_key}"
        if pk not in posts:
            title = post_key if post_key != "unassigned" else f"{d.filename} (no post id)"
            posts[pk] = get_or_create_post(db, user.id, source="dataset", platform=platform, external_id=pk,
                                           title=f"{title}", url=post_key if post_key.startswith("http") else "",
                                           dataset_id=d.id)
        ts_raw = r.get(m.get("timestamp", ""))
        ts = parse_ts(ts_raw)
        if ts_raw and not ts:
            bad_ts += 1
        author = str(r.get(m.get("author_id", ""), "") or "").strip() or "unknown"
        # Without a comment ID, duplicates are detected by (post, author, text, timestamp)
        cid = str(r.get(m.get("comment_id", ""), "") or "").strip()
        c = store_comment(db, user.id, posts[pk], text=text, author_id=author,
                          author_name=str(r.get(m.get("author_name", ""), "") or "").strip() or author,
                          external_id=f"{post_key}:{cid}" if cid else None, published_at=ts,
                          language=(str(r.get(m.get("language", ""), "") or "").strip() or None),
                          label=(str(r.get(m.get("label", ""), "") or "").strip()[:100] or None),
                          dataset_id=d.id, existing=hashes)
        if c is None:
            dupes += 1
        else:
            imported += 1
    msgs = [f"Imported {imported} comments into {len(posts)} post group(s)."]
    if dupes:
        msgs.append(f"{dupes} duplicate rows were skipped.")
    if skipped:
        msgs.append(f"{skipped} rows had empty comment text and were skipped.")
    if bad_ts:
        msgs.append(f"{bad_ts} timestamps could not be parsed; import time used instead.")
    d.imported_rows, d.duplicate_rows, d.skipped_rows = imported, dupes, skipped
    d.total_rows, d.messages = len(rows), msgs
    d.status = "analyzing" if body.analyze and imported else "imported"
    db.commit()
    if body.analyze and imported:
        bg.add_task(_analyze_bg, user.id, d.id)
    return ds_out(d)


@router.delete("/{ds_id}")
def delete_dataset(ds_id: int, user=Depends(get_current_user), db: Session = Depends(get_db)):
    d = _own(db, user, ds_id)
    for c in db.scalars(select(models.Comment).where(models.Comment.dataset_id == d.id)):
        db.delete(c)
    for p in db.scalars(select(models.Post).where(models.Post.dataset_id == d.id)):
        db.delete(p)
    Path(d.stored_path).unlink(missing_ok=True)
    db.delete(d)
    db.commit()
    return {"message": "Dataset and its imported comments were deleted"}
