"""Load SYNTHETIC sample comments (demo mode)."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models
from . import sample
from .core import analyze_comments, get_prefs
from .ingest import existing_hashes, get_or_create_post, store_comment


def load_sample(db: Session, user: models.User, analyze: bool = True) -> dict:
    get_prefs(db, user)
    posts = {p["key"]: get_or_create_post(db, user.id, source="sample", platform=p["platform"], external_id=p["key"],
                                          title=p["title"], url=p["url"]) for p in sample.POSTS}
    hashes = existing_hashes(db, user.id)
    new = []
    for row in sample.build_sample():
        c = store_comment(db, user.id, posts[row["post_key"]], text=row["text"], author_id=row["author_id"],
                          author_name=row["author_name"], external_id=row["external_id"],
                          published_at=row["timestamp"], existing=hashes)
        if c:
            new.append(c)
    db.commit()
    res = {"imported": len(new), "duplicates": len(sample.COMMENTS) - len(new)}
    if analyze and new:
        res.update(analyze_comments(db, user, new))
    return res


def ensure_demo_data(db: Session, user: models.User):
    has = db.scalar(select(models.Comment.id).where(models.Comment.user_id == user.id).limit(1))
    if not has:
        load_sample(db, user)
        # Seed a few historical decisions so history/analytics are not empty in the demo.
        from .core import execute_action
        flagged = db.scalars(select(models.Comment).where(models.Comment.user_id == user.id,
                                                          models.Comment.category.in_(["spam"]))).all()
        for c in flagged[:3]:
            execute_action(db, user, c, "hide")
