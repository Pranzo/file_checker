"""Decoupled authentication module (JWT + bcrypt).

This module is intentionally self-contained. To swap to SSO/OAuth2 later,
replace only this file's route implementations while keeping the same public
API contract (`/api/auth/login`, `/api/auth/me`, `get_current_user` dep).
"""
from __future__ import annotations

import os
import re
from datetime import datetime, timedelta, timezone
from typing import Optional

import bcrypt
import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, EmailStr, Field

from db import get_db

JWT_ALGORITHM = "HS256"
ACCESS_TTL_MINUTES = 60 * 24  # 24 hours for a low-friction internal tool
LOCKOUT_MAX_ATTEMPTS = 5
LOCKOUT_WINDOW_MINUTES = 15

router = APIRouter(prefix="/api/auth", tags=["auth"])


# ---------------------- helpers ----------------------
def _jwt_secret() -> str:
    return os.environ["JWT_SECRET"]


def _allowed_domain() -> str:
    return os.environ.get("ALLOWED_DOMAIN", "rollingarrays.tech").lower()


def _norm_email(email: str) -> str:
    return email.strip().lower()


def _validate_domain(email: str) -> None:
    email = _norm_email(email)
    domain = _allowed_domain()
    if not email.endswith("@" + domain):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Only @{domain} email addresses are permitted",
        )


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def create_access_token(user_id: str, email: str, role: str) -> str:
    payload = {
        "sub": user_id,
        "email": email,
        "role": role,
        "type": "access",
        "exp": datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TTL_MINUTES),
    }
    return jwt.encode(payload, _jwt_secret(), algorithm=JWT_ALGORITHM)


def decode_token(token: str) -> dict:
    return jwt.decode(token, _jwt_secret(), algorithms=[JWT_ALGORITHM])


# ---------------------- pydantic models ----------------------
class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)


class CreateUserRequest(BaseModel):
    email: EmailStr
    passcode: str = Field(min_length=3, max_length=200)
    name: Optional[str] = None
    role: str = Field(default="user")


class ResetPasscodeRequest(BaseModel):
    passcode: str = Field(min_length=3, max_length=200)


class UserPublic(BaseModel):
    id: str
    email: str
    name: Optional[str] = None
    role: str
    created_at: str


def _to_public(u: dict) -> dict:
    return {
        "id": str(u["_id"]),
        "email": u["email"],
        "name": u.get("name"),
        "role": u.get("role", "user"),
        "created_at": (
            u["created_at"].isoformat()
            if isinstance(u.get("created_at"), datetime)
            else str(u.get("created_at", ""))
        ),
    }


# ---------------------- dependency: get_current_user ----------------------
async def get_current_user(request: Request) -> dict:
    token: Optional[str] = request.cookies.get("access_token")
    if not token:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:]
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        payload = decode_token(token)
        if payload.get("type") != "access":
            raise HTTPException(status_code=401, detail="Invalid token type")
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")

    db = get_db()
    user = await db.users.find_one({"email": _norm_email(payload["email"])})
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return user


async def require_admin(user: dict = Depends(get_current_user)) -> dict:
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin privileges required")
    return user


# ---------------------- brute-force protection ----------------------
async def _check_lockout(identifier: str) -> None:
    db = get_db()
    doc = await db.login_attempts.find_one({"_id": identifier})
    if not doc:
        return
    if doc.get("count", 0) < LOCKOUT_MAX_ATTEMPTS:
        return
    last = doc.get("last_attempt")
    if isinstance(last, str):
        try:
            last = datetime.fromisoformat(last)
        except ValueError:
            last = None
    if isinstance(last, datetime):
        if datetime.now(timezone.utc) - last.replace(tzinfo=timezone.utc) < timedelta(
            minutes=LOCKOUT_WINDOW_MINUTES
        ):
            raise HTTPException(
                status_code=429,
                detail=f"Too many failed attempts. Try again in {LOCKOUT_WINDOW_MINUTES} minutes.",
            )
    await db.login_attempts.delete_one({"_id": identifier})


async def _register_failed(identifier: str) -> None:
    db = get_db()
    await db.login_attempts.update_one(
        {"_id": identifier},
        {
            "$inc": {"count": 1},
            "$set": {"last_attempt": datetime.now(timezone.utc).isoformat()},
        },
        upsert=True,
    )


