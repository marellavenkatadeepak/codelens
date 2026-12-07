import base64
from datetime import datetime, timedelta, timezone
import hashlib
import os
import secrets

import bcrypt
from cryptography.fernet import Fernet
import jwt
from fastapi import Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from .config import settings
from .database import get_db
from .models import User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)
ACCESS_COOKIE = "codelens_token"
CSRF_COOKIE = "codelens_csrf"
CREDENTIALS_ERROR = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Could not validate credentials",
    headers={"WWW-Authenticate": "Bearer"},
)


def _password_bytes(password: str) -> bytes:
    # bcrypt has a 72-byte limit; the schema enforces this, but truncate defensively.
    return password.encode("utf-8")[:72]


def hash_password(password: str) -> str:
    return bcrypt.hashpw(_password_bytes(password), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(_password_bytes(password), hashed.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def create_access_token(subject: int | str, expires_delta: timedelta | None = None) -> str:
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta or timedelta(minutes=settings.access_token_expire_minutes))
    payload = {"sub": str(subject), "iat": now, "exp": expire}
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def decode_access_token(token: str) -> str | None:
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
        subject = payload.get("sub")
        return str(subject) if subject else None
    except jwt.PyJWTError:
        return None


def create_oauth_state(user_id: int | None = None) -> str:
    """Short-lived CSRF token for the GitHub OAuth redirect.

    When user_id is present, the callback links the GitHub account to that user
    instead of creating a new one.
    """
    now = datetime.now(timezone.utc)
    payload: dict[str, str] = {
        "nonce": secrets.token_urlsafe(24),
        "iat": now,
        "exp": now + timedelta(minutes=10),
    }
    if user_id is not None:
        payload["uid"] = str(user_id)
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def decode_oauth_state(state: str) -> dict | None:
    try:
        return jwt.decode(state, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None


def _fernet() -> Fernet:
    key = base64.urlsafe_b64encode(hashlib.sha256(settings.jwt_secret.encode("utf-8")).digest())
    return Fernet(key)


def encrypt_secret(value: str) -> str:
    """Encrypt provider tokens at rest using a key derived from JWT_SECRET."""
    return _fernet().encrypt(value.encode("utf-8")).decode("utf-8")


def decrypt_secret(value: str) -> str:
    return _fernet().decrypt(value.encode("utf-8")).decode("utf-8")


def cookie_secure() -> bool:
    """Mark cookies Secure in production (Vercel) or when explicitly requested."""
    return os.getenv("COOKIE_SECURE", "").lower() in {"1", "true", "yes"} or bool(os.getenv("VERCEL"))


def set_auth_cookies(response: Response, access_token: str) -> None:
    """Store the session JWT in an httpOnly cookie and issue a CSRF token."""
    max_age = settings.access_token_expire_minutes * 60
    response.set_cookie(
        ACCESS_COOKIE,
        access_token,
        max_age=max_age,
        httponly=True,
        samesite="lax",
        secure=cookie_secure(),
        path="/",
    )
    response.set_cookie(
        CSRF_COOKIE,
        secrets.token_urlsafe(32),
        max_age=max_age,
        httponly=False,
        samesite="lax",
        secure=cookie_secure(),
        path="/",
    )


def clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(ACCESS_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")


def get_current_user(
    request: Request,
    token: str | None = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    token = token or request.cookies.get(ACCESS_COOKIE)
    subject = decode_access_token(token) if token else None
    if not subject or not subject.isdigit():
        raise CREDENTIALS_ERROR
    user = db.get(User, int(subject))
    if not user:
        raise CREDENTIALS_ERROR
    return user
