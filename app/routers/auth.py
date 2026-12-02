"""
app/routers/auth.py
-------------------
Sign-in, current user, password change and (admin) user management.
"""

from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.auth import (
    Principal,
    authenticate,
    create_access_token,
    get_current_principal,
    hash_password,
    password_problem,
    require_admin,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["Auth"])

Role = Literal["student", "teacher", "admin"]


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=100)
    password: str = Field(..., min_length=1, max_length=200)


class SignupRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=100, pattern=r"^[A-Za-z0-9_.@-]+$")
    display_name: str = Field(..., min_length=1, max_length=150)
    password: str = Field(..., max_length=200)
    email: Optional[str] = Field(None, max_length=255)


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(..., max_length=200)


class UserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=100, pattern=r"^[A-Za-z0-9_.@-]+$")
    password: str = Field(..., max_length=200)
    display_name: str = Field(..., min_length=1, max_length=150)
    role: Role = "teacher"
    email: Optional[str] = Field(None, max_length=255)


class UserUpdate(BaseModel):
    display_name: Optional[str] = Field(None, min_length=1, max_length=150)
    role: Optional[Role] = None
    is_active: Optional[bool] = None
    email: Optional[str] = Field(None, max_length=255)
    password: Optional[str] = Field(None, max_length=200)


@router.post("/login")
def login(payload: LoginRequest, request: Request):
    """Exchange a username and password for a bearer token."""
    from database.repository import Repository

    client = request.client.host if request.client else "unknown"
    user = authenticate(payload.username, payload.password, client)
    token, expires_in = create_access_token(user)
    Repository.record_login(user.id)
    return {"access_token": token, "token_type": "bearer", "expires_in": expires_in, "user": user.to_dict()}


_signups: dict = {}


@router.post("/register")
def register(payload: SignupRequest, request: Request):
    """Create a student account (teachers and admins are created by an admin)."""
    import time

    from config import get_settings
    from database.repository import Repository

    if not get_settings().allow_student_signup:
        raise HTTPException(status_code=403, detail="Sign-up is closed. Ask your teacher for an account.")
    client = request.client.host if request.client else "unknown"
    recent = [t for t in _signups.get(client, []) if time.monotonic() - t < 3600]
    if len(recent) >= 10:
        raise HTTPException(status_code=429, detail="Too many sign-ups from this network. Try again later.")
    if Repository.get_user_by_username(payload.username):
        raise HTTPException(status_code=409, detail="That username is taken.")
    problem = password_problem(payload.password)
    if problem:
        raise HTTPException(status_code=400, detail=problem)
    user = Repository.create_user(payload.username, hash_password(payload.password),
                                  payload.display_name.strip(), "student", payload.email)
    _signups[client] = recent + [time.monotonic()]
    token, expires_in = create_access_token(user)
    return {"access_token": token, "token_type": "bearer", "expires_in": expires_in, "user": user.to_dict()}


@router.get("/me")
def me(principal: Principal = Depends(get_current_principal)):
    from config import get_settings

    return {"auth_enabled": get_settings().auth_enabled, **principal.to_dict()}


@router.post("/change-password")
def change_password(payload: PasswordChange, principal: Principal = Depends(get_current_principal)):
    """Change your own password. Signs out every other session."""
    from database.repository import Repository

    if principal.anonymous:
        raise HTTPException(status_code=400, detail="Authentication is disabled; there is no account to change.")
    user = Repository.get_user_by_id(principal.id)
    if user is None or not verify_password(user.password_hash, payload.current_password):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    problem = password_problem(payload.new_password)
    if problem:
        raise HTTPException(status_code=400, detail=problem)
    updated = Repository.update_user(user.id, password_hash=hash_password(payload.new_password))
    token, expires_in = create_access_token(updated)
    return {"changed": True, "access_token": token, "token_type": "bearer", "expires_in": expires_in}


# ── Admin: user management ───────────────────

@router.get("/users", dependencies=[Depends(require_admin)])
def list_users():
    from database.repository import Repository

    users = Repository.get_all_users()
    return {"count": len(users), "users": [u.to_dict() for u in users]}


@router.post("/users", dependencies=[Depends(require_admin)])
def create_user(payload: UserCreate):
    from database.repository import Repository

    if Repository.get_user_by_username(payload.username):
        raise HTTPException(status_code=409, detail="That username is taken.")
    problem = password_problem(payload.password)
    if problem:
        raise HTTPException(status_code=400, detail=problem)
    user = Repository.create_user(payload.username, hash_password(payload.password),
                                  payload.display_name, payload.role, payload.email)
    return user.to_dict()


@router.patch("/users/{user_id}")
def update_user(user_id: str, payload: UserUpdate, principal: Principal = Depends(require_admin)):
    from database.repository import Repository

    if user_id == principal.id and (payload.role not in (None, "admin") or payload.is_active is False):
        raise HTTPException(status_code=400, detail="You cannot demote or disable your own account.")
    fields = payload.model_dump(exclude={"password"})
    if payload.password:
        problem = password_problem(payload.password)
        if problem:
            raise HTTPException(status_code=400, detail=problem)
        fields["password_hash"] = hash_password(payload.password)
    user = Repository.update_user(user_id, **fields)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")
    return user.to_dict()
