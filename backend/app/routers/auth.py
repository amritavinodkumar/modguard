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
from ..services.mailer import send_email

router = APIRouter(prefix="/api/auth", tags=["auth"])
settings = get_settings()


USERNAME_RE = re.compile(r"^[a-z0-9](?:[a-z0-9._]{1,28}[a-z0-9])$")
USERNAME_RULE = "Username must be 3-30 characters: letters, numbers, dots or underscores (not at the start or end)"


def clean_username(v: str | None) -> str | None:
    v = (v or "").strip().lstrip("@").lower()
    if not v:
        return None
    if not USERNAME_RE.match(v) or "@" in v:
        raise ValueError(USERNAME_RULE)
    return v


def find_user(db: Session, identifier: str) -> models.User | None:
    """Look a user up by email or username (case-insensitive)."""
    ident = identifier.strip().lower()
    if not ident:
        return None
    if "@" in ident and not ident.startswith("@"):
        return db.scalar(select(models.User).where(models.User.email == ident))
    return db.scalar(select(models.User).where(models.User.username == ident.lstrip("@")))


class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    email: EmailStr
    username: str | None = None
    password: str = Field(min_length=8, max_length=128)

    _u = field_validator("username")(classmethod(lambda cls, v: clean_username(v)))

    @field_validator("password")
    @classmethod
    def strong(cls, v: str) -> str:
        if not re.search(r"[A-Za-z]", v) or not re.search(r"\d", v):
            raise ValueError("Password must contain at least one letter and one number")
        return v


class LoginIn(BaseModel):
    identifier: str = Field("", max_length=255)  # email address or username
    email: str = Field("", max_length=255)       # accepted for older clients
    password: str = Field(min_length=1, max_length=128)


def user_out(u: models.User, db: Session) -> dict:
    accts = db.scalars(select(models.ConnectedAccount).where(models.ConnectedAccount.user_id == u.id)).all()
    return {"id": u.id, "name": u.name, "email": u.email, "username": u.username, "has_password": bool(u.password_hash),
            "auth_provider": u.auth_provider,
            "created_at": u.created_at.isoformat(),
            "connected": {a.platform: a.status for a in accts}}


def session(u: models.User, db: Session) -> dict:
    return {"access_token": create_access_token(u.id), "token_type": "bearer", "user": user_out(u, db)}


@router.post("/register")
def register(body: RegisterIn, db: Session = Depends(get_db)):
    email = body.email.lower()
    if db.scalar(select(models.User).where(models.User.email == email)):
        raise HTTPException(409, "An account with this email already exists")
    if body.username and db.scalar(select(models.User).where(models.User.username == body.username)):
        raise HTTPException(409, "That username is taken")
    u = models.User(email=email, username=body.username, name=body.name.strip(), password_hash=hash_password(body.password))
    db.add(u)
    db.commit()
    get_prefs(db, u)
    return session(u, db)


@router.post("/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    u = find_user(db, body.identifier or body.email)
    if not u or not verify_password(body.password, u.password_hash):
        if u and not u.password_hash:
            raise HTTPException(401, f"This account has no password yet. Sign in with {u.auth_provider.title()} once, "
                                     "then add a password in Settings → Sign-in details.")
        raise HTTPException(401, "Incorrect email/username or password")
    return session(u, db)


@router.get("/me")
def me(user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    return user_out(user, db)


class ForgotIn(BaseModel):
    email: str = Field(min_length=1, max_length=255)  # email address or username


@router.post("/forgot-password")
def forgot(body: ForgotIn, db: Session = Depends(get_db)):
    """Always returns the same message to avoid revealing which accounts exist. The link is emailed when SMTP is
    configured; in local development without SMTP it is returned in the response instead, for testing."""
    msg = {"message": "If an account exists for that email, a reset link has been sent."}
    u = find_user(db, body.email)
    if u and u.password_hash and (u.email or settings.is_dev):
        token = random_token()
        u.reset_token_hash, u.reset_token_expires = sha256(token), now() + timedelta(minutes=30)
        db.commit()
        link = f"{settings.frontend_url}/reset-password?token={token}"
        sent = bool(u.email) and send_email(
            u.email, "Reset your MODGUARD password",
            f"Hi {u.name},\n\nSomeone asked to reset the password for your MODGUARD account. "
            f"Open this link within 30 minutes to choose a new one:\n\n{link}\n\n"
            "If this wasn't you, ignore this email; your password stays the same.\n\n— MODGUARD")
        if settings.is_dev and not sent:
            msg["dev_reset_link"] = link  # local development without an email provider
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
    username: str | None = None   # omitted = unchanged; "" = remove
    email: EmailStr | None = None  # omitted = unchanged

    _u = field_validator("username")(classmethod(lambda cls, v: v if v is None else (clean_username(v) or "")))


@router.put("/profile")
def update_profile(body: ProfileIn, user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    user.name = body.name.strip()
    if body.username is not None and body.username != (user.username or ""):
        if body.username and db.scalar(select(models.User).where(models.User.username == body.username, models.User.id != user.id)):
            raise HTTPException(409, "That username is taken")
        user.username = body.username or None
    if body.email is not None and body.email.lower() != (user.email or ""):
        if db.scalar(select(models.User).where(models.User.email == body.email.lower(), models.User.id != user.id)):
            raise HTTPException(409, "Another MODGUARD account already uses this email")
        user.email = body.email.lower()
    if not user.username and not user.email and user.password_hash:
        raise HTTPException(422, "Keep an email or a username so you can sign in with your password")
    db.commit()
    return user_out(user, db)


class PasswordIn(BaseModel):
    current_password: str = ""
    new_password: str = Field(min_length=8, max_length=128)


@router.put("/password")
def change_password(body: PasswordIn, user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.password_hash and not verify_password(body.current_password, user.password_hash):
        raise HTTPException(400, "Current password is incorrect")
    if not re.search(r"[A-Za-z]", body.new_password) or not re.search(r"\d", body.new_password):
        raise HTTPException(422, "Password must contain at least one letter and one number")
    if not user.email and not user.username:
        raise HTTPException(422, "Add an email or a username first, so you have something to sign in with")
    user.password_hash = hash_password(body.new_password)
    db.commit()
    return {"message": "Password updated"}


@router.delete("/account")
def delete_account(user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(user)
    db.commit()
    return {"message": "Account and all associated data deleted"}
