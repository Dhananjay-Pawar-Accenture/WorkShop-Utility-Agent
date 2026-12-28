import argparse
import json
import os
from pathlib import Path

import anthropic

from workshop_agent.config import settings
from workshop_agent.outputs.templates import ACTION_COLUMNS, CALCULATED, KDD_COLUMNS, RISK_COLUMNS

STR = {"type": "string"}


def _list(props: dict) -> dict:
    return {
        "type": "array",
        "items": {"type": "object", "properties": props, "required": list(props)},
    }


def _strings(*names: str) -> dict:
    return {n: {"type": "array", "items": STR} for n in names}


def _summary(*lists: str) -> dict:
    return {
        "type": "object",
        "properties": {"title": STR, **_strings(*lists)},
        "required": ["title", *lists],
    }


CRITICALITY = {"type": "string", "enum": ["Critical", "High", "Medium", "Low"]}


def _fields(columns, table: str = "") -> dict:
    skip = CALCULATED.get(table, set())
    return {f: (CRITICALITY if f == "criticality" else STR) for _, f in columns if f not in skip}


_ACTIONS = _list(_fields(ACTION_COLUMNS))
_KDDS = _list(_fields(KDD_COLUMNS, "kdds"))
_RISKS = _list(_fields(RISK_COLUMNS, "risks_dependencies"))


def _tool(description: str, props: dict) -> dict:
    return {
        "name": "record_analysis",
        "description": description,
        "input_schema": {"type": "object", "properties": props, "required": list(props)},
    }


TOOLS = {
    "workshop": _tool(
        "Record the structured analysis of a SAP workshop.",
        {
            "summary": _summary("agenda", "attendees", "outcomes"),
            "meeting_date": STR,
            "kdds": _KDDS,
            "action_items": _ACTIONS,
            "risks_dependencies": _RISKS,
        },
    ),
    "meeting": _tool(
        "Record the minutes of a meeting.",
        {
            "summary": _summary("agenda", "attendees", "key_points", "decisions"),
            "action_items": _ACTIONS,
        },
    ),
}

_COMMON_RULES = """- Use ONLY what is in the provided material. Never invent people, teams, dates, or decisions.
- Never guess a name. A person is only "responsible" when the material names them for that item; otherwise
  leave the field as an empty string "". Use the person's name, never a team name, in person_responsible.
- responsible_team: the team that must complete the action item, if the material says so; otherwise "".
- due_date of an action item: only a date explicitly stated in the material; otherwise "".
- Use short sequential ids: A1.. for actions.
Call the record_analysis tool exactly once with the full result."""

SYSTEMS = {
    "workshop": (
        "You are a senior SAP solution architect analysing a workshop (transcript, recording notes "
        "and workshop material).\nRules:\n" + _COMMON_RULES + "\n"
        "- meeting_date: the calendar date on which the meeting took place, as YYYY-MM-DD, only if the "
        "material states it explicitly; otherwise \"\". Never use today's date or guess.\n"
        "- Key Design Decisions (KDD): only real decisions, ids K1... Status is Agreed, Proposed or Open. "
        "Fill the text fields from the material; use \"\" when unknown (do not write 'Not stated').\n"
        "- KDD person_responsible: only when the status is Open, the person named in the material as "
        "responsible for closing it; otherwise \"\".\n"
        "- criticality (KDDs and risks/dependencies) is exactly one of Critical, High, Medium, Low: judge "
        "it from the business/technical impact and urgency discussed. Do not calculate due dates.\n"
        "- KDD scope_item: the SAP scope item (ID and/or name) if the material mentions it; else, if the "
        "KDD title and context clearly match one of the known scope items listed in the message, use that "
        "one; else \"\". Never produce a loosely related scope item.\n"
        "- Risks & dependencies: ids D1.., type is Risk or Dependency; person_responsible is whoever the "
        "material names to manage or resolve it, else \"\".\n"
        "- Scope items may carry a status (In scope / Open / TBD / Out of scope). Never present an "
        "out-of-scope or open item as agreed; record it as Open or as a risk/dependency instead."
    ),
    "meeting": (
        "You are a professional meeting secretary writing Minutes of Meeting (MoM).\nRules:\n"
        + _COMMON_RULES + "\n"
        "- key_points: concise bullet per topic discussed. decisions: what was agreed."
    ),
}


