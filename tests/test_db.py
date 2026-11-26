from workshop_agent.config import settings
from workshop_agent.db import database as db


def test_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "db_path", tmp_path / "test.db")
    db.init_db()
    wid = db.create_workshop("W1", "x.mp3", "BD6, J45")
    db.save_transcript(wid, "[00:01] hello")
    db.save_analysis(wid, {"summary": {"title": "T"}})
    assert db.get_transcript(wid) == "[00:01] hello"
    assert db.get_analysis(wid)["summary"]["title"] == "T"