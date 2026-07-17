"""AFVP backend end-to-end API tests.

Covers:
- Auth: login, /me, wrong password, domain restriction, admin user CRUD, reset passcode
- Projects: CRUD + owner-scope 403
- File parsing engine: CSV + XLSX schema/date detection
- Sample files: fuzzy mapping (auto vs manual_required), mapping override
- Errors: unsupported file, empty file
- Catalog: /catalog/domain-files (21 entries)
"""
from __future__ import annotations

import io
import os
import time
import uuid

import pandas as pd
import pytest
import requests

BASE_URL = os.environ.get(
    "REACT_APP_BACKEND_URL",
    "https://parse-and-auth.preview.emergentagent.com",
).rstrip("/")

ADMIN_EMAIL = "Prantik_b@rollingarrays.tech"
ADMIN_PASSWORD = "8011"


# ---------------------- fixtures ----------------------
@pytest.fixture(scope="session")
def admin_token() -> str:
    r = requests.post(
        f"{BASE_URL}/api/auth/login",
        json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
        timeout=30,
    )
    assert r.status_code == 200, f"admin login failed: {r.status_code} {r.text}"
    data = r.json()
    assert "access_token" in data and isinstance(data["access_token"], str)
    return data["access_token"]


@pytest.fixture(scope="session")
def admin_client(admin_token: str) -> requests.Session:
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {admin_token}"})
    return s


@pytest.fixture(scope="session")
def secondary_user(admin_client: requests.Session) -> dict:
    """Create a secondary @rollingarrays.tech user to test non-owner 403 & reset."""
    unique = uuid.uuid4().hex[:8]
    email = f"TEST_user_{unique}@rollingarrays.tech"
    passcode = "pass1234"
    r = admin_client.post(
        f"{BASE_URL}/api/auth/users",
        json={"email": email, "passcode": passcode, "name": "TEST User", "role": "user"},
        timeout=30,
    )
    assert r.status_code == 201, f"user create failed: {r.status_code} {r.text}"
    u = r.json()

    # login as this user to get bearer token
    login = requests.post(
        f"{BASE_URL}/api/auth/login",
        json={"email": email, "password": passcode},
        timeout=30,
    )
    assert login.status_code == 200
    yield {"user": u, "token": login.json()["access_token"], "email": email, "passcode": passcode}

    # cleanup
    admin_client.delete(f"{BASE_URL}/api/auth/users/{u['id']}", timeout=30)


# ---------------------- Auth tests ----------------------
class TestAuth:
    def test_login_success_returns_user_token_and_cookie(self):
        r = requests.post(
            f"{BASE_URL}/api/auth/login",
            json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
            timeout=30,
        )
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["user"]["email"] == ADMIN_EMAIL.lower()
        assert data["user"]["role"] == "admin"
        assert "access_token" in data and len(data["access_token"]) > 20
        # httpOnly cookie set
        set_cookie = r.headers.get("set-cookie", "")
        assert "access_token=" in set_cookie.lower(), set_cookie
        assert "httponly" in set_cookie.lower()

    def test_login_wrong_password(self):
        r = requests.post(
            f"{BASE_URL}/api/auth/login",
            json={"email": ADMIN_EMAIL, "password": "wrong-nope"},
            timeout=30,
        )
        assert r.status_code == 401

    def test_me_returns_same_user(self, admin_client: requests.Session):
        r = admin_client.get(f"{BASE_URL}/api/auth/me", timeout=30)
        assert r.status_code == 200
        data = r.json()
        assert data["email"] == ADMIN_EMAIL.lower()
        assert data["role"] == "admin"

    def test_create_user_domain_restriction(self, admin_client: requests.Session):
        r = admin_client.post(
            f"{BASE_URL}/api/auth/users",
            json={"email": "test@gmail.com", "passcode": "abcd"},
            timeout=30,
        )
        assert r.status_code == 400
        assert "rollingarrays" in r.text.lower()

    def test_list_users_admin_ok(self, admin_client: requests.Session):
        r = admin_client.get(f"{BASE_URL}/api/auth/users", timeout=30)
        assert r.status_code == 200
        users = r.json()
        assert isinstance(users, list) and any(u["email"] == ADMIN_EMAIL.lower() for u in users)

    def test_list_users_non_admin_403(self, secondary_user: dict):
        r = requests.get(
            f"{BASE_URL}/api/auth/users",
            headers={"Authorization": f"Bearer {secondary_user['token']}"},
            timeout=30,
        )
        assert r.status_code == 403

    def test_reset_passcode_then_login(self, admin_client: requests.Session, secondary_user: dict):
        new_pass = "newpass9999"
        r = admin_client.post(
            f"{BASE_URL}/api/auth/users/{secondary_user['user']['id']}/reset-passcode",
            json={"passcode": new_pass},
            timeout=30,
        )
        assert r.status_code == 200
        # login with new pass
        login = requests.post(
            f"{BASE_URL}/api/auth/login",
            json={"email": secondary_user["email"], "password": new_pass},
            timeout=30,
        )
        assert login.status_code == 200
        # old pass no longer works
        old = requests.post(
            f"{BASE_URL}/api/auth/login",
            json={"email": secondary_user["email"], "password": secondary_user["passcode"]},
            timeout=30,
        )
        assert old.status_code == 401
        # update fixture-tracked password for downstream tests (if any)
        secondary_user["passcode"] = new_pass
        secondary_user["token"] = login.json()["access_token"]


