"""One-time cleanup after demo mode and dataset uploads were removed.

Deletes the old demo account, synthetic sample comments and uploaded-dataset rows (plus their uploaded files)
so only data fetched from connected Instagram / YouTube accounts remains. Safe to run on every start.
"""
import logging
import os

from sqlalchemy import delete, or_, select

from .. import models
from ..database import SessionLocal

OFFLINE_SOURCES = ("sample", "dataset")
log = logging.getLogger("modguard.cleanup")


def purge_offline_data() -> None:
    db = SessionLocal()
    try:
        demo_ids = list(db.scalars(select(models.User.id).where(or_(models.User.is_demo.is_(True),
                                                                      models.User.auth_provider == "demo"))))
        paths = list(db.scalars(select(models.Dataset.stored_path)))
        n = db.execute(delete(models.ModerationAction).where(or_(models.ModerationAction.source.in_(OFFLINE_SOURCES),
                                                                 models.ModerationAction.user_id.in_(demo_ids)))).rowcount
        n += db.execute(delete(models.Comment).where(or_(models.Comment.source.in_(OFFLINE_SOURCES),
                                                         models.Comment.user_id.in_(demo_ids)))).rowcount
        n += db.execute(delete(models.Post).where(or_(models.Post.source.in_(OFFLINE_SOURCES),
                                                      models.Post.user_id.in_(demo_ids)))).rowcount
        n += db.execute(delete(models.Dataset)).rowcount
        if demo_ids:
            for m in (models.Preference, models.ConnectedAccount, models.LoginCode):
                db.execute(delete(m).where(m.user_id.in_(demo_ids)))
            n += db.execute(delete(models.User).where(models.User.id.in_(demo_ids))).rowcount
        db.execute(models.User.__table__.update().where(models.User.active_mode != "live").values(active_mode="live"))
        db.commit()
        for path in paths:
            try:
                if path and os.path.isfile(path):
                    os.remove(path)
            except OSError:
                pass
        if n:
            log.info("Removed %d demo/sample/dataset rows (live-account data only from now on).", n)
    finally:
        db.close()
