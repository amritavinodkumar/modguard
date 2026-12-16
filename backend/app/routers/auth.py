import re
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .. import models
from ..config import get_settings
from ..database import get_db
from ..security import create_access_token, get_current_user, hash_password, random_token, sha256, verify_password
from ..services.core import get_prefs, now

router = APIRouter(prefix="/api/auth", tags=["auth"])
settings = get_settings()
DEMO_EMAIL = "demo@modguard.local"


class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

    @field_validator("password")
    @classmethod
    def strong(cls, v: str) -> str:
        if not re.search(r"[A-Za-z]", v) or not re.search(r"\d", v):
            raise ValueError("Password must contain at least one letter and one number")
        return v


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


def user_out(u: models.User, db: Session) -> dict:
    accts = db.scalars(select(models.ConnectedAccount).where(models.ConnectedAccount.user_id == u.id)).all()
    return {"id": u.id, "name": u.name, "email": u.email, "auth_provider": u.auth_provider, "is_demo": u.is_demo,
            "active_mode": u.active_mode, "created_at": u.created_at.isoformat(),
            "connected": {a.platform: a.status for a in accts}}


def session(u: models.User, db: Session) -> dict:
    return {"access_token": create_access_token(u.id), "token_type": "bearer", "user": user_out(u, db)}


@router.post("/register")
def register(body: RegisterIn, db: Session = Depends(get_db)):
    email = body.email.lower()
    if email == DEMO_EMAIL:
        raise HTTPException(400, "This email is reserved")
    if db.scalar(select(models.User).where(models.User.email == email)):
        raise HTTPException(409, "An account with this email already exists")
    u = models.User(email=email, name=body.name.strip(), password_hash=hash_password(body.password))
    db.add(u)
    db.commit()
    get_prefs(db, u)
    return session(u, db)


@router.post("/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    u = db.scalar(select(models.User).where(models.User.email == body.email.lower()))
    if not u or not verify_password(body.password, u.password_hash):
        raise HTTPException(401, "Incorrect email or password")
    return session(u, db)


@router.post("/demo")
def demo_login(db: Session = Depends(get_db)):
    """Demo account with SYNTHETIC sample data. Clearly separate from real authentication."""
    from ..services.seed import ensure_demo_data
    u = db.scalar(select(models.User).where(models.User.email == DEMO_EMAIL))
    if not u:
        u = models.User(email=DEMO_EMAIL, name="Demo Creator", auth_provider="demo", is_demo=True)
        db.add(u)
        db.commit()
    ensure_demo_data(db, u)
    return session(u, db)


@router.get("/me")
def me(user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    return user_out(user, db)


class ModeIn(BaseModel):
    mode: str = Field(pattern="^(dataset|live)$")


@router.put("/mode")
def set_mode(body: ModeIn, user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    user.active_mode = body.mode
    db.commit()
    return user_out(user, db)


class ForgotIn(BaseModel):
    email: EmailStr


@router.post("/forgot-password")
def forgot(body: ForgotIn, db: Session = Depends(get_db)):
    """Always returns the same message to avoid revealing which emails exist.
    No email provider is configured in this MVP: in development the reset link is returned for testing."""
    msg = {"message": "If an account exists for that email, a reset link has been sent."}
    u = db.scalar(select(models.User).where(models.User.email == body.email.lower()))
    if u and u.password_hash:
        token = random_token()
        u.reset_token_hash, u.reset_token_expires = sha256(token), now() + timedelta(minutes=30)
        db.commit()
        if settings.is_dev:
            msg["dev_reset_link"] = f"{settings.frontend_url}/reset-password?token={token}"
    return msg


class ResetIn(BaseModel):
    token: str = Field(min_length=10)
    password: str = Field(min_length=8, max_length=128)


@router.post("/reset-password")
def reset(body: ResetIn, db: Session = Depends(get_db)):
    u = db.scalar(select(models.User).where(models.User.reset_token_hash == sha256(body.token)))
    if not u or not u.reset_token_expires or u.reset_token_expires < now():
        raise HTTPException(400, "Reset link is invalid or has expired")
    if not re.search(r"[A-Za-z]", body.password) or not re.search(r"\d", body.password):
        raise HTTPException(422, "Password must contain at least one letter and one number")
    u.password_hash = hash_password(body.password)
    u.reset_token_hash = u.reset_token_expires = None
    db.commit()
    return {"message": "Password updated. You can now sign in."}


class ExchangeIn(BaseModel):
    code: str


@router.post("/oauth-exchange")
def oauth_exchange(body: ExchangeIn, db: Session = Depends(get_db)):
    """Swap the one-time code from an OAuth login redirect for a session token."""
    row = db.get(models.LoginCode, sha256(body.code))
    if not row or row.created_at < now() - timedelta(minutes=2):
        raise HTTPException(400, "Login link expired. Please try again.")
    u = db.get(models.User, row.user_id)
    db.execute(delete(models.LoginCode).where(models.LoginCode.code_hash == row.code_hash))
    db.commit()
    return session(u, db)


class ProfileIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)


@router.put("/profile")
def update_profile(body: ProfileIn, user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    user.name = body.name.strip()
    db.commit()
    return user_out(user, db)


class PasswordIn(BaseModel):
    current_password: str = ""
    new_password: str = Field(min_length=8, max_length=128)


@router.put("/password")
def change_password(body: PasswordIn, user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.is_demo:
        raise HTTPException(403, "The demo account has no password")
    if user.password_hash and not verify_password(body.current_password, user.password_hash):
        raise HTTPException(400, "Current password is incorrect")
    user.password_hash = hash_password(body.new_password)
    db.commit()
    return {"message": "Password updated"}


@router.delete("/account")
def delete_account(user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.is_demo:
        raise HTTPException(403, "The demo account cannot be deleted")
    db.delete(user)
    db.commit()
    return {"message": "Account and all associated data deleted"}
