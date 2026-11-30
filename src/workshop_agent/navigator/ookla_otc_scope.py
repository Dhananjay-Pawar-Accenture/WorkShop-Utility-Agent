"""Project scope list built from the Ookla OTC Business Process Design (OTC_BPD.docx v0.1).

Source: BPD table "Phase 1 scope (DDA scope items)" plus the paragraphs listing items that are
out of scope for Phase 1 and items still open in fit-to-standard.

Names are the BPD's own wording, not official SAP Process Navigator names. Where the BPD names several
IDs together, they share one name (see `note`). Rows marked "L3 area inferred" were placed under a
process area by judgement because the BPD only lists them in the open-items paragraph.

Rebuild the Excel file with:  python -m workshop_agent.navigator.ookla_otc_scope
"""
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from workshop_agent.config import PROJECT_ROOT

IN, OPEN, TBD, OUT = "In scope (Phase 1)", "Open (fit-to-standard)", "TBD", "Out of scope (Phase 1)"
GROUPED = "Named together with its sibling IDs in the BPD; individual scope item name not given"

# id -> (name, status, note)
ITEMS: dict[str, tuple[str, str, str]] = {
    "7MI": ("Customer master data", IN, "Salesforce is the master for customers"),
    "1RM": ("Product master data", IN, ""),
    "2EQ": ("Sale of services / billing schedule to ERP", IN, ""),
    "I9I": ("Sales contract reference", IN, ""),
    "BD9": ("Sell from stock", IN, ""),
    "BKJ": ("Down payment", IN, ""),
    "7Z1": ("Milestone billing", OPEN, ""),
    "BLL": ("Serial numbers / warranty check", IN, ""),
    "1ZQ": ("Third-party warehouse", IN, ""),
    "3G8": ("Dangerous goods", TBD, GROUPED),
    "3FC": ("Dangerous goods", TBD, GROUPED),
    "1EZ": ("Credit / debit memos", IN, GROUPED),
    "1F1": ("Credit / debit memos", IN, GROUPED),
    "BKL": ("Credit / debit memos", IN, GROUPED),
    "BDQ": ("Credit / debit memos", IN, GROUPED),
    "1LQ": ("Billing output", IN, ""),
    "4Q2": ("US sales tax via Vertex", IN, ""),
    "78L": ("E-invoicing", IN, ""),
    "1K2": ("Revenue recognition at goods issue", IN, ""),
    "33J": ("Ledgers", TBD, GROUPED),
    "33M": ("Ledgers", TBD, GROUPED),
    "J59": ("Open items / dunning", IN, ""),
    "J58": ("Intercompany reconciliation", IN, GROUPED),
    "40Y": ("Intercompany reconciliation", IN, GROUPED),
    "1EG": ("Bank statement import", IN, "Bank of America only"),
    "1MV": ("Matching / cash application ML", OPEN, "Listed in the Phase 1 scope table; cash application ML is open"),
    "BFC": ("Collections and dispute management", OUT, ""),
    "BKP": ("Return order, receipt, inspection, credit", IN, GROUPED),
    "BDD": ("Return order, receipt, inspection, credit", IN, GROUPED),
    "BDA": ("Free-of-charge replacement", OPEN, ""),
    "BD6": ("Credit management", OUT, "Credit is decided in Salesforce"),
    "1S2": ("Card payment integration", OUT, GROUPED),
    "2LZ": ("Card payment integration", OUT, GROUPED),
    "1B6": ("Rebates", OUT, "Scope item stays available for later activation"),
    "5SW": ("Subscription billing", OUT, GROUPED),
    "57Z": ("Subscription billing", OUT, GROUPED),
    "BKA": ("Free goods", OPEN, ""),
    "2ET": ("Non-stock material", OPEN, ""),
    "7UA": ("Invoice before goods issue", OPEN, ""),
    "BDH": ("One-time customer", OPEN, ""),
    "BKK": ("Fulfilment monitoring", OPEN, ""),
    "BKX": ("SEPA direct debit", OPEN, GROUPED),
    "19M": ("SEPA direct debit", OPEN, GROUPED),
    "7WP": ("Withholding tax", OPEN, ""),
    "1WO": ("Extended intercompany", OPEN, ""),
}

