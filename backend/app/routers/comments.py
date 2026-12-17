"""Comments, posts, analysis and moderation queue."""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from .. import models
from ..database import get_db
from ..security import get_current_user
from ..services import analyzer
from ..services.core import analyze_comments, capabilities, execute_action, get_prefs, mode_sources
from ..services.platforms import PlatformError
from ..services.seed import load_sample

router = APIRouter(prefix="/api", tags=["comments"])


def comment_out(c: models.Comment) -> dict:
    return {
        "id": c.id, "comment_id": c.external_id or str(c.id), "text": c.text, "author_id": c.author_id,
        "author_name": c.author_name, "platform": c.platform, "source": c.source, "post_id": c.post_id,
        "post_title": c.post.title if c.post else "", "post_url": c.post.url if c.post else "",
        "published_at": (c.published_at or c.created_at).isoformat(), "status": c.status, "language": c.language,
        "dataset_label": c.dataset_label, "analyzed": c.analyzed, "sentiment": c.sentiment, "category": c.category,
        "severity": c.severity, "confidence": c.confidence, "explanation": c.explanation,
        "recommended_action": c.recommended_action, "requires_human_review": c.requires_review, "flagged": c.flagged,
        "signals": c.signals or [], "detected_language": c.detected_language, "engine": c.analysis_engine,
        "capabilities": capabilities(c),
    }


def _q(user, scope: str | None):
    q = select(models.Comment).where(models.Comment.user_id == user.id).options(selectinload(models.Comment.post))
    if scope != "all":
        q = q.where(models.Comment.source.in_(mode_sources(user)))
    return q


@router.get("/comments")
def list_comments(
    user=Depends(get_current_user), db: Session = Depends(get_db),
    post_id: int | None = None, sentiment: str | None = None, category: str | None = None, severity: str | None = None,
    status: str | None = None, platform: str | None = None, flagged: bool | None = None, search: str | None = None,
    queue: bool = False, scope: str | None = None, sort: str = "risk",
    limit: int = Query(50, le=500), offset: int = 0,
):
    q = _q(user, scope)
    if post_id:
        q = q.where(models.Comment.post_id == post_id)
    for col, val in ((models.Comment.sentiment, sentiment), (models.Comment.category, category),
                     (models.Comment.severity, severity), (models.Comment.status, status), (models.Comment.platform, platform)):
        if val:
            q = q.where(col.in_(val.split(",")))
    if flagged is not None:
        q = q.where(models.Comment.flagged.is_(flagged))
    if queue:  # moderation queue: flagged and not yet decided
        q = q.where(models.Comment.flagged.is_(True), models.Comment.status == "pending")
    if search:
        s = f"%{search.strip()[:100]}%"
        q = q.where(or_(models.Comment.text.ilike(s), models.Comment.author_name.ilike(s)))
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    sev_rank = func.coalesce(func.instr("nonelowmediumhighcritical", models.Comment.severity), 0)
    if sort == "risk":
        q = q.order_by(sev_rank.desc(), models.Comment.confidence.desc(), models.Comment.id.desc())
    elif sort == "oldest":
        q = q.order_by(models.Comment.published_at.asc())
    else:
        q = q.order_by(models.Comment.published_at.desc(), models.Comment.id.desc())
    rows = db.scalars(q.limit(limit).offset(offset)).all()
    return {"total": total, "items": [comment_out(c) for c in rows]}


@router.get("/posts")
def list_posts(user=Depends(get_current_user), db: Session = Depends(get_db), scope: str | None = None):
    q = select(models.Post).where(models.Post.user_id == user.id)
    if scope != "all":
        q = q.where(models.Post.source.in_(mode_sources(user)))
    posts = db.scalars(q.order_by(models.Post.created_at.desc())).all()
    counts = dict(db.execute(select(models.Comment.post_id, func.count()).where(models.Comment.user_id == user.id)
                             .group_by(models.Comment.post_id)).all())
    flagged = dict(db.execute(select(models.Comment.post_id, func.count()).where(models.Comment.user_id == user.id,
                                                                                models.Comment.flagged.is_(True))
                              .group_by(models.Comment.post_id)).all())
    pending = dict(db.execute(select(models.Comment.post_id, func.count()).where(models.Comment.user_id == user.id,
                                                                                models.Comment.analyzed.is_(False))
                              .group_by(models.Comment.post_id)).all())
    return [{"id": p.id, "title": p.title, "url": p.url, "platform": p.platform, "source": p.source,
             "thumbnail": p.thumbnail, "comments": counts.get(p.id, 0), "flagged": flagged.get(p.id, 0),
             "unanalyzed": pending.get(p.id, 0), "created_at": p.created_at.isoformat()} for p in posts]


@router.post("/sample/load")
def load_sample_comments(user=Depends(get_current_user), db: Session = Depends(get_db)):
    return load_sample(db, user)


