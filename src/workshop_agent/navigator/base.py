from dataclasses import dataclass, field
from typing import Protocol


@dataclass
class ProcessStep:
    id: str
    name: str


@dataclass
class ScopeItem:
    id: str
    name: str
    area: str = ""
    status: str = ""  # e.g. In scope / Open / Out of scope (project scope lists only)
    note: str = ""
    l3_processes: list[ProcessStep] = field(default_factory=list)
    l4_processes: list[ProcessStep] = field(default_factory=list)


class ProcessNavigatorClient(Protocol):
    """What the agent needs from Process Navigator, whether offline or live."""

    def get_scope_item(self, item_id: str) -> ScopeItem | None: ...

    def list_scope_items(self) -> list[ScopeItem]: ...