import argparse
import json
from pathlib import Path

from workshop_agent.agent.analyze import analyze
from workshop_agent.db import database as db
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
    on_stage=None,
    mode: str = "workshop",
    workshop_id: int | None = None,
) -> dict:
    """Run the full workshop analysis. analysis_file skips the Claude call (for testing).

    on_stage, if given, is called with "transcribe", "analyse" or "generate" as each stage starts.
    """

    def stage(key: str) -> None:
        if on_stage:
            on_stage(key)

    db.init_db()
    wid = workshop_id or db.create_workshop(name, str(recording or transcript_file or ""), scope_text, mode)
    try:
        if transcript_file:
            transcript = Path(transcript_file).read_text(encoding="utf-8")
        elif recording:
            from workshop_agent.tools.transcribe import transcribe

            db.set_status(wid, "transcribing")
            stage("transcribe")
            transcript = transcribe(recording)
        else:
            raise ValueError("Provide a recording or a transcript file")
        db.save_transcript(wid, transcript)

        notes = "\n\n".join(f"[{Path(p).name}]\n{read_any(p)}" for p in notes_files)
        scope = _scope_text(scope_text)

        db.set_status(wid, "analysing")
        stage("analyse")
        if analysis_file:
            analysis = json.loads(Path(analysis_file).read_text(encoding="utf-8"))
            analysis.setdefault("mode", mode)
        else:
            analysis = analyze(transcript, scope, notes, mode)
        db.save_analysis(wid, analysis)

        db.set_status(wid, "generating")
        stage("generate")
        paths = build_all(analysis, f"workshop_{wid}")
        for p in paths:
            db.add_output(wid, p.suffix.lstrip("."), str(p))

        db.set_status(wid, "done")
        return {"workshop_id": wid, "status": "done", "outputs": [str(p) for p in paths]}
    except Exception:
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
    ap.add_argument("--analysis", help="existing analysis JSON; skips the Claude call")
    a = ap.parse_args()
    result = run_pipeline(a.name, a.recording, a.transcript, a.notes, a.scope, a.analysis, mode=a.mode)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()