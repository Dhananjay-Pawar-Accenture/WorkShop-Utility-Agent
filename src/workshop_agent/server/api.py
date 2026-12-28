"""REST API used by the React frontend."""
import os
import shutil
import tempfile
import threading
import traceback
import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from workshop_agent.agent import claude_login
# from workshop_agent.agent.enrich import parse_date  # only for the disabled meeting date input
from workshop_agent.db import database as db
from workshop_agent.db import hana
from workshop_agent.pipeline import run_pipeline
from workshop_agent.readers.documents import READERS, read_any
from workshop_agent.server.auth import current_user

router = APIRouter(prefix="/api", dependencies=[Depends(current_user)])

MAX_UPLOAD_BYTES = 2 * 1024**3  # 2 GB per file; long video recordings are large
_AUDIO_VIDEO = {".mp3", ".wav", ".m4a", ".mp4", ".mkv", ".webm", ".ogg", ".flac"}
_lock = threading.Lock()  # one analysis at a time (Whisper is heavy)


def _save(upload: UploadFile, folder: Path) -> Path:
    dest = folder / Path(upload.filename or "upload").name
    with dest.open("wb") as f:
        shutil.copyfileobj(upload.file, f)
    return dest


def _who(claims: dict) -> str:
    return str(claims.get("email") or claims.get("user_name") or claims.get("name") or claims.get("sub") or "")


def _job(name, recording, transcript, notes, folder, mode, workshop_id, meeting_date, user=""):
    run = str(uuid.uuid4())
    hana.run_id.set(run)
    hana.run_user.set(user)
    with _lock:
        try:
            hana.log_event("INFO", "start", f"Run started: {name} ({mode})",
                           {"workshop_id": workshop_id, "mode": mode,
                            "files": [p.name for p in (recording, transcript, *notes) if p is not None]})
            run_pipeline(name, recording, transcript, notes, "", mode=mode, workshop_id=workshop_id,
                         meeting_date=meeting_date)
            hana.log_event("INFO", "finish", f"Run finished: {name}", {"workshop_id": workshop_id})
        except Exception as e:
            # status is already set to "failed" in the DB
            hana.log_event("ERROR", "finish", f"Run failed: {type(e).__name__}: {e}"[:5000],
                           traceback.format_exc())
        finally:
            shutil.rmtree(folder, ignore_errors=True)


@router.post("/workshops", status_code=202)
async def create_workshop(
    background: BackgroundTasks,
    name: str = Form(...),
    mode: str = Form("workshop"),
    # meeting_date: str = Form(""),  # meeting date input: disabled, it is read from the material
    # scope: str = Form(""),  # scope items: disabled
    recording: UploadFile | None = File(None),
    transcript: UploadFile | None = File(None),
    notes: list[UploadFile] = File(default_factory=list),
    claims: dict = Depends(current_user),
):
    if mode not in ("workshop", "meeting"):
        raise HTTPException(400, "mode must be 'workshop' or 'meeting'")
    meeting_date = ""  # always detected from the material (see agent/meeting_date.py)
    # md = parse_date(meeting_date)  # meeting date input: disabled
    # if meeting_date.strip() and md is None:
    #     raise HTTPException(400, "Meeting date is not a valid date (use YYYY-MM-DD)")
    # meeting_date = md.isoformat() if md else ""
    if not recording and not transcript:
        raise HTTPException(400, "Provide a recording or a transcript file")
    if recording and Path(recording.filename or "").suffix.lower() not in _AUDIO_VIDEO:
        raise HTTPException(400, "Unsupported recording type")

    folder = Path(tempfile.mkdtemp(prefix="workshop_"))
    try:
        rec = _save(recording, folder) if recording else None
        tr = _save(transcript, folder) if transcript else None
        note_paths = [_save(n, folder) for n in notes if n.filename]
        for f in (rec, tr, *note_paths):
            if f is not None and f.stat().st_size > MAX_UPLOAD_BYTES:
                raise HTTPException(413, f"{f.name} is larger than {MAX_UPLOAD_BYTES // 1024**2} MB")
        if tr is not None:
            if tr.suffix.lower() not in READERS:
                raise HTTPException(400, f"Unsupported transcript type {tr.suffix or '(none)'}; use " + ", ".join(READERS))
            try:
                text = read_any(tr)
            except Exception:
                raise HTTPException(400, "The transcript file could not be read (is it corrupt or password-protected?)")
            if not text.strip():
                raise HTTPException(400, "The transcript file is empty")
        if rec is not None and rec.stat().st_size == 0:
            raise HTTPException(400, "The recording file is empty")
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise

    db.init_db()
    # Create the row now so a queued run is visible immediately (status 'created').
    wid = db.create_workshop(name, str(rec or tr or ""), "", mode, meeting_date)  # scope disabled: pass scope here
    background.add_task(_job, name, rec, tr, note_paths, folder, mode, wid, meeting_date, _who(claims))
    return {"accepted": True, "id": wid}