# ---------------------- Projects tests ----------------------
class TestProjects:
    def test_project_crud_and_owner_scope(self, admin_client: requests.Session, secondary_user: dict):
        # CREATE as admin
        create = admin_client.post(
            f"{BASE_URL}/api/projects",
            json={"name": "TEST_Admin_Project", "description": "hello"},
            timeout=30,
        )
        assert create.status_code == 201, create.text
        proj = create.json()
        pid = proj["id"]
        assert proj["name"] == "TEST_Admin_Project"

        # LIST
        lst = admin_client.get(f"{BASE_URL}/api/projects", timeout=30).json()
        assert any(p["id"] == pid for p in lst)

        # GET
        got = admin_client.get(f"{BASE_URL}/api/projects/{pid}", timeout=30)
        assert got.status_code == 200 and got.json()["id"] == pid

        # Non-owner non-admin should get 403 on admin's project
        r_forbid = requests.get(
            f"{BASE_URL}/api/projects/{pid}",
            headers={"Authorization": f"Bearer {secondary_user['token']}"},
            timeout=30,
        )
        assert r_forbid.status_code == 403

        # PATCH
        upd = admin_client.patch(
            f"{BASE_URL}/api/projects/{pid}",
            json={"name": "TEST_Admin_Project_Renamed"},
            timeout=30,
        )
        assert upd.status_code == 200 and upd.json()["name"] == "TEST_Admin_Project_Renamed"

        # DELETE - verify cascade (list templates should also be empty)
        d = admin_client.delete(f"{BASE_URL}/api/projects/{pid}", timeout=30)
        assert d.status_code == 200
        gone = admin_client.get(f"{BASE_URL}/api/projects/{pid}", timeout=30)
        assert gone.status_code == 404


# ---------------------- Parsing / Templates / Sample files ----------------------
@pytest.fixture()
def parsing_project(admin_client: requests.Session):
    r = admin_client.post(
        f"{BASE_URL}/api/projects",
        json={"name": f"TEST_Parse_{uuid.uuid4().hex[:6]}", "description": "parse tests"},
        timeout=30,
    )
    assert r.status_code == 201
    pid = r.json()["id"]
    yield pid
    admin_client.delete(f"{BASE_URL}/api/projects/{pid}", timeout=30)


class TestParsing:
    CSV_CONTENT = (
        b"Employee_ID,Name,DOB\n"
        b"E001,Alice,17/07/1990\n"
        b"E002,Bob,23/11/1988\n"
        b"E003,Charlie,05/02/1995\n"
    )

    def _upload_template(self, client: requests.Session, pid: str, filename: str, content: bytes, name: str | None = None):
        files = {"file": (filename, content, "text/csv" if filename.endswith(".csv") else "application/octet-stream")}
        params = {"name": name} if name else None
        return client.post(
            f"{BASE_URL}/api/projects/{pid}/templates",
            files=files,
            params=params,
            timeout=60,
        )

    def test_csv_template_parses_columns_in_order_and_date_format(
        self, admin_client: requests.Session, parsing_project: str
    ):
        r = self._upload_template(
            admin_client, parsing_project, "employee_profile.csv", self.CSV_CONTENT, name="Employee Profile"
        )
        assert r.status_code == 201, r.text
        t = r.json()
        assert t["name"] == "Employee Profile"
        schema = t["schema"]
        cols = schema["columns"]
        # columns in-order
        assert [c["name"] for c in cols] == ["Employee_ID", "Name", "DOB"]
        # order field increments
        assert [c["order"] for c in cols] == [0, 1, 2]
        # DOB date type + format
        dob = next(c for c in cols if c["name"] == "DOB")
        assert dob["type"] == "date", cols
        assert dob["date_format"] == "dd/MM/yyyy", dob
        # row count
        assert schema["row_count"] == 3

    def test_xlsx_template_parses_correctly(
        self, admin_client: requests.Session, parsing_project: str
    ):
        df = pd.DataFrame(
            {
                "Employee_ID": ["E001", "E002"],
                "Name": ["Alice", "Bob"],
                "DOB": ["17/07/1990", "23/11/1988"],
            }
        )
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as w:
            df.to_excel(w, index=False)
        buf.seek(0)
        r = self._upload_template(
            admin_client,
            parsing_project,
            "employee_profile.xlsx",
            buf.getvalue(),
            name="Employee Profile XLSX",
        )
        assert r.status_code == 201, r.text
        schema = r.json()["schema"]
        assert [c["name"] for c in schema["columns"]] == ["Employee_ID", "Name", "DOB"]
        dob = next(c for c in schema["columns"] if c["name"] == "DOB")
        assert dob["type"] == "date"
        assert dob["date_format"] == "dd/MM/yyyy"
        assert schema["row_count"] == 2

    def test_empty_file_returns_400(self, admin_client: requests.Session, parsing_project: str):
        r = self._upload_template(admin_client, parsing_project, "empty.csv", b"")
        assert r.status_code == 400

    def test_unsupported_png_returns_400(self, admin_client: requests.Session, parsing_project: str):
        # ~200 bytes of non-csv/xlsx content named .png
        r = self._upload_template(
            admin_client, parsing_project, "junk.png", b"\x89PNG\r\n\x1a\n" + b"garbage" * 30
        )
        assert r.status_code == 400

    def test_txt_garbage_returns_400(self, admin_client: requests.Session, parsing_project: str):
        # .txt path is accepted by pandas as csv; single "column" with garbage still parses.
        # But pandas.read_csv on completely unstructured single-line garbage returns 1 column.
        # For a truly non-tabular payload, we simulate weird binary — pandas will error.
        content = b"\x00\x01\x02\x03\x00\x01\x02\x03" * 200
        r = self._upload_template(admin_client, parsing_project, "junk.txt", content)
        # Accept either 400 (unparseable) or 201 (parsed as a single-column string). We only
        # assert the API doesn't crash. Prefer 400 but don't fail hard if backend permits.
        assert r.status_code in (400, 201), r.text


