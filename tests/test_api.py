import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from workshop_agent.config import settings
from workshop_agent.db import database as db
from workshop_agent.server import api, auth
from workshop_agent.server.app import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "db_path", tmp_path / "t.db")
    monkeypatch.delenv("AAD_TENANT_ID", raising=False)
    monkeypatch.delenv("WORKSHOP_AGENT_TOKEN", raising=False)
    calls = []
    monkeypatch.setattr(api, "run_pipeline", lambda *a, **k: calls.append((a, k)))
    c = TestClient(create_app())
    c.calls = calls
    return c


def _txt(name="t.txt", body=b"[00:01] hello"):
    return {"transcript": (name, body, "text/plain")}


# ---------- creating runs ----------
def test_create_meeting_and_workshop_pass_mode(client):
    for mode in ("meeting", "workshop"):
        r = client.post("/api/workshops", data={"name": "x", "mode": mode}, files=_txt())
        assert r.status_code == 202
    assert [c[1]["mode"] for c in client.calls] == ["meeting", "workshop"]


def test_run_row_exists_immediately_and_is_reused_by_pipeline(client):
    r = client.post("/api/workshops", data={"name": "Q", "mode": "meeting"}, files=_txt())
    wid = r.json()["id"]
    row = client.get(f"/api/workshops/{wid}").json()
    assert row["status"] == "created" and row["mode"] == "meeting"
    assert client.calls[0][1]["workshop_id"] == wid  # pipeline reuses this row, no duplicate


def test_default_mode_is_workshop(client):
    client.post("/api/workshops", data={"name": "x"}, files=_txt())
    assert client.calls[0][1]["mode"] == "workshop"


def test_rejects_bad_mode(client):
    r = client.post("/api/workshops", data={"name": "x", "mode": "bogus"}, files=_txt())
    assert r.status_code == 400 and not client.calls


def test_requires_recording_or_transcript(client):
    assert client.post("/api/workshops", data={"name": "x", "mode": "meeting"}).status_code == 400


def test_rejects_unsupported_recording_type(client):
    r = client.post("/api/workshops", data={"name": "x"},
                    files={"recording": ("evil.exe", b"MZ", "application/octet-stream")})
    assert r.status_code == 400 and not client.calls


def test_requires_name(client):
    assert client.post("/api/workshops", files=_txt()).status_code == 422


def test_path_traversal_filename_is_flattened(client):
    client.post("/api/workshops", data={"name": "x"},
                files={"transcript": ("../../evil.txt", b"hi", "text/plain")})
    transcript_path = client.calls[0][0][2]
    assert transcript_path.name == "evil.txt"  # directory parts stripped


# ---------- listing / reading ----------
def test_list_get_and_404(client):
    db.init_db()
    wid = db.create_workshop("A", "", "", "meeting")
    rows = client.get("/api/workshops").json()
    assert rows[0]["mode"] == "meeting" and rows[0]["id"] == wid
    assert client.get(f"/api/workshops/{wid}").json()["outputs"] == []
    assert client.get("/api/workshops/999").status_code == 404
    assert client.get(f"/api/workshops/{wid}/analysis").status_code == 404


def test_download_output(client, tmp_path):
    db.init_db()
    wid = db.create_workshop("A")
    f = tmp_path / "r.docx"
    f.write_bytes(b"data")
    db.add_output(wid, "docx", str(f))
    oid = client.get(f"/api/workshops/{wid}").json()["outputs"][0]["id"]
    r = client.get(f"/api/workshops/{wid}/outputs/{oid}")
    assert r.status_code == 200 and r.content == b"data"
    assert client.get(f"/api/workshops/{wid}/outputs/9999").status_code == 404


# ---------- deleting ----------
@pytest.mark.parametrize("status", ["done", "failed"])
def test_finished_runs_can_be_deleted_with_files(client, tmp_path, status):
    db.init_db()
    wid = db.create_workshop("A")
    f = tmp_path / "r.docx"
    f.write_bytes(b"x")
    db.add_output(wid, "docx", str(f))
    db.set_status(wid, status)
    assert client.delete(f"/api/workshops/{wid}").status_code == 204
    assert client.get(f"/api/workshops/{wid}").status_code == 404
    assert not f.exists()


@pytest.mark.parametrize("status", ["created", "transcribing", "analysing", "generating"])
def test_in_progress_runs_cannot_be_deleted(client, status):
    db.init_db()
    wid = db.create_workshop("A")
    db.set_status(wid, status)
    assert client.delete(f"/api/workshops/{wid}").status_code == 409
    assert client.get(f"/api/workshops/{wid}").status_code == 200