def _scope_catalogue() -> str:
    """Known scope items (ID - name), used only as reference for KDD scope_item. Empty if unavailable."""
    try:
        from workshop_agent.navigator import get_navigator

        return "\n".join(f"{i.id} - {i.name}" for i in get_navigator().list_scope_items())
    except Exception:
        return ""


def build_user_message(transcript: str, scope_items: str = "", notes: str = "", catalogue: str = "") -> str:
    return (
        f"Scope items: {scope_items or 'None provided'}\n\n"
        + (f"Known scope items (reference for KDD scope_item only):\n{catalogue}\n\n" if catalogue else "")
        + 
        f"Workshop notes / deck text:\n{notes or 'None provided'}\n\n"
        f"TRANSCRIPT:\n{transcript}"
    )


def _analyze_with_login(transcript: str, scope_items: str, notes: str, mode: str) -> dict:
    """No API key: use the user's own Claude login (Claude Agent SDK) and ask for JSON."""
    from workshop_agent.agent import claude_login

    if not claude_login.status()["loggedIn"]:
        raise RuntimeError("Not signed in to Claude. Use 'Sign in to Claude' in the app (or set ANTHROPIC_API_KEY).")
    schema = json.dumps(TOOLS[mode]["input_schema"], indent=1)
    prompt = (
        build_user_message(transcript, scope_items, notes, _scope_catalogue() if mode == "workshop" else "")
        + "\n\nReturn ONLY one JSON object (no preamble, no code fences) that follows this JSON schema "
        "exactly, with every required key present:\n" + schema
    )
    system = SYSTEMS[mode].replace("Call the record_analysis tool exactly once with the full result.",
                                   "Reply with the full result as one JSON object.")
    return {**claude_login.ask_json(prompt, system, settings.claude_login_model), "mode": mode}


def _analyze_with_aicore(transcript: str, scope_items: str, notes: str, mode: str) -> dict:
    """SAP AI Core (Kyma deployment): same JSON-reply approach as the Claude login path."""
    from workshop_agent.agent import aicore

    schema = json.dumps(TOOLS[mode]["input_schema"], indent=1)
    prompt = (
        build_user_message(transcript, scope_items, notes, _scope_catalogue() if mode == "workshop" else "")
        + "\n\nReturn ONLY one JSON object (no preamble, no code fences) that follows this JSON schema "
        "exactly, with every required key present:\n" + schema
    )
    system = SYSTEMS[mode].replace("Call the record_analysis tool exactly once with the full result.",
                                   "Reply with the full result as one JSON object.")
    return {**aicore.ask_json(prompt, system), "mode": mode}


def analyze(transcript: str, scope_items: str = "", notes: str = "", mode: str = "workshop") -> dict:
    if mode not in TOOLS:
        raise ValueError(f"Unknown mode: {mode}")
    if os.getenv("AICORE_KEY_FILE"):
        return _analyze_with_aicore(transcript, scope_items, notes, mode)
    if not os.getenv("ANTHROPIC_API_KEY"):
        return _analyze_with_login(transcript, scope_items, notes, mode)
    client = anthropic.Anthropic()
    resp = client.messages.create(
        model=settings.claude_model,
        max_tokens=16000,
        system=SYSTEMS[mode],
        tools=[TOOLS[mode]],
        tool_choice={"type": "tool", "name": "record_analysis"},
        messages=[{"role": "user", "content": build_user_message(
            transcript, scope_items, notes, _scope_catalogue() if mode == "workshop" else "")}],
    )
    for block in resp.content:
        if block.type == "tool_use":
            return {**block.input, "mode": mode}
    raise RuntimeError("Claude did not return an analysis")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("transcript", help="path to the transcript .txt file")
    ap.add_argument("--scope", default="", help='scope items, e.g. "BD6, J45"')
    ap.add_argument("--notes", default="", help="path to a notes/deck file (optional)")
    args = ap.parse_args()

    from workshop_agent.readers.documents import read_any

    src = Path(args.transcript)
    notes = read_any(args.notes) if args.notes else ""
    result = analyze(src.read_text(encoding="utf-8"), args.scope, notes)

    settings.output_dir.mkdir(parents=True, exist_ok=True)
    out = settings.output_dir / f"{src.stem.replace('_transcript', '')}_analysis.json"
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved: {out}")
    print({k: len(v) for k, v in result.items() if isinstance(v, list)})


if __name__ == "__main__":
    main()