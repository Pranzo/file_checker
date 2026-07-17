"""Template & sample-file routes (parsing-engine facing)."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

from bson import ObjectId
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel

from auth import get_current_user
from catalog import DOMAIN_FILES, match_filename_to_template
from db import get_db
from parsing import (
    COLUMN_TYPES,
    DATE_FORMAT_CHOICES,
    ParseError,
    normalize_header,
    parse_file_schema,
    read_sample_preview,
)
from routes.projects import _load_project, _validate_delimiter
from validation import build_corrected_csv, validate_sample

router = APIRouter(prefix="/api", tags=["files"])

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB


def _serialize_template(t: dict) -> dict:
    return {
        "id": str(t["_id"]),
        "project_id": str(t["project_id"]),
        "name": t["name"],
        "filename": t["filename"],
        "delimiter": t.get("delimiter", "comma"),
        "schema": t.get("schema"),
        "created_at": t["created_at"].isoformat()
        if isinstance(t.get("created_at"), datetime)
        else str(t.get("created_at", "")),
    }


def _serialize_sample(f: dict) -> dict:
    return {
        "id": str(f["_id"]),
        "project_id": str(f["project_id"]),
        "filename": f["filename"],
        "delimiter": f.get("delimiter", "comma"),
        "mapped_template_id": str(f["mapped_template_id"]) if f.get("mapped_template_id") else None,
        "mapping_status": f.get("mapping_status"),
        "mapping_score": f.get("mapping_score"),
        "domain_hint": f.get("domain_hint"),
        "total_rows": f.get("total_rows"),
        "truncated": f.get("truncated"),
        "preview": f.get("preview"),
        "created_at": f["created_at"].isoformat()
        if isinstance(f.get("created_at"), datetime)
        else str(f.get("created_at", "")),
    }


async def _read_upload(upload: UploadFile) -> bytes:
    content = await upload.read()
    if not content:
        raise HTTPException(status_code=400, detail=f"{upload.filename} is empty")
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"{upload.filename} exceeds max upload size of {MAX_UPLOAD_BYTES // (1024 * 1024)} MB",
        )
    return content


# ---------------------- Domain catalog ----------------------
@router.get("/catalog/domain-files")
async def get_domain_files():
    return {"domain_files": DOMAIN_FILES}


@router.get("/catalog/column-config")
async def get_column_config():
    """Options the UI uses to render editable type/date-format dropdowns."""
    return {"types": COLUMN_TYPES, "date_formats": DATE_FORMAT_CHOICES}


async def _load_learned_hints(db, owner_email: str) -> dict:
    """Return { normalized_header: {"type": ..., "date_format": ...} } aggregated
    across all corrections this owner has made. Each header keeps a running vote
    tally and we pick the majority type. Requires at least 2 corrections to activate.
    """
    hints: dict = {}
    cursor = db.learned_types.find({"owner_email": owner_email})
    async for doc in cursor:
        type_counts = doc.get("type_counts") or {}
        if not type_counts:
            continue
        # Sum of votes; only apply when >= 2 total corrections
        total = sum(type_counts.values())
        if total < 2:
            continue
        best_type = max(type_counts.items(), key=lambda kv: kv[1])[0]
        fmt_counts = (doc.get("date_format_counts") or {})
        best_fmt = None
        if fmt_counts:
            best_fmt = max(fmt_counts.items(), key=lambda kv: kv[1])[0]
        hints[doc["_id"].split(":", 1)[-1]] = {
            "type": best_type,
            "date_format": best_fmt if best_type == "date" else None,
        }
    return hints


async def _record_correction(
    db, owner_email: str, header: str, new_type: str, new_date_format: Optional[str]
):
    """Increment the vote for (header, type). Used every time a user changes a column type."""
    norm = normalize_header(header)
    key = f"{owner_email}:{norm}"
    update = {
        "$inc": {f"type_counts.{new_type}": 1},
        "$set": {
            "owner_email": owner_email,
            "header": norm,
            "updated_at": datetime.now(timezone.utc),
        },
    }
    if new_type == "date" and new_date_format:
        update["$inc"][f"date_format_counts.{new_date_format}"] = 1
    await db.learned_types.update_one({"_id": key}, update, upsert=True)


# ---------------------- Templates ----------------------
@router.get("/projects/{project_id}/templates")
async def list_templates(project_id: str, user: dict = Depends(get_current_user)):
    p = await _load_project(project_id, user)
    templates = (
        await get_db()
        .templates.find({"project_id": p["_id"]})
        .sort("created_at", -1)
        .to_list(1000)
    )
    return [_serialize_template(t) for t in templates]


@router.post("/projects/{project_id}/templates", status_code=201)
async def upload_template(
    project_id: str,
    file: UploadFile = File(...),
    name: Optional[str] = None,
    delimiter: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    p = await _load_project(project_id, user)
    content = await _read_upload(file)
    # Resolve delimiter: explicit arg > project default > "comma"
    resolved = _validate_delimiter(delimiter or p.get("default_delimiter") or "comma")
    db = get_db()
    hints = await _load_learned_hints(db, user["email"])
    try:
        schema = parse_file_schema(
            file.filename or "template", content, delimiter=resolved, learned_hints=hints
        )
    except ParseError as e:
        raise HTTPException(status_code=400, detail=str(e))

    template_name = (name or (file.filename or "template").rsplit(".", 1)[0]).strip()
    doc = {
        "project_id": p["_id"],
        "name": template_name,
        "filename": file.filename,
        "delimiter": resolved,
        "schema": schema,
        "created_at": datetime.now(timezone.utc),
    }
    r = await db.templates.insert_one(doc)
    doc["_id"] = r.inserted_id
    return _serialize_template(doc)


@router.delete("/projects/{project_id}/templates/{template_id}")
async def delete_template(
    project_id: str, template_id: str, user: dict = Depends(get_current_user)
):
    p = await _load_project(project_id, user)
    try:
        tid = ObjectId(template_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid template id")
    r = await get_db().templates.delete_one({"_id": tid, "project_id": p["_id"]})
    if r.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Template not found")
    # detach any samples that mapped to it
    await get_db().sample_files.update_many(
        {"mapped_template_id": tid, "project_id": p["_id"]},
        {"$set": {"mapped_template_id": None, "mapping_status": "unmapped"}},
    )
    return {"ok": True}


class ColumnUpdate(BaseModel):
    type: Optional[str] = None
    date_format: Optional[str] = None


@router.patch("/projects/{project_id}/templates/{template_id}/columns/{order}")
async def update_template_column(
    project_id: str,
    template_id: str,
    order: int,
    payload: ColumnUpdate,
    user: dict = Depends(get_current_user),
):
    """Update a single column's type / date_format. Also records the correction so
    the system can learn to auto-apply this type when the same header re-appears
    in future templates uploaded by this user."""
    p = await _load_project(project_id, user)
    try:
        tid = ObjectId(template_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid template id")

    if payload.type is not None and payload.type not in COLUMN_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Type must be one of: {', '.join(COLUMN_TYPES)}",
        )
    if payload.date_format is not None and payload.date_format not in DATE_FORMAT_CHOICES + [""]:
        raise HTTPException(
            status_code=400,
            detail=f"Date format must be one of: {', '.join(DATE_FORMAT_CHOICES)}",
        )

    db = get_db()
    t = await db.templates.find_one({"_id": tid, "project_id": p["_id"]})
    if not t:
        raise HTTPException(status_code=404, detail="Template not found")

    schema = t.get("schema") or {}
    columns = schema.get("columns") or []
    if order < 0 or order >= len(columns):
        raise HTTPException(status_code=400, detail="Column order out of range")

    col = columns[order]
    if payload.type is not None:
        col["type"] = payload.type
        if payload.type != "date":
            col["date_format"] = None
    if payload.date_format is not None:
        col["date_format"] = payload.date_format or None
    # mark column as user-corrected
    col["learned"] = True

    await db.templates.update_one(
        {"_id": tid}, {"$set": {"schema.columns": columns}}
    )

    # Record the correction for future auto-suggestion (only if a type was set)
    if payload.type is not None:
        await _record_correction(
            db, user["email"], col["name"], col["type"], col.get("date_format")
        )

    t = await db.templates.find_one({"_id": tid})
    return _serialize_template(t)


# ---------------------- Sample data files ----------------------
@router.get("/projects/{project_id}/files")
async def list_sample_files(project_id: str, user: dict = Depends(get_current_user)):
    p = await _load_project(project_id, user)
    files = (
        await get_db()
        .sample_files.find({"project_id": p["_id"]})
        .sort("created_at", -1)
        .to_list(1000)
    )
    return [_serialize_sample(f) for f in files]


@router.post("/projects/{project_id}/files", status_code=201)
async def upload_sample_files(
    project_id: str,
    files: List[UploadFile] = File(...),
    delimiter: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    """Bulk upload sample data files. Auto-map to templates via fuzzy match.

    Each file is parsed using the delimiter of its auto-mapped template (if any),
    otherwise falling back to the explicit query param, then the project default.
    """
    p = await _load_project(project_id, user)
    db = get_db()

    templates = await db.templates.find({"project_id": p["_id"]}).to_list(1000)
    tmpl_names = [t["name"] for t in templates]
    tmpl_by_name = {t["name"]: t for t in templates}
    project_default = p.get("default_delimiter") or "comma"
    override = _validate_delimiter(delimiter) if delimiter else None

    results: List[dict] = []
    for upload in files:
        try:
            content = await _read_upload(upload)
        except HTTPException as e:
            results.append({"filename": upload.filename, "error": e.detail})
            continue

        match = match_filename_to_template(upload.filename or "", tmpl_names)
        mapped = tmpl_by_name.get(match["matched"]) if match["matched"] else None
        # Determine delimiter: explicit override > template's own > project default
        chosen_delim = override or (mapped.get("delimiter") if mapped else None) or project_default

        try:
            preview = read_sample_preview(
                upload.filename or "sample", content, row_limit=50, delimiter=chosen_delim
            )
        except ParseError as e:
            results.append({"filename": upload.filename, "error": str(e)})
            continue

        doc = {
            "project_id": p["_id"],
            "filename": upload.filename,
            "delimiter": chosen_delim,
            "mapped_template_id": mapped["_id"] if mapped else None,
            "mapping_status": "auto" if mapped else "manual_required",
            "mapping_score": match["score"],
            "domain_hint": match["domain_hint"],
            "total_rows": preview["total_rows"],
            "truncated": preview["truncated"],
            "preview": {
                "headers": preview["headers"],
                "rows": preview["rows"],
            },
            "created_at": datetime.now(timezone.utc),
        }
        r = await db.sample_files.insert_one(doc)
        doc["_id"] = r.inserted_id
        results.append(_serialize_sample(doc))
    return {"results": results}


class MappingUpdate(BaseModel):
    template_id: Optional[str] = None


@router.patch("/projects/{project_id}/files/{file_id}/mapping")
async def update_mapping(
    project_id: str,
    file_id: str,
    payload: MappingUpdate,
    user: dict = Depends(get_current_user),
):
    p = await _load_project(project_id, user)
    try:
        fid = ObjectId(file_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid file id")

    tid: Optional[ObjectId] = None
    if payload.template_id:
        try:
            tid = ObjectId(payload.template_id)
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid template id")
        t = await get_db().templates.find_one({"_id": tid, "project_id": p["_id"]})
        if not t:
            raise HTTPException(status_code=404, detail="Template not found in project")

    r = await get_db().sample_files.find_one_and_update(
        {"_id": fid, "project_id": p["_id"]},
        {"$set": {"mapped_template_id": tid, "mapping_status": "manual" if tid else "unmapped"}},
        return_document=True,
    )
    if not r:
        raise HTTPException(status_code=404, detail="File not found")
    return _serialize_sample(r)


@router.delete("/projects/{project_id}/files/{file_id}")
async def delete_sample_file(
    project_id: str, file_id: str, user: dict = Depends(get_current_user)
):
    p = await _load_project(project_id, user)
    try:
        fid = ObjectId(file_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid file id")
    r = await get_db().sample_files.delete_one({"_id": fid, "project_id": p["_id"]})
    if r.deleted_count == 0:
        raise HTTPException(status_code=404, detail="File not found")
    return {"ok": True}


# ---------------------- Ad-hoc parse (for previewing before persisting) ----------------------
@router.post("/parse-preview")
async def parse_preview(
    file: UploadFile = File(...), user: dict = Depends(get_current_user)
):
    content = await _read_upload(file)
    try:
        schema = parse_file_schema(file.filename or "file", content)
        preview = read_sample_preview(file.filename or "file", content, row_limit=10)
    except ParseError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"schema": schema, "preview": preview}


# ---------------------- Validation ----------------------
async def _load_sample_and_template(project_id: str, file_id: str, user: dict):
    p = await _load_project(project_id, user)
    try:
        fid = ObjectId(file_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid file id")
    db = get_db()
    sample = await db.sample_files.find_one({"_id": fid, "project_id": p["_id"]})
    if not sample:
        raise HTTPException(status_code=404, detail="File not found")
    tid = sample.get("mapped_template_id")
    if not tid:
        raise HTTPException(
            status_code=400,
            detail="This file is not mapped to a template. Map it first, then validate.",
        )
    template = await db.templates.find_one({"_id": tid, "project_id": p["_id"]})
    if not template:
        raise HTTPException(
            status_code=400,
            detail="Mapped template no longer exists. Re-map this file to a valid template.",
        )
    return sample, template


@router.get("/projects/{project_id}/files/{file_id}/validate")
async def validate_file(
    project_id: str, file_id: str, user: dict = Depends(get_current_user)
):
    sample, template = await _load_sample_and_template(project_id, file_id, user)
    return validate_sample(sample, template)


@router.get("/projects/{project_id}/files/{file_id}/download-corrected")
async def download_corrected_file(
    project_id: str, file_id: str, user: dict = Depends(get_current_user)
):
    sample, template = await _load_sample_and_template(project_id, file_id, user)
    payload, meta = build_corrected_csv(sample, template)
    src_name = (sample.get("filename") or "file").rsplit(".", 1)[0]
    out_name = f"{src_name}_corrected.csv"
    return Response(
        content=payload,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{out_name}"',
            "X-Truncated": "true" if meta["truncated"] else "false",
            "X-Total-Rows": str(meta["total_rows"]),
            "X-Written-Rows": str(meta["written_rows"]),
            "X-Delimiter": meta["delimiter"],
            "Access-Control-Expose-Headers": "Content-Disposition, X-Truncated, X-Total-Rows, X-Written-Rows, X-Delimiter",
        },
    )
