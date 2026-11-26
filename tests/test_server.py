import json

import pytest
from fastapi.testclient import TestClient

from workshop_agent import pipeline
from workshop_agent.config import settings
from workshop_agent.server.app import create_app

CARD = "/.well-known/agent-card.json"


def rpc(client, text, headers=None):
    body = {
        "jsonrpc": "2.0",
        "id": "1",
        "method": "SendMessage",
        "params": {"message": {"messageId": "m1", "role": "ROLE_USER", "parts": [{"text": text}]}},
    }
    return client.post("/", json=body, headers={"A2A-Version": "1.0", **(headers or {})})


@pytest.fixture
def env(tmp_path, monkeypatch):
    inp = tmp_path / "input"
    inp.mkdir()
    (inp / "t.txt").write_text("[00:01] hi", encoding="utf-8")
    report = tmp_path / "r.docx"
    report.write_bytes(b"x")
    monkeypatch.setattr(settings, "input_dir", inp)
    monkeypatch.setattr(
        pipeline, "run_pipeline",
        lambda **kw: {"workshop_id": 1, "status": "done", "outputs": [str(report)]},
    )
    monkeypatch.delenv("WORKSHOP_AGENT_TOKEN", raising=False)


def test_agent_card(env):
    r = TestClient(create_app()).get(CARD)
    assert r.status_code == 200
    assert r.json()["name"] == "Workshop Analysis Agent"


def test_send_message_completes(env):
    task = rpc(TestClient(create_app()), json.dumps({"transcript": "t.txt"})).json()["result"]["task"]
    assert task["status"]["state"] == "TASK_STATE_COMPLETED"
    assert any(p.get("filename") == "r.docx" for a in task["artifacts"] for p in a["parts"])


def test_bad_input_asks_for_input(env):
    task = rpc(TestClient(create_app()), "not json").json()["result"]["task"]
    assert task["status"]["state"] == "TASK_STATE_INPUT_REQUIRED"


def test_paths_outside_input_rejected(env):
    task = rpc(TestClient(create_app()), json.dumps({"transcript": "../../secret.txt"})).json()["result"]["task"]
    assert task["status"]["state"] == "TASK_STATE_INPUT_REQUIRED"


def test_bearer_token(env, monkeypatch):
    monkeypatch.setenv("WORKSHOP_AGENT_TOKEN", "secret")
    c = TestClient(create_app())
    assert c.get(CARD).status_code == 200
    assert rpc(c, "{}").status_code == 401
    ok = rpc(c, json.dumps({"transcript": "t.txt"}), {"Authorization": "Bearer secret"})
    assert ok.status_code == 200