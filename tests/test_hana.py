from contextlib import contextmanager
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from workshop_agent.db import hana
from workshop_agent.server.app import create_app


class FakeCursor:
    def __init__(self, db):
        self.db, self.rows = db, []

    def execute(self, sql, params=()):
        self.db.statements.append((sql, params))
        if sql.startswith("SELECT COUNT"):
            self.rows = [(3, 100, 50, 140, 1)]
        elif "FROM \"LLM_GATEWAY_CALLS\"" in sql:
            self.rows = [("k1", datetime(2026, 1, 2, 3, 4, 5), 200, None, "sonnet", 10, 5, 0, 15, 1200, "rg", "dep")]
        elif sql.startswith("SELECT ID"):
            self.rows = [(7, "run-1", datetime(2026, 1, 2, 3, 4, 5), "a@b.c", "INFO", "start", "hello", None)]

    def fetchall(self):
        return self.rows

    def fetchone(self):
        return self.rows[0]


class FakeConn:
    def __init__(self):
        self.statements, self.commits = [], 0

    def cursor(self):
        return FakeCursor(self)

    def commit(self):
        self.commits += 1


@pytest.fixture
def fake(monkeypatch):
    conn = FakeConn()

    @contextmanager
    def _connect():
        yield conn

    monkeypatch.setenv("HDI_CREDENTIALS_DIR", "/nonexistent")
    monkeypatch.setattr(hana, "_connect", _connect)
    return conn


def test_everything_is_a_noop_without_hana(monkeypatch):
    monkeypatch.delenv("HDI_CREDENTIALS_DIR", raising=False)
    assert not hana.enabled()
    hana.log_event("INFO", "start", "x")  # must not raise
    hana.record_llm_call(status=200, duration_ms=1)


def test_log_event_inserts_into_own_table(fake):
    hana.log_event("ERROR", "finish", "boom", {"a": 1}, user="me@x.com", run="r1")
    sql, params = fake.statements[0]
    assert '"AGENT_LOG_WORKSHOP_AGENT"' in sql
    assert params[0] == "r1" and params[2] == "me@x.com" and params[3] == "ERROR" and params[5] == "boom"
    assert params[6] == '{"a": 1}'
    assert fake.commits == 1


def test_log_event_never_raises(monkeypatch):
    monkeypatch.setenv("HDI_CREDENTIALS_DIR", "/nonexistent")

    @contextmanager
    def broken():
        raise RuntimeError("db down")
        yield

    monkeypatch.setattr(hana, "_connect", broken)
    hana.log_event("INFO", "x", "y")
    hana.record_llm_call(status=500, duration_ms=1)


def test_llm_call_goes_to_shared_table_with_weighted_tokens(fake):
    hana.record_llm_call(status=200, duration_ms=1500, resource_group="rg", deployment_id="d1",
                         usage={"input_tokens": 100, "output_tokens": 50, "cache_read_tokens": 0,
                                "cache_creation_input_tokens": 10, "cache_read_input_tokens": 200})
    sql, p = fake.statements[0]
    assert '"LLM_GATEWAY_CALLS"' in sql
    assert p[3] == "workshop-agent" and p[5] == 200 and p[6] == "aicore-direct"
    assert p[8:13] == (100, 50, 10, 200, 100 + 50 + 10 + 20)  # cache reads weigh 0.1
    assert p[13:16] == (1500, "rg", "d1")


def test_api_endpoints(fake, monkeypatch, tmp_path):
    from workshop_agent.config import settings

    monkeypatch.setattr(settings, "db_path", tmp_path / "t.db")
    monkeypatch.delenv("AAD_TENANT_ID", raising=False)
    c = TestClient(create_app())
    r = c.get("/api/logs?level=info").json()
    assert r["enabled"] and r["rows"][0]["message"] == "hello" and r["rows"][0]["timestamp"] == "2026-01-02 03:04:05"
    assert "LEVEL = ?" in fake.statements[0][0] and fake.statements[0][1][0] == "INFO"
    r = c.get("/api/logs/llm-calls").json()
    assert r["totals"]["calls"] == 3 and r["rows"][0]["status"] == 200


def test_api_reports_disabled(monkeypatch, tmp_path):
    from workshop_agent.config import settings

    monkeypatch.setattr(settings, "db_path", tmp_path / "t.db")
    monkeypatch.delenv("HDI_CREDENTIALS_DIR", raising=False)
    monkeypatch.delenv("AAD_TENANT_ID", raising=False)
    r = TestClient(create_app()).get("/api/logs").json()
    assert r["enabled"] is False and r["rows"] == []