INFERRED = " | L3 area inferred (BPD lists it only in the open-items paragraph)"

# (id, area, L3 process, extra note)
PLACEMENTS: list[tuple[str, str, str, str]] = [
    ("7MI", "Master Data", "Master data", ""), ("1RM", "Master Data", "Master data", ""),
    ("2EQ", "Sales", "Contract & subscription management", ""), ("I9I", "Sales", "Contract & subscription management", ""),
    ("BD9", "Sales", "Sales order management", ""), ("2EQ", "Sales", "Sales order management", ""),
    ("BKJ", "Sales", "Sales order management", ""), ("7Z1", "Sales", "Sales order management", ""),
    ("BLL", "Logistics", "Order fulfilment", ""), ("1ZQ", "Logistics", "Order fulfilment", ""),
    ("3G8", "Logistics", "Order fulfilment", ""), ("3FC", "Logistics", "Order fulfilment", ""),
    ("1EZ", "Finance", "Billing & invoicing", ""), ("1F1", "Finance", "Billing & invoicing", ""),
    ("BKL", "Finance", "Billing & invoicing", ""), ("BDQ", "Finance", "Billing & invoicing", ""),
    ("1LQ", "Finance", "Billing & invoicing", ""),
    ("4Q2", "Finance", "Tax & e-invoicing", ""), ("78L", "Finance", "Tax & e-invoicing", ""),
    ("1K2", "Finance", "Revenue recognition", ""), ("33J", "Finance", "Revenue recognition", ""),
    ("33M", "Finance", "Revenue recognition", ""),
    ("J59", "Finance", "Accounts receivable", ""), ("BKJ", "Finance", "Accounts receivable", ""),
    ("J58", "Finance", "Accounts receivable", ""), ("40Y", "Finance", "Accounts receivable", ""),
    ("1EG", "Finance", "Payments & cash application", ""), ("1MV", "Finance", "Payments & cash application", ""),
    ("J59", "Finance", "Collections & disputes", ""), ("BFC", "Finance", "Collections & disputes", ""),
    ("BKP", "Logistics", "Returns (RMA)", ""), ("BDD", "Logistics", "Returns (RMA)", ""),
    ("BLL", "Logistics", "Warranty claims", ""), ("BDA", "Logistics", "Warranty claims", ""),
    ("BD6", "Finance", "Credit management", ""),
    ("1S2", "Finance", "Payments & cash application", ""), ("2LZ", "Finance", "Payments & cash application", ""),
    ("1B6", "Sales", "Sales order management", INFERRED), ("5SW", "Finance", "Billing & invoicing", INFERRED),
    ("57Z", "Finance", "Billing & invoicing", INFERRED),
    ("BKA", "Sales", "Sales order management", INFERRED), ("2ET", "Sales", "Sales order management", INFERRED),
    ("7UA", "Finance", "Billing & invoicing", INFERRED), ("BDH", "Master Data", "Master data", INFERRED),
    ("BKK", "Logistics", "Order fulfilment", INFERRED), ("BKX", "Finance", "Payments & cash application", INFERRED),
    ("19M", "Finance", "Payments & cash application", INFERRED), ("7WP", "Finance", "Tax & e-invoicing", INFERRED),
    ("1WO", "Finance", "Accounts receivable", INFERRED),
]

HEADER = ["Scope Item ID", "Scope Item Name", "Area", "L3 ID", "L3 Name", "L4 ID", "L4 Name", "Status", "Note"]
DEFAULT_PATH = PROJECT_ROOT / "data" / "scope" / "ookla_otc_scope_items.xlsx"


def rows() -> list[list[str]]:
    out = []
    for sid, area, l3, extra in PLACEMENTS:
        name, status, note = ITEMS[sid]
        out.append([sid, name, area, "", l3, "", "", status, (note + extra).strip(" |")])
    return out


def write(path=DEFAULT_PATH) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "Scope items"
    ws.append(HEADER)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="7500C0")
    for r in rows():
        ws.append(r)
    for i, w in enumerate([14, 44, 12, 8, 36, 8, 8, 24, 70], 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    wb.save(path)
    return path


if __name__ == "__main__":
    print("Created:", write(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_PATH))
