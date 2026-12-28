import argparse
import json
from pathlib import Path

from workshop_agent.agent.analyze import analyze
from workshop_agent.agent.enrich import enrich, parse_date
from workshop_agent.agent.meeting_date import detect
from workshop_agent.db import database as db
from workshop_agent.db import hana
from workshop_agent.navigator import get_navigator, parse_scope_ids, scope_context
from workshop_agent.outputs.build_docs import build_all
from workshop_agent.readers.documents import read_any


def _scope_text(scope_text: str) -> str:
    ids = parse_scope_ids(scope_text)
    if not ids:
        return ""
    try:
        return scope_context(ids, get_navigator())
    except FileNotFoundError:
        return "Scope items (Process Navigator export not found): " + ", ".join(ids)


def run_pipeline(
    name: str,
    recording=None,
    transcript_file=None,
    notes_files=(),
    scope_text: str = "",
    analysis_file=None,
    mode: str = "workshop",
    workshop_id: int | None = None,
    meeting_date: str = "",
) -> dict:
    """Run the full analysis. analysis_file skips the Claude call (for testing)."""
    db.init_db()
    wid = workshop_id or db.create_workshop(name, str(recording or transcript_file or ""), scope_text, mode, meeting_date)
    try:
        if transcript_file:
            transcript = read_any(transcript_file)
        elif recording:
            from workshop_agent.tools.transcribe import transcribe

            db.set_status(wid, "transcribing")
            hana.log_event("INFO", "progress", "Status: transcribing")
            transcript = transcribe(recording)
        else:
            raise ValueError("Provide a recording or a transcript file")
        db.save_transcript(wid, transcript)

        notes = "\n\n".join(f"[{Path(p).name}]\n{read_any(p)}" for p in notes_files)
        scope = _scope_text(scope_text)

        db.set_status(wid, "analysing")
        hana.log_event("INFO", "progress", "Status: analysing")
        if analysis_file:
            analysis = json.loads(Path(analysis_file).read_text(encoding="utf-8"))
            analysis.setdefault("mode", mode)
        else:
            analysis = analyze(transcript, scope, notes, mode)
        # Meeting date: typed by the user > stated in the material (AI) > file name / file metadata.
        source = "entered" if parse_date(meeting_date) else ""
        if not source and parse_date(analysis.get("meeting_date")):
            source = "stated in the material"
        if not source:
            guess, how = detect(recording, transcript_file, notes_files)
            if guess:
                meeting_date, source = guess.isoformat(), how
        enrich(analysis, meeting_date)  # criticality / person / calculated due dates
        analysis["meeting_date_source"] = source if analysis.get("meeting_date") else ""
        db.save_analysis(wid, analysis)

        db.set_status(wid, "generating")
        hana.log_event("INFO", "progress", "Status: generating")
        paths = build_all(analysis, f"workshop_{wid}")
        for p in paths:
            db.add_output(wid, p.suffix.lstrip("."), str(p))

        db.set_status(wid, "done")
        return {"workshop_id": wid, "status": "done", "outputs": [str(p) for p in paths]}
    except Exception as e:
        db.set_error(wid, f"{type(e).__name__}: {e}"[:500])
        db.set_status(wid, "failed")
        raise


def main() -> None:
    ap = argparse.ArgumentParser(description="Run the workshop analysis pipeline")
    ap.add_argument("--name", required=True)
    ap.add_argument("--recording")
    ap.add_argument("--transcript")
    ap.add_argument("--notes", nargs="*", default=[])
    ap.add_argument("--scope", default="")
    ap.add_argument("--mode", choices=["workshop", "meeting"], default="workshop")
    ap.add_argument("--meeting-date", default="", help="date of the meeting, e.g. 2026-12-10")
    ap.add_argument("--analysis", help="existing analysis JSON; skips the Claude call")
    a = ap.parse_args()
    result = run_pipeline(a.name, a.recording, a.transcript, a.notes, a.scope, a.analysis, mode=a.mode, meeting_date=a.meeting_date)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()