"""Project folder CRUD routes."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import get_current_user
from db import get_db

router = APIRouter(prefix="/api/projects", tags=["projects"])


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: Optional[str] = Field(default=None, max_length=500)
    default_delimiter: str = Field(default="comma")


class ProjectUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    description: Optional[str] = Field(default=None, max_length=500)
    default_delimiter: Optional[str] = Field(default=None)


def _validate_delimiter(value: str) -> str:
    v = (value or "comma").lower()
    if v not in ("comma", "pipe"):
        raise HTTPException(status_code=400, detail="Delimiter must be 'comma' or 'pipe'")
    return v


def _to_public(p: dict) -> dict:
    return {
        "id": str(p["_id"]),
        "name": p["name"],
        "description": p.get("description"),
        "owner_email": p.get("owner_email"),
        "default_delimiter": p.get("default_delimiter", "comma"),
        "created_at": p["created_at"].isoformat()
        if isinstance(p.get("created_at"), datetime)
        else str(p.get("created_at", "")),
        "template_count": p.get("template_count", 0),
        "file_count": p.get("file_count", 0),
    }


async def _hydrate_counts(db, project: dict) -> dict:
    project["template_count"] = await db.templates.count_documents({"project_id": project["_id"]})
    project["file_count"] = await db.sample_files.count_documents({"project_id": project["_id"]})
    return project


@router.get("")
async def list_projects(user: dict = Depends(get_current_user)):
    db = get_db()
    q = {} if user.get("role") == "admin" else {"owner_email": user["email"]}
    projects = await db.projects.find(q).sort("created_at", -1).to_list(500)
    for p in projects:
        await _hydrate_counts(db, p)
    return [_to_public(p) for p in projects]


@router.post("", status_code=201)
async def create_project(payload: ProjectCreate, user: dict = Depends(get_current_user)):
    db = get_db()
    doc = {
        "name": payload.name.strip(),
        "description": (payload.description or "").strip() or None,
        "owner_email": user["email"],
        "default_delimiter": _validate_delimiter(payload.default_delimiter),
        "created_at": datetime.now(timezone.utc),
    }
    r = await db.projects.insert_one(doc)
    doc["_id"] = r.inserted_id
    await _hydrate_counts(db, doc)
    return _to_public(doc)


def _oid(project_id: str) -> ObjectId:
    try:
        return ObjectId(project_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid project id")


async def _load_project(project_id: str, user: dict) -> dict:
    db = get_db()
    p = await db.projects.find_one({"_id": _oid(project_id)})
    if not p:
        raise HTTPException(status_code=404, detail="Project not found")
    if user.get("role") != "admin" and p.get("owner_email") != user["email"]:
        raise HTTPException(status_code=403, detail="Not allowed to access this project")
    return p


@router.get("/{project_id}")
async def get_project(project_id: str, user: dict = Depends(get_current_user)):
    p = await _load_project(project_id, user)
    await _hydrate_counts(get_db(), p)
    return _to_public(p)


@router.patch("/{project_id}")
async def update_project(
    project_id: str, payload: ProjectUpdate, user: dict = Depends(get_current_user)
):
    p = await _load_project(project_id, user)
    updates = {}
    if payload.name is not None:
        updates["name"] = payload.name.strip()
    if payload.description is not None:
        updates["description"] = payload.description.strip() or None
    if payload.default_delimiter is not None:
        updates["default_delimiter"] = _validate_delimiter(payload.default_delimiter)
    if updates:
        await get_db().projects.update_one({"_id": p["_id"]}, {"$set": updates})
        p.update(updates)
    await _hydrate_counts(get_db(), p)
    return _to_public(p)


@router.delete("/{project_id}")
async def delete_project(project_id: str, user: dict = Depends(get_current_user)):
    p = await _load_project(project_id, user)
    db = get_db()
    await db.templates.delete_many({"project_id": p["_id"]})
    await db.sample_files.delete_many({"project_id": p["_id"]})
    await db.projects.delete_one({"_id": p["_id"]})
    return {"ok": True}
