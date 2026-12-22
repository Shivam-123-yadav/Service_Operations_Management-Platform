import base64
import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from database import get_db
from models import JobSheet, RevokedToken, User


JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")
if not JWT_SECRET_KEY:
    raise RuntimeError("Set JWT_SECRET_KEY to a long, random value before starting the API.")
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_LIFETIME = timedelta(hours=24)
REFRESH_TOKEN_LIFETIME = timedelta(days=7)
PBKDF2_ITERATIONS = 720_000
BRANCH_NAMES = ("Andheri", "Thane", "Dadar", "Vashi")
bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    salt = secrets.token_urlsafe(12)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), salt.encode(), PBKDF2_ITERATIONS
    )
    encoded_digest = base64.b64encode(digest).decode("ascii")
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${encoded_digest}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, iteration_text, salt, expected = encoded.split("$", 3)
        iterations = int(iteration_text)
        if algorithm != "pbkdf2_sha256" or not 1 <= iterations <= 2_000_000:
            return False
        actual = base64.b64encode(
            hashlib.pbkdf2_hmac(
                "sha256", password.encode(), salt.encode(), iterations
            )
        ).decode("ascii")
        return hmac.compare_digest(actual, expected)
    except (AttributeError, TypeError, ValueError):
        return False


def make_token(user: User, token_type: str, lifetime: timedelta) -> str:
    now = datetime.now(timezone.utc)
    claims = {
        "token_type": token_type,
        "user_id": user.id,
        "jti": uuid4().hex,
        "iat": now,
        "exp": now + lifetime,
    }
    return jwt.encode(claims, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    claims = decode_token(credentials.credentials)
    if claims.get("token_type") != "access":
        raise HTTPException(status_code=401, detail="Invalid access token.")
    if db.get(RevokedToken, claims.get("jti")) is not None:
        raise HTTPException(status_code=401, detail="Token has been revoked.")
    user = db.get(User, claims.get("user_id"))
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="User is inactive or unavailable.")
    return user


def require_read_access(user: User) -> None:
    if user.role not in {"admin", "branch_user", "viewer"}:
        raise HTTPException(status_code=403, detail="You do not have permission.")


def require_write_access(user: User) -> None:
    require_read_access(user)
    if user.role == "viewer":
        raise HTTPException(status_code=403, detail="Viewers have read-only access.")


def check_job_access(user: User, job, method: str) -> None:
    require_read_access(user)
    if user.role == "admin" or user.role == "viewer":
        if user.role == "viewer" and method not in {"GET", "HEAD", "OPTIONS"}:
            raise HTTPException(status_code=403, detail="Viewers have read-only access.")
        return
    if method == "DELETE":
        raise HTTPException(status_code=403, detail="Branch users cannot delete jobs.")
    if not user.branch:
        raise HTTPException(status_code=403, detail="User has no assigned branch.")
    if user.branch != "Andheri" and job.branch != user.branch:
        raise HTTPException(status_code=403, detail="Job belongs to another branch.")


def visible_jobs_query(query, user: User):
    require_read_access(user)
    if (
        user.role not in {"admin", "viewer"}
        and user.branch
        and user.branch != "Andheri"
    ):
        query = query.filter(JobSheet.branch == user.branch)
    return query


def revoke_refresh_token(db: Session, token: str) -> None:
    claims = decode_token(token)
    if claims.get("token_type") != "refresh":
        raise ValueError("Refresh token required.")
    jti = claims.get("jti")
    if not jti:
        raise ValueError("Token identifier is missing.")
    expires_at = datetime.fromtimestamp(claims["exp"], tz=timezone.utc).replace(
        tzinfo=None
    )
    if db.get(RevokedToken, jti) is None:
        db.add(RevokedToken(jti=jti, expires_at=expires_at))
        db.commit()