def _hana(fn, *a, **k):
    if not hana.enabled():
        return {"enabled": False, "detail": "HANA logging is not configured on this server.", "rows": []}
    try:
        return {"enabled": True, **fn(*a, **k)}
    except Exception as e:
        raise HTTPException(502, f"Could not read the log table: {type(e).__name__}: {e}"[:300])


@router.get("/logs")
def get_logs(limit: int = 200, level: str = "", run_id: str = ""):
    """This agent's activity log (table AGENT_LOG_WORKSHOP_AGENT), newest first."""
    return _hana(lambda: {"table": hana.LOG_TABLE, "rows": hana.list_logs(limit, level, run_id)})


@router.get("/logs/llm-calls")
def get_llm_calls(limit: int = 100):
    """This agent's rows in the shared LLM_GATEWAY_CALLS table, with totals."""
    return _hana(lambda: {"table": hana.CALLS_TABLE, **hana.list_llm_calls(limit)})


@router.get("/claude/status")
def claude_status():
    if os.getenv("AICORE_KEY_FILE"):
        return {"loggedIn": True, "detail": "Using SAP AI Core"}
    if os.getenv("ANTHROPIC_API_KEY"):
        return {"loggedIn": True, "detail": "Using the server's ANTHROPIC_API_KEY"}
    return claude_login.status()


@router.post("/claude/login")
def claude_start_login():
    try:
        claude_login.login()
    except RuntimeError as e:
        raise HTTPException(500, str(e))
    return {"started": True, "message": "A browser tab opened - finish signing in to Claude, then press Check."}


# Scope items endpoint: disabled (commented out) together with the UI picker.
# @router.get("/scope-items")
# def scope_items():
#     """Scope items the user can pick from (the project scope list, or the sample if none is set up)."""
#     from workshop_agent.navigator import get_navigator
#
#     try:
#         items = get_navigator().list_scope_items()
#     except Exception:  # e.g. export file missing, or a live navigator without listing support
#         return []
#     return [{"id": i.id, "name": i.name, "area": i.area, "status": i.status} for i in items]


@router.get("/workshops")
def list_workshops():
    db.init_db()
    return db.list_workshops()


@router.get("/workshops/{wid}")
def get_workshop(wid: int):
    w = db.get_workshop(wid)
    if not w:
        raise HTTPException(404, "Workshop not found")
    w["outputs"] = [
        {"id": o["id"], "kind": o["kind"], "name": Path(o["path"]).name} for o in db.list_outputs(wid)
    ]
    return w


@router.delete("/workshops/{wid}", status_code=204)
def delete_workshop(wid: int):
    w = db.get_workshop(wid)
    if not w:
        raise HTTPException(404, "Workshop not found")
    if w["status"] in ("created", "transcribing", "analysing", "generating"):
        raise HTTPException(409, "Still running")
    for path in db.delete_workshop(wid):
        Path(path).unlink(missing_ok=True)


@router.get("/workshops/{wid}/analysis")
def get_analysis(wid: int):
    a = db.get_analysis(wid)
    if a is None:
        raise HTTPException(404, "Analysis not available")
    return a


@router.get("/workshops/{wid}/outputs/{oid}")
def download_output(wid: int, oid: int):
    for o in db.list_outputs(wid):
        if o["id"] == oid and Path(o["path"]).is_file():
            return FileResponse(o["path"], filename=Path(o["path"]).name)
    raise HTTPException(404, "File not found")