async def _clear_attempts(identifier: str) -> None:
    await get_db().login_attempts.delete_one({"_id": identifier})


# ---------------------- routes ----------------------
def _set_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        secure=True,
        samesite="none",
        max_age=ACCESS_TTL_MINUTES * 60,
        path="/",
    )


@router.post("/login")
async def login(payload: LoginRequest, request: Request, response: Response):
    email = _norm_email(payload.email)
    ip = request.client.host if request.client else "unknown"
    identifier = f"{ip}:{email}"

    await _check_lockout(identifier)

    db = get_db()
    user = await db.users.find_one({"email": email})
    if not user or not verify_password(payload.password, user["password_hash"]):
        await _register_failed(identifier)
        raise HTTPException(status_code=401, detail="Invalid email or passcode")

    await _clear_attempts(identifier)
    token = create_access_token(str(user["_id"]), user["email"], user.get("role", "user"))
    _set_cookie(response, token)
    return {"user": _to_public(user), "access_token": token}


@router.post("/logout")
async def logout(response: Response):
    response.delete_cookie("access_token", path="/")
    return {"ok": True}


@router.get("/me")
async def me(user: dict = Depends(get_current_user)):
    return _to_public(user)


# ---- admin user management ----
@router.get("/users")
async def list_users(_: dict = Depends(require_admin)):
    db = get_db()
    users = await db.users.find({}, {"password_hash": 0}).sort("created_at", -1).to_list(1000)
    return [_to_public(u) for u in users]


@router.post("/users", status_code=201)
async def create_user(payload: CreateUserRequest, _: dict = Depends(require_admin)):
    _validate_domain(payload.email)
    role = payload.role if payload.role in ("admin", "user") else "user"
    email = _norm_email(payload.email)
    db = get_db()
    existing = await db.users.find_one({"email": email})
    if existing:
        raise HTTPException(status_code=409, detail="A user with this email already exists")
    doc = {
        "email": email,
        "password_hash": hash_password(payload.passcode),
        "name": payload.name or email.split("@")[0],
        "role": role,
        "created_at": datetime.now(timezone.utc),
    }
    result = await db.users.insert_one(doc)
    doc["_id"] = result.inserted_id
    return _to_public(doc)


@router.post("/users/{user_id}/reset-passcode")
async def reset_passcode(
    user_id: str, payload: ResetPasscodeRequest, _: dict = Depends(require_admin)
):
    from bson import ObjectId

    try:
        oid = ObjectId(user_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid user id")
    db = get_db()
    result = await db.users.update_one(
        {"_id": oid}, {"$set": {"password_hash": hash_password(payload.passcode)}}
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="User not found")
    return {"ok": True}


@router.delete("/users/{user_id}")
async def delete_user(user_id: str, admin: dict = Depends(require_admin)):
    from bson import ObjectId

    try:
        oid = ObjectId(user_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid user id")
    if str(admin["_id"]) == user_id:
        raise HTTPException(status_code=400, detail="You cannot delete your own account")
    db = get_db()
    result = await db.users.delete_one({"_id": oid})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="User not found")
    return {"ok": True}


# ---------------------- startup hooks ----------------------
async def seed_admin() -> None:
    db = get_db()
    email = _norm_email(os.environ["ADMIN_EMAIL"])
    password = os.environ["ADMIN_PASSWORD"]
    existing = await db.users.find_one({"email": email})
    if existing is None:
        await db.users.insert_one(
            {
                "email": email,
                "password_hash": hash_password(password),
                "name": "Prantik B",
                "role": "admin",
                "created_at": datetime.now(timezone.utc),
            }
        )
    elif not verify_password(password, existing["password_hash"]):
        await db.users.update_one(
            {"_id": existing["_id"]},
            {"$set": {"password_hash": hash_password(password), "role": "admin"}},
        )


async def ensure_indexes() -> None:
    db = get_db()
    await db.users.create_index("email", unique=True)
    await db.login_attempts.create_index("last_attempt")
    await db.projects.create_index([("owner_email", 1), ("created_at", -1)])
    await db.templates.create_index([("project_id", 1), ("name", 1)])
    await db.sample_files.create_index([("project_id", 1), ("created_at", -1)])
    await db.learned_types.create_index([("owner_email", 1), ("header", 1)])
