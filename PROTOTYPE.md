# Running the AFVP Prototype

AFVP (Automated File Validation & Project Management) is a FastAPI + MongoDB + React app
for validating HR data files (CSV/XLSX) against master templates.

## Architecture

- `backend/` — FastAPI app (`server.py`) with modular routers:
  - `auth.py` — JWT + bcrypt auth, admin user management, login lockout
  - `routes/projects.py` — project folder CRUD (owner-scoped, admin sees all)
  - `routes/files.py` — template upload (schema lock-in), bulk sample upload,
    fuzzy filename→template auto-mapping, validation, corrected-CSV download
  - `parsing.py` — CSV/XLSX schema inference (types + date formats)
  - `catalog.py` — 21 pre-configured HR domain files + rapidfuzz matching (≥85%)
  - `validation.py` — header alignment (exact → case-insensitive → fuzzy ≥70),
    cell-level type/date checks, corrected-file builder
- `frontend/` — React 19 (CRA + craco), Tailwind + shadcn/ui, pages:
  Login, Dashboard (projects), ProjectDetail (templates / samples / validation), AdminUsers

## Quick start

### Backend

```bash
cd backend
pip install fastapi "uvicorn[standard]" motor pymongo bcrypt PyJWT "pydantic[email]" \
    python-dotenv python-multipart pandas openpyxl rapidfuzz mongomock-motor
```

Create `backend/.env`:

```env
# Use a real MongoDB URL, or the in-memory dev fallback below (no mongod needed;
# data resets on restart):
MONGO_URL=mongomock://localhost
DB_NAME=afvp
JWT_SECRET=change-me
ADMIN_EMAIL=admin@rollingarrays.tech
ADMIN_PASSWORD=admin123
ALLOWED_DOMAIN=rollingarrays.tech
# Must be the explicit frontend origin (not *) because auth uses cookies:
CORS_ORIGINS=http://localhost:3000
```

Run: `python3 -m uvicorn server:app --host 0.0.0.0 --port 8001`

The admin account is seeded from `ADMIN_EMAIL` / `ADMIN_PASSWORD` on startup.

### Frontend

Create `frontend/.env`:

```env
REACT_APP_BACKEND_URL=http://localhost:8001
```

Run: `cd frontend && yarn install && yarn start` (serves on port 3000).

### Tests

```bash
cd backend
REACT_APP_BACKEND_URL=http://localhost:8001 python3 -m pytest tests/backend_test.py
```

Note: the test suite logs in with the admin credentials hardcoded at the top of
`tests/backend_test.py`, so `ADMIN_EMAIL`/`ADMIN_PASSWORD` in `backend/.env` must match.

## Environment notes

- `db.py` supports `MONGO_URL=mongomock://...` as an opt-in in-memory fallback
  (via `mongomock-motor`) for environments without a MongoDB server. Any real
  `mongodb://` URL behaves exactly as before.
- The `@emergentbase/visual-edits` devDependency (hosted on `assets.emergent.sh`)
  was removed from `frontend/package.json`; `craco.config.js` already degrades
  gracefully when it is absent, and nothing in `src/` imports it.