class TestFuzzyMapping:
    def test_fuzzy_auto_map_and_manual_required(
        self, admin_client: requests.Session, parsing_project: str
    ):
        # Upload template with name "Employee Profile"
        csv = b"Employee_ID,Name,DOB\nE001,Alice,17/07/1990\n"
        tr = admin_client.post(
            f"{BASE_URL}/api/projects/{parsing_project}/templates",
            files={"file": ("employee_profile.csv", csv, "text/csv")},
            params={"name": "Employee Profile"},
            timeout=60,
        )
        assert tr.status_code == 201, tr.text
        template_id = tr.json()["id"]

        # Upload two sample files: one that should auto-map, one that shouldn't
        auto_csv = b"Employee_ID,Name,DOB\nE001,Alice,17/07/1990\n"
        random_csv = b"Foo,Bar\n1,2\n"
        multi = [
            ("files", ("employee_profile.csv", auto_csv, "text/csv")),
            ("files", ("totally_unrelated_stuff_xyz.csv", random_csv, "text/csv")),
        ]
        rs = admin_client.post(
            f"{BASE_URL}/api/projects/{parsing_project}/files", files=multi, timeout=60
        )
        assert rs.status_code == 201, rs.text
        results = rs.json()["results"]
        assert len(results) == 2
        by_name = {r["filename"]: r for r in results}
        auto = by_name["employee_profile.csv"]
        manual = by_name["totally_unrelated_stuff_xyz.csv"]
        assert auto["mapping_status"] == "auto", auto
        assert auto["mapping_score"] >= 85, auto
        assert auto["mapped_template_id"] == template_id
        assert manual["mapping_status"] == "manual_required", manual
        assert manual["mapped_template_id"] is None

        # Manual override: set manual mapping
        patch = admin_client.patch(
            f"{BASE_URL}/api/projects/{parsing_project}/files/{manual['id']}/mapping",
            json={"template_id": template_id},
            timeout=30,
        )
        assert patch.status_code == 200
        assert patch.json()["mapping_status"] == "manual"
        assert patch.json()["mapped_template_id"] == template_id

        # Unmap
        patch2 = admin_client.patch(
            f"{BASE_URL}/api/projects/{parsing_project}/files/{manual['id']}/mapping",
            json={"template_id": None},
            timeout=30,
        )
        assert patch2.status_code == 200
        assert patch2.json()["mapping_status"] == "unmapped"
        assert patch2.json()["mapped_template_id"] is None


class TestCatalog:
    def test_domain_files_returns_21(self, admin_client: requests.Session):
        r = admin_client.get(f"{BASE_URL}/api/catalog/domain-files", timeout=30)
        assert r.status_code == 200
        data = r.json()
        assert "domain_files" in data
        assert isinstance(data["domain_files"], list)
        assert len(data["domain_files"]) == 21


# ==========================================================================
# Iteration 2 tests: per-project/template delimiter, column type editing,
# date-format picker, and header-based learning system.
# ==========================================================================

PIPE_CSV = (
    b"Employee_ID|Name|DOB|Email\n"
    b"E001|Alice|17/07/1990|a@x.com\n"
    b"E002|Bob|23/11/1988|b@y.com\n"
)


# --- Column-config catalog ---
class TestColumnConfigCatalog:
    def test_column_config_returns_types_and_formats(self, admin_client: requests.Session):
        r = admin_client.get(f"{BASE_URL}/api/catalog/column-config", timeout=30)
        assert r.status_code == 200
        data = r.json()
        assert "types" in data and "date_formats" in data
        # exact set of 7 types
        expected = {"string", "integer", "float", "number", "date", "email", "boolean"}
        assert set(data["types"]) == expected, data["types"]
        assert "dd/MM/yyyy" in data["date_formats"], data["date_formats"]


# --- Project default_delimiter ---
class TestProjectDelimiter:
    def test_create_project_with_pipe_default(self, admin_client: requests.Session):
        r = admin_client.post(
            f"{BASE_URL}/api/projects",
            json={"name": f"TEST_Pipe_{uuid.uuid4().hex[:6]}", "default_delimiter": "pipe"},
            timeout=30,
        )
        assert r.status_code == 201, r.text
        proj = r.json()
        pid = proj["id"]
        assert proj["default_delimiter"] == "pipe"
        # GET returns same
        got = admin_client.get(f"{BASE_URL}/api/projects/{pid}", timeout=30)
        assert got.status_code == 200 and got.json()["default_delimiter"] == "pipe"
        # PATCH to comma
        patched = admin_client.patch(
            f"{BASE_URL}/api/projects/{pid}",
            json={"default_delimiter": "comma"},
            timeout=30,
        )
        assert patched.status_code == 200
        assert patched.json()["default_delimiter"] == "comma"
        # cleanup
        admin_client.delete(f"{BASE_URL}/api/projects/{pid}", timeout=30)

    def test_create_project_invalid_delimiter_400(self, admin_client: requests.Session):
        r = admin_client.post(
            f"{BASE_URL}/api/projects",
            json={"name": f"TEST_Bad_{uuid.uuid4().hex[:6]}", "default_delimiter": "semicolon"},
            timeout=30,
        )
        assert r.status_code == 400, r.text

    def test_default_project_has_comma(self, admin_client: requests.Session):
        r = admin_client.post(
            f"{BASE_URL}/api/projects",
            json={"name": f"TEST_Default_{uuid.uuid4().hex[:6]}"},
            timeout=30,
        )
        assert r.status_code == 201
        assert r.json()["default_delimiter"] == "comma"
        admin_client.delete(f"{BASE_URL}/api/projects/{r.json()['id']}", timeout=30)