def test_startup_marks_orphaned_runs_failed(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "db_path", tmp_path / "o.db")
    db.init_db()
    a, b = db.create_workshop("A"), db.create_workshop("B")
    db.set_status(a, "analysing")
    db.set_status(b, "done")
    create_app()
    assert db.get_workshop(a)["status"] == "failed"
    assert db.get_workshop(b)["status"] == "done"


def test_old_database_without_mode_column_is_migrated(tmp_path, monkeypatch):
    import sqlite3

    path = tmp_path / "old.db"
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE workshops (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, "
                "recording_path TEXT, scope_items TEXT DEFAULT '', status TEXT DEFAULT 'created', "
                "created_at TEXT NOT NULL)")
    con.execute("INSERT INTO workshops (name, created_at) VALUES ('old','2026-01-01')")
    con.commit()
    con.close()
    monkeypatch.setattr(settings, "db_path", path)
    db.init_db()
    assert db.list_workshops()[0]["mode"] == "workshop"


# ---------- claude login routes ----------
def test_claude_status_and_login_routes(client, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(api.claude_login, "status", lambda: {"loggedIn": True, "detail": "ok"})
    assert client.get("/api/claude/status").json() == {"loggedIn": True, "detail": "ok"}
    started = []
    monkeypatch.setattr(api.claude_login, "login", lambda: started.append(1))
    assert client.post("/api/claude/login").json()["started"] is True and started
    monkeypatch.setattr(api.claude_login, "login", lambda: (_ for _ in ()).throw(RuntimeError("no cli")))
    assert client.post("/api/claude/login").status_code == 500


def test_claude_status_with_api_key(client, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    assert client.get("/api/claude/status").json()["loggedIn"] is True


# ---------- Entra token validation ----------
@pytest.fixture
def secured(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "db_path", tmp_path / "s.db")
    monkeypatch.setenv("AAD_TENANT_ID", "tid")
    monkeypatch.setenv("AAD_CLIENT_ID", "cid")
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    class FakeJwks:
        def get_signing_key_from_jwt(self, _t):
            return type("K", (), {"key": key.public_key()})()

    monkeypatch.setattr(auth, "_jwks", FakeJwks())

    def token(**over):
        claims = {"aud": "api://cid", "iss": "https://login.microsoftonline.com/tid/v2.0",
                  "exp": time.time() + 300}
        claims.update(over)
        return jwt.encode(claims, key, algorithm="RS256", headers={"kid": "x"})

    c = TestClient(create_app())
    c.token = token
    return c


def _bearer(t):
    return {"Authorization": f"Bearer {t}"}


def test_auth_accepts_valid_token(secured):
    assert secured.get("/api/workshops", headers=_bearer(secured.token())).status_code == 200


@pytest.mark.parametrize("override", [
    {"aud": "other"}, {"iss": "https://evil"}, {"exp": time.time() - 10},
])
def test_auth_rejects_bad_tokens(secured, override):
    assert secured.get("/api/workshops", headers=_bearer(secured.token(**override))).status_code == 401


def test_auth_rejects_missing_and_garbage(secured):
    assert secured.get("/api/workshops").status_code == 401
    assert secured.get("/api/workshops", headers=_bearer("garbage")).status_code == 401
    assert secured.post("/api/claude/login").status_code == 401


# ---------- robustness: encodings, empty/oversize uploads, failure reasons ----------
def test_decode_text_handles_bom_utf8_and_windows_ansi():
    from workshop_agent.readers.documents import decode_text

    assert decode_text("José – ok".encode("utf-8")) == "José – ok"
    assert decode_text(b"\xef\xbb\xbfhello") == "hello"  # BOM stripped
    assert decode_text("José – ok".encode("cp1252")) == "José – ok"  # Notepad "ANSI"


def test_empty_or_blank_transcript_is_rejected_and_temp_folder_cleaned(client):
    r = client.post("/api/workshops", data={"name": "x"}, files=_txt(body=b"   \n  "))
    assert r.status_code == 400 and "empty" in r.json()["detail"]
    assert not client.calls and client.get("/api/workshops").json() == []  # no phantom run row


def test_empty_recording_is_rejected(client):
    r = client.post("/api/workshops", data={"name": "x"}, files={"recording": ("a.mp3", b"", "audio/mpeg")})
    assert r.status_code == 400


def test_oversize_upload_is_rejected(client, monkeypatch):
    monkeypatch.setattr(api, "MAX_UPLOAD_BYTES", 10)
    r = client.post("/api/workshops", data={"name": "x"}, files=_txt(body=b"x" * 50))
    assert r.status_code == 413 and not client.calls


def test_failure_reason_is_stored_and_returned(tmp_path, monkeypatch):
    from workshop_agent import pipeline

    monkeypatch.setattr(settings, "db_path", tmp_path / "e.db")
    monkeypatch.setattr(pipeline, "analyze", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("Not signed in to Claude")))
    t = tmp_path / "t.txt"
    t.write_text("[00:01] hi", encoding="utf-8")
    with pytest.raises(RuntimeError):
        pipeline.run_pipeline("x", transcript_file=t)
    c = TestClient(create_app())
    w = c.get(f"/api/workshops/{db.list_workshops()[0]['id']}").json()
    assert w["status"] == "failed" and "Not signed in to Claude" in w["error"]


def test_pipeline_reads_ansi_transcript(tmp_path, monkeypatch):
    from workshop_agent import pipeline

    monkeypatch.setattr(settings, "db_path", tmp_path / "a.db")
    monkeypatch.setattr(settings, "output_dir", tmp_path / "out")
    seen = {}
    monkeypatch.setattr(pipeline, "analyze", lambda t, *a, **k: seen.setdefault("t", t) and
                        {"mode": "meeting", "summary": {"title": "T", "agenda": [], "attendees": [],
                                                        "key_points": [], "decisions": []}, "action_items": []})
    t = tmp_path / "t.txt"
    t.write_bytes("[00:01] José: décision".encode("cp1252"))
    pipeline.run_pipeline("x", transcript_file=t, mode="meeting")
    assert "José: décision" in seen["t"]


def test_docx_and_pdf_transcripts_are_accepted(client, tmp_path):
    from docx import Document

    d = tmp_path / "t.docx"
    doc = Document()
    doc.add_paragraph("[00:01] hello from word")
    doc.save(d)
    r = client.post("/api/workshops", data={"name": "x"}, files={"transcript": ("t.docx", d.read_bytes(), "application/octet-stream")})
    assert r.status_code == 202
    assert client.post("/api/workshops", data={"name": "x"}, files={"transcript": ("t.vtt", b"WEBVTT\n\nhi", "text/vtt")}).status_code == 202


def test_bad_transcript_types_are_rejected(client):
    assert client.post("/api/workshops", data={"name": "x"}, files={"transcript": ("t.exe", b"MZ", "x/y")}).status_code == 400
    assert client.post("/api/workshops", data={"name": "x"}, files={"transcript": ("t.docx", b"not a docx", "x/y")}).status_code == 400


# Scope item endpoint tests: disabled together with the endpoint (see server/api.py).
# def test_scope_items_endpoint_lists_project_scope(client):
#     items = client.get("/api/scope-items").json()
#     ids = {i["id"] for i in items}
#     assert {"BD9", "BD6", "7Z1"} <= ids and len(items) == len(ids)  # one entry per ID
#     bd6 = next(i for i in items if i["id"] == "BD6")
#     assert bd6["status"].startswith("Out of scope") and bd6["name"] == "Credit management"
#
#
# def test_scope_items_endpoint_survives_missing_file(client, monkeypatch):
#     from workshop_agent import navigator
#
#     monkeypatch.setattr(navigator, "get_navigator", lambda: (_ for _ in ()).throw(FileNotFoundError()))
#     assert client.get("/api/scope-items").json() == []


def test_meeting_date_is_not_an_input_any_more(client):
    # a date sent by a client is ignored; the pipeline detects it from the material
    r = client.post("/api/workshops", data={"name": "x", "meeting_date": "2026-11-10"}, files=_txt())
    assert r.status_code == 202 and client.calls[-1][1]["meeting_date"] == ""


# Disabled together with the meeting date input (kept for re-enabling):
# def test_meeting_date_is_validated_stored_and_passed_to_pipeline(client):
#     ok = client.post("/api/workshops", data={"name": "x", "meeting_date": "2026-12-10"}, files=_txt())
#     assert ok.status_code == 202
#     assert client.calls[-1][1]["meeting_date"] == "2026-12-10"
#     assert client.get(f"/api/workshops/{ok.json()['id']}").json()["meeting_date"] == "2026-12-10"
#     bad = client.post("/api/workshops", data={"name": "x", "meeting_date": "tomorrow"}, files=_txt())
#     assert bad.status_code == 400
#     assert client.post("/api/workshops", data={"name": "x"}, files=_txt()).status_code == 202  # optional
