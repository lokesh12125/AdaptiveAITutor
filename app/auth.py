"""
app/auth.py
-----------
Authentication and role-based access for the API.

* Users sign in with POST /api/auth/login and receive a signed bearer token
  (JWT, HS256). Every protected endpoint checks it.
* Roles are ordered: student < teacher < admin. A route that needs "teacher"
  also admits admins. The role is read from the database on every request, so
  deactivating a user or changing a role takes effect immediately.
* Changing a password invalidates every token issued before the change.
* Repeated failed logins for the same username and client are locked out for
  a while (LOGIN_MAX_ATTEMPTS / LOGIN_LOCKOUT_SECONDS).
* With AUTH_ENABLED=false every caller is treated as an administrator (local
  experiments only).
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
import secrets
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

logger = logging.getLogger("ExplainGrade.auth")

ROLES = ("student", "teacher", "admin")
ROLE_LEVEL = {"student": 1, "teacher": 2, "admin": 3}
MIN_PASSWORD_LENGTH = 10
_WEAK_PASSWORDS = {
    "password", "password1", "password123", "1234567890", "qwertyuiop", "admin123", "admin12345",
    "teacher123", "student123", "explaingrade", "letmein123",
}
_JWT_ALGORITHM = "HS256"
_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class Principal:
    """The caller of a request."""

    id: Optional[str]
    username: str
    role: str
    display_name: str
    anonymous: bool = False

    def at_least(self, role: str) -> bool:
        return ROLE_LEVEL.get(self.role, 0) >= ROLE_LEVEL[role]

    def to_dict(self) -> dict:
        return {"id": self.id, "username": self.username, "role": self.role,
                "display_name": self.display_name, "anonymous": self.anonymous}


ANONYMOUS_ADMIN = Principal(None, "local", "admin", "Local user (auth disabled)", anonymous=True)


# ─────────────────────────────────────────────
# Passwords
# ─────────────────────────────────────────────

def hash_password(password: str) -> str:
    import bcrypt

    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("ascii")


def verify_password(stored_hash: str, password: str) -> bool:
    if not stored_hash or password is None:
        return False
    if stored_hash.startswith("$2"):
        import bcrypt

        try:
            return bcrypt.checkpw(password.encode("utf-8"), stored_hash.encode("ascii"))
        except ValueError:
            return False
    # Legacy unsalted SHA-256 hashes from very old databases.
    return hmac.compare_digest(stored_hash, hashlib.sha256(password.encode("utf-8")).hexdigest())


def password_problem(password: str) -> Optional[str]:
    """Why a new password is unacceptable, or None."""
    if len(password or "") < MIN_PASSWORD_LENGTH:
        return f"Use at least {MIN_PASSWORD_LENGTH} characters."
    if password.lower() in _WEAK_PASSWORDS:
        return "This password is too common."
    return None


# ─────────────────────────────────────────────
# Tokens
# ─────────────────────────────────────────────

_secret_lock = threading.Lock()
_secret_cache: dict = {}


def _jwt_secret() -> str:
    from config import get_settings

    settings = get_settings()
    if settings.secret_key and len(settings.secret_key) >= 32:
        return settings.secret_key
    path = Path(settings.data_dir) / ".jwt_secret"
    with _secret_lock:
        cached = _secret_cache.get(str(path))
        if cached:
            return cached
        if path.exists():
            secret = path.read_text(encoding="utf-8").strip()
        else:
            secret = secrets.token_urlsafe(48)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(secret, encoding="utf-8")
            os.chmod(path, 0o600)
            if settings.secret_key:
                logger.warning("SECRET_KEY is shorter than 32 characters; using a generated secret instead.")
        _secret_cache[str(path)] = secret
        return secret


def password_version(user) -> int:
    """Changes whenever the password changes; tokens carry it and must match."""
    changed = getattr(user, "password_changed_at", None)
    if changed is None:
        return 0
    if changed.tzinfo is None:
        changed = changed.replace(tzinfo=timezone.utc)
    return int(changed.timestamp() * 1000)


def create_access_token(user) -> tuple:
    """(token, expires_in_seconds) for a User row."""
    import jwt
    from config import get_settings

    minutes = get_settings().access_token_minutes
    now = datetime.now(timezone.utc)
    claims = {
        "sub": user.id,
        "role": user.role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=minutes)).timestamp()),
        "jti": secrets.token_hex(8),
        "pwv": password_version(user),
    }
    return jwt.encode(claims, _jwt_secret(), algorithm=_JWT_ALGORITHM), minutes * 60


def decode_token(token: str) -> dict:
    import jwt

    return jwt.decode(token, _jwt_secret(), algorithms=[_JWT_ALGORITHM], options={"require": ["sub", "exp", "iat"]})


# ─────────────────────────────────────────────
# Login throttling
# ─────────────────────────────────────────────

class LoginThrottle:
    """Locks out a (username, client) pair after repeated failures."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._failures: dict = {}

    def retry_after(self, key: tuple, now: Optional[float] = None) -> int:
        from config import get_settings

        now = now if now is not None else time.monotonic()
        with self._lock:
            entry = self._failures.get(key)
            if not entry:
                return 0
            count, last = entry
            window = get_settings().login_lockout_seconds
            if now - last > window:
                self._failures.pop(key, None)
                return 0
            if count >= get_settings().login_max_attempts:
                return int(window - (now - last)) + 1
            return 0

    def failed(self, key: tuple, now: Optional[float] = None) -> None:
        now = now if now is not None else time.monotonic()
        with self._lock:
            count, _ = self._failures.get(key, (0, now))
            self._failures[key] = (count + 1, now)

    def succeeded(self, key: tuple) -> None:
        with self._lock:
            self._failures.pop(key, None)

    def reset(self) -> None:
        with self._lock:
            self._failures.clear()