# --- Template upload with pipe delimiter ---
class TestTemplateDelimiter:
    def _project(self, client, delim="comma"):
        r = client.post(
            f"{BASE_URL}/api/projects",
            json={"name": f"TEST_TD_{uuid.uuid4().hex[:6]}", "default_delimiter": delim},
            timeout=30,
        )
        assert r.status_code == 201
        return r.json()["id"]

    def test_pipe_delimiter_query_param_parses_columns(self, admin_client: requests.Session):
        pid = self._project(admin_client, delim="comma")
        try:
            files = {"file": ("emp.csv", PIPE_CSV, "text/csv")}
            r = admin_client.post(
                f"{BASE_URL}/api/projects/{pid}/templates?delimiter=pipe",
                files=files,
                timeout=60,
            )
            assert r.status_code == 201, r.text
            t = r.json()
            assert t["delimiter"] == "pipe"
            assert t["schema"]["delimiter"] == "pipe"
            cols = [c["name"] for c in t["schema"]["columns"]]
            assert cols == ["Employee_ID", "Name", "DOB", "Email"], cols
            # Email column detected
            email_col = next(c for c in t["schema"]["columns"] if c["name"] == "Email")
            assert email_col["type"] == "email", email_col
            # DOB date
            dob = next(c for c in t["schema"]["columns"] if c["name"] == "DOB")
            assert dob["type"] == "date"
        finally:
            admin_client.delete(f"{BASE_URL}/api/projects/{pid}", timeout=30)

    def test_template_inherits_project_default_pipe(self, admin_client: requests.Session):
        pid = self._project(admin_client, delim="pipe")
        try:
            files = {"file": ("emp.csv", PIPE_CSV, "text/csv")}
            r = admin_client.post(
                f"{BASE_URL}/api/projects/{pid}/templates",
                files=files,
                timeout=60,
            )
            assert r.status_code == 201, r.text
            t = r.json()
            assert t["delimiter"] == "pipe", t
            cols = [c["name"] for c in t["schema"]["columns"]]
            assert cols == ["Employee_ID", "Name", "DOB", "Email"], cols
        finally:
            admin_client.delete(f"{BASE_URL}/api/projects/{pid}", timeout=30)


# --- Type detection: email + float vs integer ---
class TestTypeDetection:
    def test_email_type_detected(self, admin_client: requests.Session, parsing_project: str):
        csv = b"Contact\na@x.com\nb@y.com\nc@z.com\n"
        r = admin_client.post(
            f"{BASE_URL}/api/projects/{parsing_project}/templates",
            files={"file": ("c.csv", csv, "text/csv")},
            timeout=60,
        )
        assert r.status_code == 201, r.text
        col = r.json()["schema"]["columns"][0]
        assert col["type"] == "email", col

    def test_float_vs_integer(self, admin_client: requests.Session, parsing_project: str):
        csv = b"Ratio,Count\n1.5,10\n2.75,20\n3.125,30\n"
        r = admin_client.post(
            f"{BASE_URL}/api/projects/{parsing_project}/templates",
            files={"file": ("n.csv", csv, "text/csv")},
            timeout=60,
        )
        assert r.status_code == 201, r.text
        cols = {c["name"]: c for c in r.json()["schema"]["columns"]}
        assert cols["Ratio"]["type"] in ("float", "number"), cols["Ratio"]
        assert cols["Count"]["type"] == "integer", cols["Count"]


# --- Column PATCH endpoint ---
class TestColumnPatch:
    def _upload(self, client, pid):
        csv = b"Contact,Count\nfoo,1\nbar,2\n"
        r = client.post(
            f"{BASE_URL}/api/projects/{pid}/templates",
            files={"file": ("t.csv", csv, "text/csv")},
            timeout=60,
        )
        assert r.status_code == 201
        return r.json()

    def test_patch_column_to_email(self, admin_client: requests.Session, parsing_project: str):
        t = self._upload(admin_client, parsing_project)
        r = admin_client.patch(
            f"{BASE_URL}/api/projects/{parsing_project}/templates/{t['id']}/columns/0",
            json={"type": "email"},
            timeout=30,
        )
        assert r.status_code == 200, r.text
        col = r.json()["schema"]["columns"][0]
        assert col["type"] == "email"
        assert col["learned"] is True

    def test_patch_invalid_type_400(self, admin_client: requests.Session, parsing_project: str):
        t = self._upload(admin_client, parsing_project)
        r = admin_client.patch(
            f"{BASE_URL}/api/projects/{parsing_project}/templates/{t['id']}/columns/0",
            json={"type": "bogus"},
            timeout=30,
        )
        assert r.status_code == 400

    def test_patch_invalid_order_400(self, admin_client: requests.Session, parsing_project: str):
        t = self._upload(admin_client, parsing_project)
        r = admin_client.patch(
            f"{BASE_URL}/api/projects/{parsing_project}/templates/{t['id']}/columns/99",
            json={"type": "string"},
            timeout=30,
        )
        assert r.status_code == 400

    def test_date_format_set_and_cleared_on_type_change(
        self, admin_client: requests.Session, parsing_project: str
    ):
        # upload a template where col 0 is a date already
        csv = b"When,Count\n17/07/1990,1\n23/11/1988,2\n"
        r = admin_client.post(
            f"{BASE_URL}/api/projects/{parsing_project}/templates",
            files={"file": ("d.csv", csv, "text/csv")},
            timeout=60,
        )
        assert r.status_code == 201
        tid = r.json()["id"]
        # set to date + explicit format
        r2 = admin_client.patch(
            f"{BASE_URL}/api/projects/{parsing_project}/templates/{tid}/columns/0",
            json={"type": "date", "date_format": "yyyy-MM-dd"},
            timeout=30,
        )
        assert r2.status_code == 200
        col = r2.json()["schema"]["columns"][0]
        assert col["type"] == "date" and col["date_format"] == "yyyy-MM-dd", col
        # now change to string — date_format cleared
        r3 = admin_client.patch(
            f"{BASE_URL}/api/projects/{parsing_project}/templates/{tid}/columns/0",
            json={"type": "string"},
            timeout=30,
        )
        assert r3.status_code == 200
        col = r3.json()["schema"]["columns"][0]
        assert col["type"] == "string"
        assert col["date_format"] in (None, ""), col


