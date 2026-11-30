import sys
from pathlib import Path

from openpyxl import Workbook, load_workbook

from workshop_agent.navigator.base import ProcessStep, ScopeItem

HEADER = ["Scope Item ID", "Scope Item Name", "Area", "L3 ID", "L3 Name", "L4 ID", "L4 Name"]

SAMPLE_ROWS = [
    ["BD6", "Sample scope item A (dummy)", "Sales", "L3-100", "Order Management", "L4-101", "Create Sales Order"],
    ["BD6", "Sample scope item A (dummy)", "Sales", "L3-100", "Order Management", "L4-102", "Check Credit"],
    ["J45", "Sample scope item B (dummy)", "Sales", "L3-200", "Pricing", "L4-201", "Maintain Price Conditions"],
    ["1EM", "Sample scope item C (dummy)", "Finance", "L3-300", "Billing", "L4-301", "Create Billing Document"],
]


def _cell(row, idx: dict, col: str) -> str:
    i = idx.get(col)
    if i is None or i >= len(row) or row[i] is None:
        return ""
    return str(row[i]).strip()


def _add_unique(steps: list[ProcessStep], sid: str, name: str) -> None:
    if (sid or name) and not any(s.id == sid and s.name == name for s in steps):
        steps.append(ProcessStep(sid, name))


class OfflineNavigator:
    """Process Navigator data from an Excel export (one row per L4 step)."""

    def __init__(self, export_path):
        self._items = self._load(Path(export_path))

    @staticmethod
    def _load(path: Path) -> dict[str, ScopeItem]:
        wb = load_workbook(path, read_only=True, data_only=True)
        rows = wb.active.iter_rows(values_only=True)
        header = [str(h).strip() if h else "" for h in next(rows)]
        idx = {h: i for i, h in enumerate(header)}
        items: dict[str, ScopeItem] = {}
        for r in rows:
            sid = _cell(r, idx, "Scope Item ID").upper()
            if not sid:
                continue
            item = items.setdefault(
                sid,
                ScopeItem(sid, _cell(r, idx, "Scope Item Name"), _cell(r, idx, "Area"),
                          status=_cell(r, idx, "Status"), note=_cell(r, idx, "Note")),
            )
            _add_unique(item.l3_processes, _cell(r, idx, "L3 ID"), _cell(r, idx, "L3 Name"))
            _add_unique(item.l4_processes, _cell(r, idx, "L4 ID"), _cell(r, idx, "L4 Name"))
        wb.close()
        return items

    def get_scope_item(self, item_id: str) -> ScopeItem | None:
        return self._items.get(item_id.strip().upper())

    def list_scope_items(self) -> list[ScopeItem]:
        return list(self._items.values())


def write_sample_export(path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.append(HEADER)
    for row in SAMPLE_ROWS:
        ws.append(row)
    wb.save(path)
    return path


if __name__ == "__main__":
    from workshop_agent.config import PROJECT_ROOT

    target = Path(sys.argv[1]) if len(sys.argv) > 1 else PROJECT_ROOT / "data" / "samples" / "process_navigator_export.xlsx"
    print("Created:", write_sample_export(target))