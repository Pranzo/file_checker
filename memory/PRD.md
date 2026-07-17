# AFVP — Automated File Validation & Project Management System

## Problem Statement (verbatim)
Build the full-stack AFVP web app per the uploaded PRD. Phase 1: modular authentication screen + Project Folder structure + file parsing engine. Phase 2: validation UI (RED headers / YELLOW cells + suggestion sidebar). Domain-restricted @rollingarrays.tech, seeded admin Prantik_b@rollingarrays.tech / 8011.

## User Choices
- Custom JWT auth (SSO-ready, decoupled `auth.py` middleware)
- File parsing: pandas + openpyxl
- Fuzzy filename matching: rapidfuzz (85% threshold)
- Theme: design-agent-chosen "Swiss & High-Contrast", light/dark toggle

## Personas
- **Admin** (Prantik + delegates): manages users; runs validation projects.
- **Standard User** (Data Ops on @rollingarrays.tech): creates projects, uploads templates + sample data, resolves validation errors.

## Core Requirements (static, from PRD)
- Domain restriction @rollingarrays.tech (creation), admin seeding
- Project folders (per-project templates; total isolation)
- Master template upload → lock in headers, column order, types, date formats
- Bulk sample data upload → fuzzy filename auto-map (≥85%) or manual dropdown fallback
- >50 rows guardrail (confirmation modal; strip 51+)
- Validation report UI: RED header mismatch, YELLOW cell format error + suggestions sidebar
- Admin User Management dashboard

## Architecture
- Backend: FastAPI + Motor (MongoDB). Modular routers: `auth.py`, `routes/projects.py`, `routes/files.py`. Parsing engine: `parsing.py`. Catalog + fuzzy: `catalog.py`.
- Frontend: React 19 + React Router 7 + Tailwind + shadcn-ui + Phosphor icons. `AuthContext` + `ThemeContext`. Axios client (`lib/api.js`) with cookies + Bearer fallback.

## Implemented (2026-07-17)
- ✅ Decoupled auth module (JWT + bcrypt + brute-force lockout + admin seed)
- ✅ Domain-restricted user CRUD (admin-only)
- ✅ Project CRUD (owner-scoped; admins see all) with `default_delimiter` (comma | pipe)
- ✅ Template upload endpoint → parses schema (columns/order/type/date_format/row_count)
- ✅ Per-template delimiter override on upload; delimiter inherited from project when unspecified
- ✅ Column type detection: string / integer / float / number / date / email / boolean
- ✅ Editable column types (`PATCH /projects/{pid}/templates/{tid}/columns/{order}`) with date-format picker
- ✅ Learning system: user corrections are keyed by `{owner_email}:{normalized_header}` and auto-apply on subsequent uploads (activates on 2nd correction; case/punctuation-insensitive header matching)
- ✅ Bulk sample-data upload with rapidfuzz auto-mapping (85%) + domain-catalog hint
- ✅ Sample files parse with mapped template's delimiter (fallback: project default)
- ✅ Manual mapping PATCH endpoint
- ✅ 50-row preview stored server-side; truncation flag returned
- ✅ `/api/catalog/domain-files` — 21 pre-configured entries; `/api/catalog/column-config` for UI dropdowns
- ✅ Login screen, Projects Dashboard, Project Detail (2-step stepper), Admin Users
- ✅ Swiss & High-Contrast theme (Chivo + IBM Plex Mono), light/dark toggle persisted
- ✅ Full test coverage — backend pytest 29/29, frontend Playwright flows 100%

## Backlog (P0/P1/P2)
- **P0**: Validation Engine + Validation Report UI (RED header mismatch, YELLOW cell format errors, actionable suggestions sidebar; per PRD §2.3)
- **P0**: Wire the sample "Run Validation" action to the report screen
- **P1**: Date-format cell-level diff suggestions (e.g., "Change MM/dd/yyyy → dd/MM/yyyy")
- **P1**: Domain-catalog picker on template upload (suggest one of the 21 names)
- **P2**: Template versioning & rollback
- **P2**: Export validation report (PDF / CSV of failures)
- **P2**: SSO integration (OAuth2/OIDC) — auth module already decoupled