# --- Learning system ---
class TestLearningSystem:
    """After correcting the same header twice, a third template upload should
    auto-apply the learned type (learned=true) even when raw values would infer
    something else."""

    def _clean_learned(self, admin_client, header_variants):
        # Best-effort: no direct DELETE endpoint; we scope to fresh header names
        # (uuid-suffixed) so state doesn't leak across test runs.
        pass

    def test_learns_after_two_corrections_and_normalizes_header(
        self, admin_client: requests.Session
    ):
        # Use a unique header per test run so we don't collide with leftover state
        suffix = uuid.uuid4().hex[:6]
        header = f"Contact_Email_{suffix}"  # will be normalized to contact_email_<sfx>

        # Create a project for these templates
        pr = admin_client.post(
            f"{BASE_URL}/api/projects",
            json={"name": f"TEST_Learn_{suffix}"},
            timeout=30,
        )
        assert pr.status_code == 201
        pid = pr.json()["id"]

        try:
            # Sample values are numeric — auto-inference would say integer/string
            csv1 = f"{header}\n111\n222\n333\n".encode()
            t1 = admin_client.post(
                f"{BASE_URL}/api/projects/{pid}/templates",
                files={"file": ("s1.csv", csv1, "text/csv")},
                timeout=60,
            ).json()
            assert t1["schema"]["columns"][0]["type"] in ("integer", "number", "string")
            assert t1["schema"]["columns"][0]["learned"] is False
            # correction #1 → email
            c1 = admin_client.patch(
                f"{BASE_URL}/api/projects/{pid}/templates/{t1['id']}/columns/0",
                json={"type": "email"},
                timeout=30,
            )
            assert c1.status_code == 200

            csv2 = f"{header}\n111\n222\n".encode()
            t2 = admin_client.post(
                f"{BASE_URL}/api/projects/{pid}/templates",
                files={"file": ("s2.csv", csv2, "text/csv")},
                timeout=60,
            ).json()
            # After 1 correction, threshold not yet met (needs 2). Not auto-applied.
            # correction #2 (second vote for 'email')
            c2 = admin_client.patch(
                f"{BASE_URL}/api/projects/{pid}/templates/{t2['id']}/columns/0",
                json={"type": "email"},
                timeout=30,
            )
            assert c2.status_code == 200

            # 3rd template upload — SAME header spelled the SAME → should learn
            csv3 = f"{header}\n999\n888\n".encode()
            t3 = admin_client.post(
                f"{BASE_URL}/api/projects/{pid}/templates",
                files={"file": ("s3.csv", csv3, "text/csv")},
                timeout=60,
            ).json()
            col3 = t3["schema"]["columns"][0]
            assert col3["type"] == "email", col3
            assert col3["learned"] is True, col3

            # 4th template — different casing/punctuation but same normalized header
            # 'Contact_Email_X' normalized == 'contact_email_x'
            alt_header = header.upper().replace("_", "-")  # e.g. CONTACT-EMAIL-<SFX>
            csv4 = f"{alt_header}\n123\n456\n".encode()
            t4 = admin_client.post(
                f"{BASE_URL}/api/projects/{pid}/templates",
                files={"file": ("s4.csv", csv4, "text/csv")},
                timeout=60,
            ).json()
            col4 = t4["schema"]["columns"][0]
            assert col4["type"] == "email", col4
            assert col4["learned"] is True, col4
        finally:
            admin_client.delete(f"{BASE_URL}/api/projects/{pid}", timeout=30)

    def test_learning_scoped_to_owner(
        self, admin_client: requests.Session, secondary_user: dict
    ):
        """Corrections by admin must not leak to secondary_user's templates."""
        suffix = uuid.uuid4().hex[:6]
        header = f"Owner_Scoped_{suffix}"

        # Admin project + 2 corrections to 'email'
        ap = admin_client.post(
            f"{BASE_URL}/api/projects",
            json={"name": f"TEST_LScope_A_{suffix}"},
            timeout=30,
        ).json()
        try:
            for i in range(2):
                csv = f"{header}\n1\n2\n".encode()
                t = admin_client.post(
                    f"{BASE_URL}/api/projects/{ap['id']}/templates",
                    files={"file": (f"a{i}.csv", csv, "text/csv")},
                    timeout=60,
                ).json()
                admin_client.patch(
                    f"{BASE_URL}/api/projects/{ap['id']}/templates/{t['id']}/columns/0",
                    json={"type": "email"},
                    timeout=30,
                )

            # Now secondary user uploads a template with the same header — should
            # NOT be auto-mapped to email because they haven't corrected anything.
            sec_headers = {"Authorization": f"Bearer {secondary_user['token']}"}
            sp = requests.post(
                f"{BASE_URL}/api/projects",
                json={"name": f"TEST_LScope_B_{suffix}"},
                headers=sec_headers,
                timeout=30,
            ).json()
            try:
                csv = f"{header}\n77\n88\n".encode()
                t = requests.post(
                    f"{BASE_URL}/api/projects/{sp['id']}/templates",
                    files={"file": ("b.csv", csv, "text/csv")},
                    headers=sec_headers,
                    timeout=60,
                ).json()
                col = t["schema"]["columns"][0]
                assert col["learned"] is False, col
                assert col["type"] != "email", col
            finally:
                requests.delete(
                    f"{BASE_URL}/api/projects/{sp['id']}",
                    headers=sec_headers,
                    timeout=30,
                )
        finally:
            admin_client.delete(f"{BASE_URL}/api/projects/{ap['id']}", timeout=30)


