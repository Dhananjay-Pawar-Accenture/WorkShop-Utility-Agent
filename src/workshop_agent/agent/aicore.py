"""LLM access through SAP AI Core (used on Kyma, where the service key is mounted as a file).

Env: AICORE_KEY_FILE (service key JSON), AICORE_RESOURCE_GROUP (default "default"),
optional AICORE_DEPLOYMENT_ID (else the first RUNNING deployment whose model name contains
AICORE_MODEL, default "claude"), AICORE_MAX_TOKENS.
"""
import json
import os
import time

import httpx

from workshop_agent.agent.claude_login import parse_json
from workshop_agent.db import hana

_token: tuple[str, float] = ("", 0.0)
_deployment_url: str | None = None


def _key() -> dict:
    with open(os.environ["AICORE_KEY_FILE"], encoding="utf-8") as f:
        return json.load(f)


def _bearer(key: dict) -> str:
    global _token
    if _token[0] and time.time() < _token[1]:
        return _token[0]
    r = httpx.post(key["url"].rstrip("/") + "/oauth/token", data={"grant_type": "client_credentials"},
                   auth=(key["clientid"], key["clientsecret"]), timeout=30)
    r.raise_for_status()
    d = r.json()
    _token = (d["access_token"], time.time() + int(d.get("expires_in", 3600)) - 60)
    return _token[0]


def _headers(key: dict) -> dict:
    return {"Authorization": f"Bearer {_bearer(key)}",
            "AI-Resource-Group": os.getenv("AICORE_RESOURCE_GROUP", "default")}


def _find_deployment(key: dict) -> str:
    """URL of the model deployment to call."""
    global _deployment_url
    if _deployment_url:
        return _deployment_url
    api = key["serviceurls"]["AI_API_URL"].rstrip("/")
    wanted = os.getenv("AICORE_DEPLOYMENT_ID")
    if wanted:
        _deployment_url = f"{api}/v2/inference/deployments/{wanted}"
        return _deployment_url
    needle = os.getenv("AICORE_MODEL", "claude").lower()
    r = httpx.get(f"{api}/v2/lm/deployments", params={"status": "RUNNING"}, headers=_headers(key), timeout=30)
    r.raise_for_status()
    for d in r.json().get("resources", []):
        model = (d.get("details", {}).get("resources", {}).get("backend_details", {}).get("model", {}) or {})
        if needle in str(model.get("name", "")).lower() or needle in str(d.get("scenarioId", "")).lower():
            _deployment_url = d.get("deploymentUrl") or f"{api}/v2/inference/deployments/{d['id']}"
            return _deployment_url
    raise RuntimeError(f"No RUNNING AI Core deployment matching '{needle}' in resource group "
                       f"'{os.getenv('AICORE_RESOURCE_GROUP', 'default')}'. Set AICORE_DEPLOYMENT_ID.")


def ask(prompt: str, system: str, timeout: int = 600) -> str:
    """One model call; every call (also failures) is recorded in the shared LLM_GATEWAY_CALLS table."""
    started = time.time()
    status, error, usage, dep = 0, None, {}, ""
    try:
        key = _key()
        url = _find_deployment(key).rstrip("/")
        dep = url.split("/")[-1]
        text, status, usage = _invoke(key, url, prompt, system, timeout)
        return text
    except Exception as e:
        error = type(e).__name__
        status = status or (getattr(e, "status", 0) or 500)
        raise
    finally:
        hana.record_llm_call(status=status or 200, duration_ms=int((time.time() - started) * 1000),
                             error_type=error, usage=usage, resource_group=os.getenv("AICORE_RESOURCE_GROUP", "default"),
                             deployment_id=dep, model_family=os.getenv("AICORE_MODEL_FAMILY", "sonnet"))


class _HttpError(RuntimeError):
    def __init__(self, status: int, text: str):
        super().__init__(f"AI Core returned {status}: {text[:300]}")
        self.status = status


def _invoke(key: dict, url: str, prompt: str, system: str, timeout: int) -> tuple[str, int, dict]:
    body = {"anthropic_version": "bedrock-2023-05-31",
            "max_tokens": int(os.getenv("AICORE_MAX_TOKENS", "16000")),
            "system": system,
            "messages": [{"role": "user", "content": prompt}]}
    r = httpx.post(url + "/invoke", json=body, headers=_headers(key), timeout=timeout)
    if r.status_code >= 400:
        raise _HttpError(r.status_code, r.text)
    d = r.json()
    return "".join(b.get("text", "") for b in d.get("content", [])), r.status_code, d.get("usage") or {}


def ask_json(prompt: str, system: str) -> dict:
    t = ask(prompt, system)
    try:
        return parse_json(t)
    except Exception as e:
        retry = (prompt + f"\n\nYour previous reply was not valid JSON ({e}). Reply again with ONLY one "
                 "valid JSON object: no comments, no trailing commas, no text outside the braces.")
        return parse_json(ask(retry, system))