login_throttle = LoginThrottle()


def authenticate(username: str, password: str, client: str):
    """Return the User for valid credentials; raise HTTPException otherwise."""
    from database.repository import Repository

    key = ((username or "").strip().lower(), client)
    wait = login_throttle.retry_after(key)
    if wait:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many failed sign-in attempts. Try again in {wait} seconds.",
            headers={"Retry-After": str(wait)},
        )
    user = Repository.get_user_by_username((username or "").strip())
    if user is None or not user.is_active or not verify_password(user.password_hash, password):
        login_throttle.failed(key)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password.")
    login_throttle.succeeded(key)
    return user


# ─────────────────────────────────────────────
# Dependencies
# ─────────────────────────────────────────────

def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail,
                         headers={"WWW-Authenticate": "Bearer"})


def get_current_principal(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
) -> Principal:
    import jwt
    from config import get_settings
    from database.repository import Repository

    if not get_settings().auth_enabled:
        return ANONYMOUS_ADMIN
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _unauthorized("Sign in required.")
    try:
        claims = decode_token(credentials.credentials)
    except jwt.ExpiredSignatureError as exc:
        raise _unauthorized("Session expired. Sign in again.") from exc
    except jwt.InvalidTokenError as exc:
        raise _unauthorized("Invalid token.") from exc

    user = Repository.get_user_by_id(claims["sub"])
    if user is None or not user.is_active:
        raise _unauthorized("Account not found or disabled.")
    if claims.get("pwv", 0) != password_version(user):
        raise _unauthorized("Password changed. Sign in again.")
    return Principal(user.id, user.username, user.role, user.display_name)


def require_role(role: str):
    """Dependency admitting callers with at least `role`."""
    if role not in ROLE_LEVEL:
        raise ValueError(f"Unknown role {role}")

    def dependency(principal: Principal = Depends(get_current_principal)) -> Principal:
        if not principal.at_least(role):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=f"This requires the {role} role.")
        return principal

    dependency.__name__ = f"require_{role}"
    return dependency


require_student = require_role("student")
require_teacher = require_role("teacher")
require_admin = require_role("admin")


# ─────────────────────────────────────────────
# Bootstrap
# ─────────────────────────────────────────────

DEMO_ACCOUNTS = (
    ("admin", "admin123", "System Admin", "admin"),
    ("teacher", "teacher123", "Demo Teacher", "teacher"),
    ("student", "student123", "Demo Student", "student"),
)


def ensure_initial_users() -> None:
    """On an empty user table, create the first admin (or demo accounts if asked)."""
    from config import get_settings
    from database.repository import Repository

    settings = get_settings()
    if Repository.count_users() > 0:
        _warn_about_demo_passwords()
        return
    if settings.seed_demo_users:
        for username, password, name, role in DEMO_ACCOUNTS:
            Repository.create_user(username, hash_password(password), name, role)
        logger.warning("Created demo accounts with published passwords (SEED_DEMO_USERS=true). Do not use in production.")
        return

    password = settings.admin_password
    if password and password_problem(password):
        logger.warning("ADMIN_PASSWORD is weak: %s", password_problem(password))
    generated = not password
    if generated:
        password = secrets.token_urlsafe(12)
    Repository.create_user(settings.admin_username, hash_password(password), "Administrator", "admin")
    if generated:
        path = Path(settings.data_dir) / "initial_admin_password.txt"
        path.write_text(f"username: {settings.admin_username}\npassword: {password}\n", encoding="utf-8")
        os.chmod(path, 0o600)
        logger.warning("Created admin account '%s'. Its generated password is in %s — "
                       "sign in, change it, then delete that file.", settings.admin_username, path)
    else:
        logger.info("Created admin account '%s' from ADMIN_PASSWORD.", settings.admin_username)


def demo_password_accounts() -> list:
    """Usernames still using one of the published demo passwords."""
    from database.repository import Repository

    weak = []
    for user in Repository.get_all_users():
        for username, password, _, _ in DEMO_ACCOUNTS:
            if user.username == username and user.is_active and verify_password(user.password_hash, password):
                weak.append(username)
    return weak


def _warn_about_demo_passwords() -> None:
    weak = demo_password_accounts()
    if weak:
        logger.warning(
            "Accounts still use published demo passwords: %s. Change them on the Account page "
            "or with: python -m scripts.manage set-password <username>", ", ".join(weak))