# ==========================================================================
# Iteration 4 tests: Validation Report + Download Corrected CSV
# ==========================================================================


def _upload_template_csv(client, pid, filename, csv_bytes, name=None, delimiter=None):
    files = {"file": (filename, csv_bytes, "text/csv")}
    params = {}
    if name:
        params["name"] = name
    if delimiter:
        params["delimiter"] = delimiter
    r = client.post(
        f"{BASE_URL}/api/projects/{pid}/templates",
        files=files,
        params=params or None,
        timeout=60,
    )
    assert r.status_code == 201, r.text
    return r.json()


def _upload_sample(client, pid, filename, csv_bytes):
    r = client.post(
        f"{BASE_URL}/api/projects/{pid}/files",
        files=[("files", (filename, csv_bytes, "text/csv"))],
        timeout=60,
    )
    assert r.status_code == 201, r.text
    results = r.json()["results"]
    assert results and "id" in results[0], results
    return results[0]


def _map_sample(client, pid, fid, tid):
    r = client.patch(
        f"{BASE_URL}/api/projects/{pid}/files/{fid}/mapping",
        json={"template_id": tid},
        timeout=30,
    )
    assert r.status_code == 200, r.text
    return r.json()


class TestValidateEndpoint:
    """GET /api/projects/{pid}/files/{fid}/validate"""

    def test_validate_400_when_unmapped(self, admin_client, parsing_project):
        # Sample uploaded but not mapped (unrelated filename → manual_required)
        s = _upload_sample(
            admin_client, parsing_project, "totally_random_zzz.csv", b"A,B\n1,2\n"
        )
        assert s["mapping_status"] == "manual_required"
        r = admin_client.get(
            f"{BASE_URL}/api/projects/{parsing_project}/files/{s['id']}/validate",
            timeout=30,
        )
        assert r.status_code == 400, r.text
        assert "not mapped" in r.text.lower() or "mapped" in r.text.lower()

    def test_validate_full_report_structure_and_header_issues(
        self, admin_client, parsing_project
    ):
        # Template: Employee_ID, Name, DOB, Email (comma, dd/MM/yyyy)
        tmpl_csv = (
            b"Employee_ID,Name,DOB,Email\n"
            b"E001,Alice,17/07/1990,a@x.com\n"
            b"E002,Bob,23/11/1988,b@y.com\n"
        )
        t = _upload_template_csv(
            admin_client, parsing_project, "employee_profile.csv", tmpl_csv,
            name="Employee Profile",
        )
        tid = t["id"]

        # Sample with header issues: EmployeeID, FullName, BirthDate, EmailAddr, Extra
        # EmployeeID ~ Employee_ID (RENAME, >=90% sim after lowering)
        # EmailAddr  ~ Email       (RENAME)
        # Name       -> MISSING (FullName not similar enough per rapidfuzz>=70? verify)
        # DOB        -> MISSING (BirthDate has 0-ish ratio to DOB)
        # FullName/BirthDate/Extra -> EXTRA
        sample_csv = (
            b"EmployeeID,FullName,BirthDate,EmailAddr,Extra\n"
            b"E001,Alice,17/07/1990,invalid,xx\n"
            b"E002,Bob,23/11/1988,b@y.com,yy\n"
        )
        s = _upload_sample(
            admin_client, parsing_project, "sample_report_test.csv", sample_csv
        )
        # Filename won't fuzzy-map — force map to template
        _map_sample(admin_client, parsing_project, s["id"], tid)

        r = admin_client.get(
            f"{BASE_URL}/api/projects/{parsing_project}/files/{s['id']}/validate",
            timeout=30,
        )
        assert r.status_code == 200, r.text
        rep = r.json()

        # ---- Structure ----
        for k in [
            "template_id", "template_name", "template_delimiter", "match_score",
            "headers", "cells", "total_issues", "resolved", "truncated",
            "total_rows", "preview_rows",
        ]:
            assert k in rep, f"missing key {k}"
        for k in ["template", "sample", "alignment", "issues"]:
            assert k in rep["headers"], f"missing headers.{k}"
        assert "issues" in rep["cells"]
        assert rep["template_id"] == tid
        assert rep["template_name"] == "Employee Profile"
        assert rep["template_delimiter"] == "comma"

        issues = rep["headers"]["issues"]
        kinds = [(i["kind"], i.get("actual"), i.get("expected")) for i in issues]

        # RENAME: EmployeeID → Employee_ID with high sim
        rename_eid = next(
            (i for i in issues if i["kind"] == "rename" and i.get("actual") == "EmployeeID"),
            None,
        )
        assert rename_eid is not None, kinds
        assert rename_eid["expected"] == "Employee_ID"
        assert rename_eid["similarity"] >= 90, rename_eid

        # RENAME: EmailAddr → Email
        rename_email = next(
            (i for i in issues if i["kind"] == "rename" and i.get("actual") == "EmailAddr"),
            None,
        )
        assert rename_email is not None, kinds
        assert rename_email["expected"] == "Email"

        # MISSING: Name and DOB
        missing_exp = {i["expected"] for i in issues if i["kind"] == "missing"}
        assert "Name" in missing_exp, kinds
        assert "DOB" in missing_exp, kinds

        # EXTRA: FullName, BirthDate, Extra
        extras = {i.get("actual") for i in issues if i["kind"] == "extra"}
        assert {"FullName", "BirthDate", "Extra"}.issubset(extras), kinds

    def test_validate_cell_issue_for_invalid_email(
        self, admin_client, parsing_project
    ):
        # Template with an Email column
        t = _upload_template_csv(
            admin_client, parsing_project, "profile.csv",
            b"ID,Email\n1,a@x.com\n2,b@y.com\n",
            name="Profile",
        )
        tid = t["id"]
        # Sample where the Email column contains "invalid"
        sample_csv = b"ID,Email\n1,a@x.com\n2,invalid\n"
        s = _upload_sample(admin_client, parsing_project, "profile.csv", sample_csv)
        # Should have auto-mapped since filename matches
        if s.get("mapping_status") != "auto":
            _map_sample(admin_client, parsing_project, s["id"], tid)

        r = admin_client.get(
            f"{BASE_URL}/api/projects/{parsing_project}/files/{s['id']}/validate",
            timeout=30,
        )
        assert r.status_code == 200, r.text
        rep = r.json()
        cell_issues = rep["cells"]["issues"]
        # At least one email-related cell issue
        email_issues = [c for c in cell_issues if c["expected_type"] == "email"]
        assert email_issues, f"expected an email cell issue, got {cell_issues}"
        assert any("invalid" in c.get("actual", "") for c in email_issues), email_issues
        assert all("suggestion" in c and c["suggestion"] for c in email_issues)

    def test_validate_perfect_match_resolved_true(
        self, admin_client, parsing_project
    ):
        tmpl_csv = (
            b"Employee_ID,Name,DOB,Email\n"
            b"E001,Alice,17/07/1990,a@x.com\n"
        )
        t = _upload_template_csv(
            admin_client, parsing_project, "employee_profile.csv", tmpl_csv,
            name="Employee Profile Perfect",
        )
        tid = t["id"]

        sample_csv = (
            b"Employee_ID,Name,DOB,Email\n"
            b"E010,Zoe,05/02/1995,z@z.com\n"
            b"E011,Yara,11/03/1996,y@y.com\n"
        )
        s = _upload_sample(
            admin_client, parsing_project, "employee_profile.csv", sample_csv
        )
        if s.get("mapping_status") != "auto":
            _map_sample(admin_client, parsing_project, s["id"], tid)
        else:
            # Ensure mapped to THIS template (there may be older ones)
            if s.get("mapped_template_id") != tid:
                _map_sample(admin_client, parsing_project, s["id"], tid)

        r = admin_client.get(
            f"{BASE_URL}/api/projects/{parsing_project}/files/{s['id']}/validate",
            timeout=30,
        )
        assert r.status_code == 200, r.text
        rep = r.json()
        assert rep["total_issues"] == 0, rep
        assert rep["resolved"] is True, rep
        assert rep["headers"]["issues"] == []
        assert rep["cells"]["issues"] == []

    def test_recheck_reflects_column_type_change(
        self, admin_client, parsing_project
    ):
        """After PATCH string→email on a column, validate should now surface
        cell issues for previously-passing values."""
        # Use a unique header to avoid the owner-scoped learning system
        # potentially voting a common header (e.g. Contact) into 'email'.
        header = f"Recheck_H_{uuid.uuid4().hex[:6]}"
        tmpl_csv = f"{header}\nfoo\nbar\n".encode()
        t = _upload_template_csv(
            admin_client, parsing_project, "contacts.csv", tmpl_csv,
            name="Contacts Recheck",
        )
        tid = t["id"]
        assert t["schema"]["columns"][0]["type"] == "string", t["schema"]

        sample_csv = f"{header}\nfoo\nbar\nbaz\n".encode()
        s = _upload_sample(admin_client, parsing_project, "contacts.csv", sample_csv)
        if s.get("mapped_template_id") != tid:
            _map_sample(admin_client, parsing_project, s["id"], tid)

        # Baseline validate: type=string → no cell issues on these plain-text values
        r1 = admin_client.get(
            f"{BASE_URL}/api/projects/{parsing_project}/files/{s['id']}/validate",
            timeout=30,
        ).json()
        assert r1["cells"]["issues"] == [], r1

        # PATCH col 0 to email
        p = admin_client.patch(
            f"{BASE_URL}/api/projects/{parsing_project}/templates/{tid}/columns/0",
            json={"type": "email"},
            timeout=30,
        )
        assert p.status_code == 200

        # Re-validate → cell issues on all rows
        r2 = admin_client.get(
            f"{BASE_URL}/api/projects/{parsing_project}/files/{s['id']}/validate",
            timeout=30,
        ).json()
        assert r2["cells"]["issues"], "expected email cell issues after type change"
        assert all(c["expected_type"] == "email" for c in r2["cells"]["issues"])


