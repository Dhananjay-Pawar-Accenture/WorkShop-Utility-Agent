import os
import re
from pathlib import Path

from workshop_agent.config import PROJECT_ROOT
from workshop_agent.navigator.base import ProcessNavigatorClient, ScopeItem
from workshop_agent.navigator.live import LiveNavigator
from workshop_agent.navigator.offline import OfflineNavigator

__all__ = ["get_navigator", "parse_scope_ids", "scope_context", "ScopeItem"]


def get_navigator() -> ProcessNavigatorClient:
    url = os.getenv("NAVIGATOR_URL")
    if url:
        return LiveNavigator(url, os.getenv("NAVIGATOR_TOKEN", ""))
    project = PROJECT_ROOT / "data" / "scope" / "ookla_otc_scope_items.xlsx"
    sample = PROJECT_ROOT / "data" / "samples" / "process_navigator_export.xlsx"
    return OfflineNavigator(Path(os.getenv("NAVIGATOR_EXPORT", project if project.exists() else sample)))


def parse_scope_ids(text: str) -> list[str]:
    """'BD6, j45; 1EM bd6' -> ['BD6', 'J45', '1EM'] (upper-cased, de-duplicated)."""
    seen: list[str] = []
    for token in re.split(r"[,;\s]+", text or ""):
        token = token.strip().upper()
        if token and token not in seen:
            seen.append(token)
    return seen


def scope_context(ids: list[str], nav: ProcessNavigatorClient) -> str:
    """Text describing the confirmed scope, for Claude's prompt."""
    lines = []
    for sid in ids:
        item = nav.get_scope_item(sid)
        if item is None:
            lines.append(f"- {sid}: NOT FOUND in Process Navigator")
            continue
        l3 = "; ".join(f"{s.id} {s.name}" for s in item.l3_processes) or "none"
        l4 = "; ".join(f"{s.id} {s.name}" for s in item.l4_processes) or "none"
        head = f"- {item.id}: {item.name} ({item.area})" + (f" [{item.status}]" if item.status else "")
        extra = f"\n    Note: {item.note}" if item.note else ""
        lines.append(f"{head}\n    L3: {l3}\n    L4: {l4}{extra}")
    return "\n".join(lines)