class AnalyzeIn(BaseModel):
    post_id: int | None = None
    dataset_id: int | None = None
    comment_ids: list[int] | None = None
    only_unanalyzed: bool = False
    limit: int = Field(1000, ge=1, le=5000)


@router.post("/analyze")
def analyze(body: AnalyzeIn, user=Depends(get_current_user), db: Session = Depends(get_db)):
    q = select(models.Comment).where(models.Comment.user_id == user.id)
    if body.comment_ids:
        q = q.where(models.Comment.id.in_(body.comment_ids))
    if body.post_id:
        q = q.where(models.Comment.post_id == body.post_id)
    if body.dataset_id:
        q = q.where(models.Comment.dataset_id == body.dataset_id)
    if body.only_unanalyzed:
        q = q.where(models.Comment.analyzed.is_(False))
    comments = db.scalars(q.limit(body.limit)).all()
    res = analyze_comments(db, user, comments)
    if body.dataset_id:
        ds = db.get(models.Dataset, body.dataset_id)
        if ds and ds.user_id == user.id:
            ds.analyzed_rows = db.scalar(select(func.count()).where(models.Comment.dataset_id == ds.id,
                                                                    models.Comment.analyzed.is_(True)))
            ds.status = "analyzed"
            db.commit()
    return res


class TextIn(BaseModel):
    texts: list[str] = Field(min_length=1, max_length=50)


@router.post("/analyze/text")
def analyze_text(body: TextIn, user=Depends(get_current_user), db: Session = Depends(get_db)):
    """Ad-hoc analysis (playground). Nothing is stored."""
    prefs = get_prefs(db, user)
    items = [{"id": str(i), "text": t[:2000]} for i, t in enumerate(body.texts) if t.strip()]
    results, engine, warnings = analyzer.analyze_batch(items, prefs)
    out = []
    for it in items:
        r = results[it["id"]]
        out.append({"comment_id": it["id"], "comment_text": it["text"], "sentiment": r["sentiment"],
                    "category": r["category"], "severity": r["severity"], "confidence": r["confidence"],
                    "explanation": r["explanation"], "recommended_action": r["recommended_action"],
                    "requires_human_review": r["requires_human_review"], "language": r.get("language"),
                    "signals": r.get("signals", []), "engine": r["engine"]})
    return {"engine": engine, "warnings": warnings, "results": out}


@router.get("/engine")
def engine(user=Depends(get_current_user)):
    return analyzer.engine_status()


class ActionIn(BaseModel):
    comment_ids: list[int] = Field(min_length=1, max_length=500)
    action: str = Field(pattern="^(approve|hide|unhide|hold|reject|delete|restore|remove)$")
    confirm: bool = False


@router.post("/moderation/actions")
def moderate(body: ActionIn, user=Depends(get_current_user), db: Session = Depends(get_db)):
    if not body.confirm:
        raise HTTPException(400, "Moderation actions must be explicitly confirmed (confirm=true).")
    comments = db.scalars(select(models.Comment).where(models.Comment.user_id == user.id,
                                                       models.Comment.id.in_(body.comment_ids))).all()
    if not comments:
        raise HTTPException(404, "No matching comments")
    live = [c for c in comments if c.source in ("instagram", "youtube")]
    if len(live) > 50:
        raise HTTPException(400, "Bulk actions on live platform comments are limited to 50 at a time to respect API limits.")
    ok, failed = [], []
    for c in comments:
        try:
            rec = execute_action(db, user, c, body.action)
            ok.append({"comment_id": c.id, "status": c.status, "execution": rec.execution, "message": rec.message})
        except PlatformError as e:
            failed.append({"comment_id": c.id, "error": e.message})
    return {"succeeded": ok, "failed": failed}


@router.get("/moderation/history")
def history(user=Depends(get_current_user), db: Session = Depends(get_db), action: str | None = None,
            platform: str | None = None, search: str | None = None, limit: int = Query(100, le=500), offset: int = 0):
    q = select(models.ModerationAction).where(models.ModerationAction.user_id == user.id)
    if action:
        q = q.where(models.ModerationAction.action == action)
    if platform:
        q = q.where(models.ModerationAction.platform == platform)
    if search:
        q = q.where(models.ModerationAction.comment_text.ilike(f"%{search[:100]}%"))
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.scalars(q.order_by(models.ModerationAction.created_at.desc(), models.ModerationAction.id.desc())
                      .limit(limit).offset(offset)).all()
    return {"total": total, "items": [{
        "id": r.id, "comment_id": r.comment_id, "action": r.action, "platform": r.platform, "source": r.source,
        "previous_status": r.previous_status, "new_status": r.new_status, "execution": r.execution,
        "restorable": r.restorable, "restored": r.restored, "message": r.message, "comment_text": r.comment_text,
        "author_name": r.author_name, "category": r.category, "severity": r.severity,
        "ai_recommendation": r.ai_recommendation, "created_at": r.created_at.isoformat()} for r in rows]}