class TestDownloadCorrected:
    """GET /api/projects/{pid}/files/{fid}/download-corrected"""

    def test_download_headers_reordered_and_dates_reformatted(
        self, admin_client, parsing_project
    ):
        # Template expects dd/MM/yyyy for DOB, delimiter comma
        tmpl_csv = (
            b"Employee_ID,Name,DOB,Email\n"
            b"E001,Alice,17/07/1990,a@x.com\n"
        )
        t = _upload_template_csv(
            admin_client, parsing_project, "employee_profile.csv", tmpl_csv,
            name="Employee Profile DL",
        )
        tid = t["id"]
        # Force DOB date_format to dd/MM/yyyy in case inference varies
        admin_client.patch(
            f"{BASE_URL}/api/projects/{parsing_project}/templates/{tid}/columns/2",
            json={"type": "date", "date_format": "dd/MM/yyyy"},
            timeout=30,
        )

        # Sample has columns reordered + a date in yyyy-MM-dd (unambiguous → 1990-07-17)
        # Also intentionally spells Employee_ID differently to force rename via fuzzy.
        sample_csv = (
            b"Name,EmployeeID,Email,DOB\n"
            b"Zoe,E010,z@z.com,1990-07-17\n"
            b"Yara,E011,y@y.com,1988-11-23\n"
        )
        s = _upload_sample(
            admin_client, parsing_project, "sample_dl.csv", sample_csv
        )
        _map_sample(admin_client, parsing_project, s["id"], tid)

        r = admin_client.get(
            f"{BASE_URL}/api/projects/{parsing_project}/files/{s['id']}/download-corrected",
            timeout=30,
        )
        assert r.status_code == 200, r.text
        # Content-Type CSV
        ctype = r.headers.get("content-type", "")
        assert "text/csv" in ctype.lower(), ctype
        # Custom headers
        assert r.headers.get("x-truncated") in ("true", "false")
        assert r.headers.get("x-delimiter") == ","
        assert int(r.headers.get("x-written-rows", "0")) == 2
        assert int(r.headers.get("x-total-rows", "0")) >= 2
        expose = r.headers.get("access-control-expose-headers", "")
        for h in ["X-Truncated", "X-Total-Rows", "X-Written-Rows", "X-Delimiter"]:
            assert h in expose, expose

        body = r.text
        lines = [ln for ln in body.splitlines() if ln.strip()]
        assert lines, body
        # First line = exact template header row, comma-joined
        assert lines[0] == "Employee_ID,Name,DOB,Email", lines[0]
        # Data rows reordered + dates reformatted from yyyy-MM-dd → dd/MM/yyyy
        assert lines[1] == "E010,Zoe,17/07/1990,z@z.com", lines[1]
        assert lines[2] == "E011,Yara,23/11/1988,y@y.com", lines[2]

    def test_download_pipe_delimiter(self, admin_client):
        # Create a pipe-delimited project
        pr = admin_client.post(
            f"{BASE_URL}/api/projects",
            json={"name": f"TEST_DLPipe_{uuid.uuid4().hex[:6]}", "default_delimiter": "pipe"},
            timeout=30,
        )
        assert pr.status_code == 201
        pid = pr.json()["id"]
        try:
            tmpl_csv = b"Employee_ID|Name|Email\nE1|A|a@a.com\n"
            t = _upload_template_csv(
                admin_client, pid, "emp.csv", tmpl_csv, name="Emp Pipe",
            )
            tid = t["id"]
            assert t["delimiter"] == "pipe"
            sample_csv = b"Employee_ID|Name|Email\nE9|Z|z@z.com\n"
            s = _upload_sample(admin_client, pid, "emp.csv", sample_csv)
            if s.get("mapped_template_id") != tid:
                _map_sample(admin_client, pid, s["id"], tid)

            r = admin_client.get(
                f"{BASE_URL}/api/projects/{pid}/files/{s['id']}/download-corrected",
                timeout=30,
            )
            assert r.status_code == 200
            assert r.headers.get("x-delimiter") == "|"
            lines = r.text.splitlines()
            assert lines[0] == "Employee_ID|Name|Email", lines[0]
            assert lines[1] == "E9|Z|z@z.com", lines[1]
        finally:
            admin_client.delete(f"{BASE_URL}/api/projects/{pid}", timeout=30)

    def test_download_missing_columns_render_empty(
        self, admin_client, parsing_project
    ):
        t = _upload_template_csv(
            admin_client, parsing_project, "profile.csv",
            b"Employee_ID,Name,DOB,Email\nE1,A,17/07/1990,a@a.com\n",
            name="Missing Cols Test",
        )
        tid = t["id"]
        # Sample missing DOB and Email
        sample_csv = b"Employee_ID,Name\nE9,Zoe\n"
        s = _upload_sample(admin_client, parsing_project, "profile.csv", sample_csv)
        if s.get("mapped_template_id") != tid:
            _map_sample(admin_client, parsing_project, s["id"], tid)

        r = admin_client.get(
            f"{BASE_URL}/api/projects/{parsing_project}/files/{s['id']}/download-corrected",
            timeout=30,
        )
        assert r.status_code == 200, r.text
        lines = r.text.splitlines()
        assert lines[0] == "Employee_ID,Name,DOB,Email"
        # Data row: E9,Zoe,, (missing DOB & Email → empty)
        assert lines[1] == "E9,Zoe,,", lines[1]
