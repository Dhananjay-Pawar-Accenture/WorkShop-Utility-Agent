"""SAP HANA (HDI) access: this agent's activity log and the shared AI-call log.

Tables in the shared HDI container (growActive-tools-hdi):
  AGENT_LOG_WORKSHOP_AGENT  this agent's own log (created by db/deploy-job.yaml)
  LLM_GATEWAY_CALLS         one row per LLM call, shared by all agents (we only INSERT our own rows)

Enabled only when HDI_CREDENTIALS_DIR points at the mounted binding (one file per key: host, port,
user, password, schema, certificate). Without it every function is a no-op, so local runs and tests
need no database. Writes never raise: logging must not break an analysis.
"""
import json
import logging
import os
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone

log = logging.getLogger("workshop_agent.hana")

AGENT_NAME = os.getenv("AGENT_NAME", "workshop-agent")
LOG_TABLE = "AGENT_LOG_WORKSHOP_AGENT"
CALLS_TABLE = "LLM_GATEWAY_CALLS"

# Who/which run the current thread is working for (set by the job runner, read by the LLM client).
run_id: ContextVar[str] = ContextVar("run_id", default="")
run_user: ContextVar[str] = ContextVar("run_user", default="")


def enabled() -> bool:
    return bool(os.getenv("HDI_CREDENTIALS_DIR"))


def _creds() -> dict:
    d = os.environ["HDI_CREDENTIALS_DIR"]
    return {k: open(os.path.join(d, k), encoding="utf-8").read().strip()
            for k in ("host", "port", "user", "password", "schema", "certificate")}


@contextmanager
def _connect():
    from hdbcli import dbapi  # imported here: only needed (and installed) where HANA is configured

    c = _creds()
    cn = dbapi.connect(address=c["host"], port=int(c["port"]), user=c["user"], password=c["password"],
                       encrypt=True, sslValidateCertificate=True, sslTrustStore=c["certificate"],
                       currentSchema=c["schema"], connectTimeout=15000, communicationTimeout=30000)
    try:
        yield cn
    finally:
        cn.close()


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)  # HANA TIMESTAMP, UTC


def _text(v):
    return v.read() if hasattr(v, "read") else v


def log_event(level: str, step: str, message: str, details=None, *, user: str | None = None,
              run: str | None = None) -> None:
    """Append one row to AGENT_LOG_WORKSHOP_AGENT (best-effort)."""
    if not enabled():
        return
    try:
        if details is not None and not isinstance(details, str):
            details = json.dumps(details, default=str, ensure_ascii=False)
        with _connect() as cn:
            cn.cursor().execute(
                f'INSERT INTO "{LOG_TABLE}" (RUN_ID, "TIMESTAMP", "USER", LEVEL, STEP, MESSAGE, DETAILS) '
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (run if run is not None else run_id.get() or None, _now(),
                 (user if user is not None else run_user.get() or "")[:256], level[:16], step[:64],
                 (message or "")[:5000], details))
            cn.commit()
    except Exception as e:
        log.warning("could not write agent log: %s", e)


def record_llm_call(*, status: int, duration_ms: int, error_type: str | None = None, usage: dict | None = None,
                    resource_group: str = "", deployment_id: str = "", model_family: str = "sonnet") -> None:
    """Insert one row into the shared LLM_GATEWAY_CALLS table (best-effort)."""
    if not enabled():
        return
    u = usage or {}
    inp, out = int(u.get("input_tokens") or 0), int(u.get("output_tokens") or 0)
    cw, cr = int(u.get("cache_creation_input_tokens") or 0), int(u.get("cache_read_input_tokens") or 0)
    weighted = inp + out + cw + round(cr * float(os.getenv("CACHE_READ_WEIGHT", "0.1")))  # same weight as the gateway
    try:
        with _connect() as cn:
            cn.cursor().execute(
                f'INSERT INTO "{CALLS_TABLE}" (CALL_KEY, CALLED_AT, CLIENT, AGENT, MODEL_FAMILY, STATUS, ORIGIN, '
                "ERROR_TYPE, INPUT_TOKENS, OUTPUT_TOKENS, CACHE_WRITE_TOKENS, CACHE_READ_TOKENS, WEIGHTED_TOKENS, "
                "DURATION_MS, RESOURCE_GROUP, DEPLOYMENT_ID) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (uuid.uuid4().hex, _now(), AGENT_NAME, AGENT_NAME, model_family[:16], status, "aicore-direct",
                 (error_type or None) and error_type[:128], inp, out, cw, cr, weighted, duration_ms,
                 resource_group[:64], deployment_id[:32]))
            cn.commit()
    except Exception as e:
        log.warning("could not write LLM call row: %s", e)


def _iso(v):
    return v.isoformat(sep=" ", timespec="seconds") if isinstance(v, datetime) else v


def list_logs(limit: int = 200, level: str = "", run: str = "") -> list[dict]:
    where, args = [], []
    if level:
        where.append("LEVEL = ?")
        args.append(level.upper())
    if run:
        where.append("RUN_ID = ?")
        args.append(run)
    sql = (f'SELECT ID, RUN_ID, "TIMESTAMP", "USER", LEVEL, STEP, MESSAGE, DETAILS FROM "{LOG_TABLE}"'
           + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY ID DESC LIMIT ?")
    with _connect() as cn:
        cur = cn.cursor()
        cur.execute(sql, (*args, max(1, min(limit, 1000))))
        return [{"id": r[0], "run_id": r[1], "timestamp": _iso(r[2]), "user": r[3], "level": r[4], "step": r[5],
                 "message": r[6], "details": (_text(r[7]) or "")[:20000]} for r in cur.fetchall()]


def list_llm_calls(limit: int = 100) -> dict:
    cols = ("CALL_KEY, CALLED_AT, STATUS, ERROR_TYPE, MODEL_FAMILY, INPUT_TOKENS, OUTPUT_TOKENS, "
            "CACHE_READ_TOKENS, WEIGHTED_TOKENS, DURATION_MS, RESOURCE_GROUP, DEPLOYMENT_ID")
    with _connect() as cn:
        cur = cn.cursor()
        cur.execute(f'SELECT {cols} FROM "{CALLS_TABLE}" WHERE AGENT = ? ORDER BY CALLED_AT DESC LIMIT ?',
                    (AGENT_NAME, max(1, min(limit, 1000))))
        names = [c.strip().lower() for c in cols.split(",")]
        rows = [{n: _iso(v) for n, v in zip(names, r)} for r in cur.fetchall()]
        cur.execute(f'SELECT COUNT(*), SUM(INPUT_TOKENS), SUM(OUTPUT_TOKENS), SUM(WEIGHTED_TOKENS), '
                    f'SUM(CASE WHEN STATUS >= 400 THEN 1 ELSE 0 END) FROM "{CALLS_TABLE}" WHERE AGENT = ?', (AGENT_NAME,))
        n, i, o, w, bad = cur.fetchone()
    return {"rows": rows, "totals": {"calls": n or 0, "input_tokens": int(i or 0), "output_tokens": int(o or 0),
                                     "weighted_tokens": int(w or 0), "errors": int(bad or 0)}}
