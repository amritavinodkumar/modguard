"""Dashboard, community health, harassment intelligence and creator preferences."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from .. import models
from ..database import get_db
from ..security import get_current_user
from ..services import analytics, patterns
from ..services.analyzer import CATEGORIES, engine_status
from ..services.core import awaiting_ai, creator_examples, get_prefs, mode_sources

router = APIRouter(prefix="/api", tags=["insights"])


def _data(db, user, scope=None):
    srcs = mode_sources(user, scope)
    comments = db.scalars(select(models.Comment).where(models.Comment.user_id == user.id,
                                                       models.Comment.source.in_(srcs))
                          .options(selectinload(models.Comment.post))).all()
    posts = db.scalars(select(models.Post).where(models.Post.user_id == user.id, models.Post.source.in_(srcs))).all()
    actions = db.scalars(select(models.ModerationAction).where(models.ModerationAction.user_id == user.id,
                                                               models.ModerationAction.source.in_(srcs))
                         .order_by(models.ModerationAction.created_at.desc())).all()
    return comments, posts, actions


@router.get("/dashboard")
def dashboard(scope: str | None = None, user=Depends(get_current_user), db: Session = Depends(get_db)):
    return {"mode": "live", **analytics.overview(*_data(db, user, scope))}


@router.get("/analytics/health")
def health(scope: str | None = None, user=Depends(get_current_user), db: Session = Depends(get_db)):
    return {"mode": "live", **analytics.health(*_data(db, user, scope))}


@router.get("/analysis/status")
def analysis_status(user=Depends(get_current_user), db: Session = Depends(get_db)):
    """How the automatic analysis is doing for this user (shown in Settings)."""
    return {**engine_status(), "awaiting_ai": awaiting_ai(db, user),
            "learned_examples": len(creator_examples(db, user))}


@router.get("/intelligence")
def intelligence(scope: str | None = None, user=Depends(get_current_user), db: Session = Depends(get_db)):
    comments, _, _ = _data(db, user, scope)
    return {"mode": "live", **patterns.analyze_patterns(comments)}


class PrefsIn(BaseModel):
    strictness: str = Field(pattern="^(relaxed|balanced|strict)$")
    filtered_categories: list[str]
    allow_sarcasm: bool
    allow_criticism: bool
    blocked_terms: list[str] = Field(max_length=500)
    preferred_actions: dict[str, str]
    manual_review: str = Field(pattern="^(flagged|high_only|minimal)$")
    languages: list[str] = ["en", "ta"]

    @field_validator("filtered_categories")
    @classmethod
    def cats(cls, v):
        return [c for c in v if c in CATEGORIES]

    @field_validator("blocked_terms")
    @classmethod
    def terms(cls, v):
        seen, out = set(), []
        for t in v:
            t = t.strip()[:80]
            if t and t.lower() not in seen:
                seen.add(t.lower())
                out.append(t)
        return out

    @field_validator("preferred_actions")
    @classmethod
    def acts(cls, v):
        return {k: a for k, a in v.items() if k in CATEGORIES and a in {"approve", "review", "hide", "reject"}}


def prefs_out(p: models.Preference) -> dict:
    return {"strictness": p.strictness, "filtered_categories": p.filtered_categories, "allow_sarcasm": p.allow_sarcasm,
            "allow_criticism": p.allow_criticism, "blocked_terms": p.blocked_terms,
            "preferred_actions": p.preferred_actions, "manual_review": p.manual_review, "languages": p.languages,
            "updated_at": p.updated_at.isoformat() if p.updated_at else None}


@router.get("/preferences")
def get_preferences(user=Depends(get_current_user), db: Session = Depends(get_db)):
    return prefs_out(get_prefs(db, user))


@router.put("/preferences")
def save_preferences(body: PrefsIn, user=Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_prefs(db, user)
    for k, v in body.model_dump().items():
        setattr(p, k, v)
    db.commit()
    return prefs_out(p)
