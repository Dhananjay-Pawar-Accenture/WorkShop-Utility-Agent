from datetime import date, datetime

import pytest
from docx import Document

from workshop_agent import pipeline
from workshop_agent.agent.meeting_date import detect, from_document, from_filename
from workshop_agent.config import settings


@pytest.mark.parametrize("name,expected", [
    ("Workshop 2026-11-10.mp4", date(2026, 11, 10)),
    ("Recording_20261110_0930.mp4", date(2026, 11, 10)),
    ("OTC fit gap 10-Nov-2026.docx", date(2026, 11, 10)),
    ("Meeting Nov 10, 2026 notes.txt", date(2026, 11, 10)),
    ("notes.txt", None),
    ("v2026-13-45.txt", None),          # impossible date
    ("call_20991231.mp4", None),        # future date ignored
    ("order 12345678.txt", None),       # digits that are not a date
])
def test_date_from_filename(name, expected):
    assert from_filename(name) == expected


def test_date_from_docx_properties(tmp_path):
    p = tmp_path / "t.docx"
    d = Document()
    d.add_paragraph("hi")
    d.core_properties.created = datetime(2026, 11, 3, 10, 0)
    d.save(p)
    assert from_document(p) == date(2026, 11, 3)
    assert from_document(tmp_path / "missing.docx") is None


def test_detect_prefers_filename_then_nothing(tmp_path):
    t = tmp_path / "kickoff 2026-10-05.txt"
    t.write_text("x")
    assert detect(None, t) == (date(2026, 10, 5), "file name")
    u = tmp_path / "plain.txt"
    u.write_text("x")
    assert detect(None, u) == (None, "")


def _run(tmp_path, monkeypatch, name, ai_date="", typed=""):
    monkeypatch.setattr(settings, "db_path", tmp_path / "m.db")
    monkeypatch.setattr(settings, "output_dir", tmp_path / "out")
    monkeypatch.setattr(pipeline, "analyze", lambda *a, **k: {
        "mode": "workshop", "meeting_date": ai_date,
        "summary": {"title": "T", "agenda": [], "attendees": [], "outcomes": []},
        "kdds": [{"id": "K1", "status": "Agreed", "criticality": "Low"}],
        "action_items": [], "risks_dependencies": []})
    t = tmp_path / name
    t.write_text("[00:01] hi", encoding="utf-8")
    pipeline.run_pipeline("x", transcript_file=t, mode="workshop", meeting_date=typed)
    from workshop_agent.db import database as db
    return db.get_analysis(db.list_workshops()[0]["id"])


def test_pipeline_order_typed_then_ai_then_filename(tmp_path, monkeypatch):
    a = _run(tmp_path, monkeypatch, "call 2026-01-02.txt", ai_date="2026-03-04", typed="2026-05-06")
    assert (a["meeting_date"], a["meeting_date_source"], a["kdds"][0]["due_date"]) == ("2026-05-06", "entered", "14-May-2026")
    a = _run(tmp_path, monkeypatch, "call 2026-01-02.txt", ai_date="2026-03-04")
    assert (a["meeting_date"], a["meeting_date_source"]) == ("2026-03-04", "stated in the material")
    a = _run(tmp_path, monkeypatch, "call 2026-01-02.txt")
    assert (a["meeting_date"], a["meeting_date_source"], a["kdds"][0]["due_date"]) == ("2026-01-02", "file name", "10-Jan-2026")


def test_pipeline_without_any_date_leaves_dates_blank(tmp_path, monkeypatch):
    a = _run(tmp_path, monkeypatch, "plain.txt")
    assert a["meeting_date"] == "" and a["meeting_date_source"] == ""
    assert a["kdds"][0]["meeting_date"] == "" and a["kdds"][0]["due_date"] == ""
