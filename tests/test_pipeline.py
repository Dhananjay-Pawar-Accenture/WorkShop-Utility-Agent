import json

from workshop_agent.config import settings
from workshop_agent.db import database as db
from workshop_agent.pipeline import run_pipeline

ANALYSIS = {
    "summary": {"title": "T", "agenda": [], "attendees": [], "outcomes": ["O"]},
    "action_items": [], "open_issues": [], "requirements": [],
    "kdds": [], "risks_dependencies": [],
}


def test_pipeline_without_claude(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "db_path", tmp_path / "t.db")
    monkeypatch.setattr(settings, "output_dir", tmp_path / "out")
    transcript = tmp_path / "t.txt"
    transcript.write_text("[00:01] hello", encoding="utf-8")
    analysis = tmp_path / "a.json"
    analysis.write_text(json.dumps(ANALYSIS), encoding="utf-8")

    result = run_pipeline("W", transcript_file=transcript, scope_text="BD6", analysis_file=analysis)

    assert result["status"] == "done"
    assert len(result["outputs"]) == 3
    assert db.get_analysis(result["workshop_id"])["summary"]["title"] == "T"