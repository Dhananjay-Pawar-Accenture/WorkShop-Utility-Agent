import asyncio
import shutil
import uuid
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse

from workshop_agent import pipeline
from workshop_agent.config import settings
from workshop_agent.db import database as db

router = APIRouter()

AUDIO_VIDEO = {".mp3", ".wav", ".mp4", ".m4a", ".mkv", ".webm", ".ogg", ".flac"}
DOC_TYPES = {".docx", ".pptx", ".xlsx", ".pdf", ".txt", ".md"}
DOWNLOAD_KINDS = {"docx", "xlsx", "pptx"}
MAX_UPLOAD_BYTES = 1024**3  # 1 GB per file

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Workshop Analysis Agent</title>
<style>
  body{font-family:Segoe UI,Arial,sans-serif;max-width:680px;margin:2rem auto;padding:0 1rem;color:#222}
  h1{color:#7500c0}
  label{display:block;margin-top:1rem;font-weight:600}
  small{color:#666;font-weight:400}
  input[type=text],input[type=password]{width:100%;padding:.5rem;box-sizing:border-box}
  button{margin-top:1.2rem;padding:.6rem 1.4rem;background:#7500c0;color:#fff;border:0;
         border-radius:6px;cursor:pointer;font-size:1rem}
  button:disabled{opacity:.5}
  .dl{margin:.4rem .4rem 0 0}
  .err{color:#b00020}
</style></head><body>
<h1>Workshop Analysis Agent</h1>
<p>Upload a recording (or a transcript) plus optional notes, deck and scope list, then run.</p>
<form id="f">
  <label>Workshop name <input type="text" name="name" value="Workshop" required></label>
  <label>Scope item IDs <small>(for example BD6, J45, 1EM)</small>
    <input type="text" name="scope"></label>
  <label>Recording <small>(.mp3 .wav .mp4 .m4a ...)</small>
    <input type="file" name="recording" accept="audio/*,video/*"></label>
  <label>...or a transcript <small>(.txt)</small>
    <input type="file" name="transcript" accept=".txt"></label>
  <label>Notes, deck, scope list <small>(.docx .pptx .xlsx .pdf .txt)</small>
    <input type="file" name="documents" multiple></label>
  <label>Access token <small>(only if the server requires one)</small>
    <input type="password" id="token" autocomplete="off"></label>
  <button id="run" type="submit">Run analysis</button>
</form>
<div id="status"></div>
<script>
const f = document.getElementById('f');
const st = document.getElementById('status');
const btn = document.getElementById('run');

function authHeaders() {
  const t = document.getElementById('token').value.trim();
  return t ? {Authorization: 'Bearer ' + t} : {};
}
function showError(msg) {
  st.innerHTML = '<p class="err"></p>';
  st.firstChild.textContent = msg;
}
async function download(id, kind) {
  const r = await fetch('/ui/download/' + id + '/' + kind, {headers: authHeaders()});
  if (!r.ok) { showError('Download failed (' + r.status + ')'); return; }
  const blob = await r.blob();
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'workshop_' + id + '.' + kind;
  a.click();
  URL.revokeObjectURL(a.href);
}
f.addEventListener('submit', async (e) => {
  e.preventDefault();
  btn.disabled = true;
  st.textContent = 'Running... this can take a few minutes for long recordings.';
  try {
    const r = await fetch('/ui/run', {method: 'POST', body: new FormData(f), headers: authHeaders()});
    const j = await r.json();
    if (!r.ok) { showError(j.detail || 'Failed'); return; }
    st.innerHTML = '<p>Done. Workshop #' + j.workshop_id + '</p>';
    for (const kind of ['docx', 'xlsx', 'pptx']) {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'dl';
      b.textContent = 'Download ' + kind.toUpperCase();
      b.onclick = () => download(j.workshop_id, kind);
      st.appendChild(b);
    }
  } catch (err) {
    showError('Error: ' + err);
  } finally {
    btn.disabled = false;
  }
});
</script></body></html>
"""


def _is_upload(value) -> bool:
    return hasattr(value, "filename") and bool(value.filename)


def _save(upload, folder: Path, allowed: set[str]) -> Path:
    name = Path(upload.filename).name
    if Path(name).suffix.lower() not in allowed:
        raise HTTPException(400, f"Unsupported file type: {name}")
    dest = folder / name
    with dest.open("wb") as out:
        shutil.copyfileobj(upload.file, out)
    if dest.stat().st_size > MAX_UPLOAD_BYTES:
        dest.unlink()
        raise HTTPException(413, f"File too large: {name}")
    return dest


@router.get("/", response_class=HTMLResponse, include_in_schema=False)
async def index() -> str:
    return PAGE


@router.post("/ui/run")
async def run(request: Request) -> dict:
    form = await request.form()
    recording, transcript = form.get("recording"), form.get("transcript")
    documents = [d for d in form.getlist("documents") if _is_upload(d)]
    if not (_is_upload(recording) or _is_upload(transcript)):
        raise HTTPException(400, "Upload a recording or a transcript")

    folder = settings.input_dir / "uploads" / uuid.uuid4().hex
    folder.mkdir(parents=True, exist_ok=True)
    rec_path = _save(recording, folder, AUDIO_VIDEO) if _is_upload(recording) else None
    tr_path = _save(transcript, folder, {".txt"}) if _is_upload(transcript) else None
    notes = [_save(d, folder, DOC_TYPES) for d in documents]

    try:
        result = await asyncio.to_thread(
            pipeline.run_pipeline,
            name=str(form.get("name") or "Workshop"),
            recording=rec_path,
            transcript_file=tr_path,
            notes_files=notes,
            scope_text=str(form.get("scope") or ""),
        )
    except Exception as exc:
        raise HTTPException(500, f"Workshop analysis failed: {exc}") from exc
    return {"workshop_id": result["workshop_id"], "status": result["status"]}


@router.get("/ui/download/{workshop_id}/{kind}")
async def download(workshop_id: int, kind: str) -> FileResponse:
    if kind not in DOWNLOAD_KINDS:
        raise HTTPException(404, "Unknown file type")
    with db.connect() as c:
        row = c.execute(
            "SELECT path FROM outputs WHERE workshop_id=? AND kind=? ORDER BY id DESC LIMIT 1",
            (workshop_id, kind),
        ).fetchone()
    if not row or not Path(row["path"]).is_file():
        raise HTTPException(404, "Output not found")
    return FileResponse(row["path"], filename=Path(row["path"]).name)