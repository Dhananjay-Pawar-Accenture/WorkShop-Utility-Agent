"""Claude access through the user's own Claude login (no API key).

Uses the Claude Agent SDK, which drives the Claude Code CLI bundled with it. The user signs in once
(`claude auth login`, also available as a button in the app) and calls then run under that login.
Tools are disabled: Claude is only used as a text/JSON generator.

The login belongs to the OS user running the server, so this is meant for each person running the
app on their own machine.
"""
import asyncio
import json
import re
import subprocess
from pathlib import Path

NOFLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _cli() -> Path | None:
    try:
        import claude_agent_sdk as sdk
    except ImportError:
        return None
    bundled = Path(sdk.__file__).parent / "_bundled"
    return next((p for p in (bundled / "claude.exe", bundled / "claude") if p.exists()), None)


def status() -> dict:
    """{'loggedIn': bool, 'detail': str}"""
    cli = _cli()
    if cli is None:
        return {"loggedIn": False, "detail": "Bundled Claude Code CLI not found - reinstall claude-agent-sdk."}
    try:
        r = subprocess.run([str(cli), "auth", "status"], capture_output=True, text=True,
                           timeout=30, creationflags=NOFLAGS)
        d = json.loads(r.stdout)
        who = d.get("email") or d.get("account") or d.get("authMethod")
        if d.get("loggedIn"):
            return {"loggedIn": True, "detail": f"Signed in ({who})"}
        return {"loggedIn": False, "detail": "Not signed in to Claude."}
    except Exception as e:
        return {"loggedIn": False, "detail": f"Could not check Claude login: {e}"}


def login() -> None:
    """Start the browser sign-in flow (returns immediately; the user finishes it in the browser)."""
    cli = _cli()
    if cli is None:
        raise RuntimeError("Bundled Claude Code CLI not found.")
    subprocess.Popen([str(cli), "auth", "login"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, creationflags=NOFLAGS)


async def _ask(prompt: str, system: str, model: str | None) -> str:
    from claude_agent_sdk import AssistantMessage, ClaudeAgentOptions, ResultMessage, TextBlock, query

    opts = ClaudeAgentOptions(max_turns=1, tools=[], allowed_tools=[], setting_sources=[],
                              model=model, system_prompt=system)
    text, err = [], None
    async for m in query(prompt=prompt, options=opts):
        if isinstance(m, AssistantMessage):
            text += [b.text for b in m.content if isinstance(b, TextBlock)]
        elif isinstance(m, ResultMessage) and m.is_error:
            err = getattr(m, "result", None) or "Claude returned an error"
    if err and not text:
        raise RuntimeError(err)
    return "".join(text)


def ask(prompt: str, system: str, model: str | None = None, timeout: int = 600) -> str:
    return asyncio.run(asyncio.wait_for(_ask(prompt, system, model), timeout))


def parse_json(t: str) -> dict:
    """First JSON object in the text; tolerates preamble, code fences, // comments and trailing commas."""
    t = t.replace("```json", "").replace("```", "")
    start = t.index("{")
    try:
        return json.JSONDecoder().raw_decode(t[start:])[0]
    except json.JSONDecodeError:
        cleaned = re.sub(r"(?m)^\s*//.*$", "", t[start:])
        cleaned = re.sub(r",\s*([}\]])", r"\1", cleaned)
        return json.JSONDecoder().raw_decode(cleaned)[0]


def ask_json(prompt: str, system: str, model: str | None = None) -> dict:
    t = ask(prompt, system, model)
    try:
        return parse_json(t)
    except Exception as e:
        retry = (prompt + f"\n\nYour previous reply was not valid JSON ({e}). Reply again with ONLY one "
                 "valid JSON object: no comments, no trailing commas, no text outside the braces.")
        return parse_json(ask(retry, system, model))
