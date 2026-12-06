"""Generate the Kashef demo statement PDF (TEXT PDF, English only).

Design decision: real Egyptian bank statements are English text, and
reportlab's default fonts cannot render Arabic (reshaped Arabic would
break text extraction). So the PDF text is English; Arabic demo labels
live in the Streamlit UI instead. The parser/categorizer still handle
Arabic descriptions (covered by unit tests).

Run:  python3 generate_sample.py
Writes: sample_data/sample-statement.pdf  (next to this file)
"""

from __future__ import annotations

import os

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

HERE = os.path.dirname(os.path.abspath(__file__))
OUTPUT_PATH = os.path.join(HERE, "sample-statement.pdf")

OPENING_BALANCE = 12400.00

# (date, description, debit, credit) — balances are computed in code.
# Edge cases: row 20 has an EMPTY balance cell; several amounts > 999
# use comma formatting (e.g. "1,250.00").
TRANSACTIONS = [
    ("01/11/2026", "Salary - ABC Company Payroll", 0.0, 18500.00),
    ("02/11/2026", "Transfer from Ahmed Mohamed", 0.0, 2000.00),
    ("03/11/2026", "ATM Withdrawal - Cairo Branch", 2000.00, 0.0),
    ("04/11/2026", "Carrefour Supermarket POS", 1250.00, 0.0),
    ("05/11/2026", "Pharmacy Purchase - El Ezaby", 450.00, 0.0),
    ("06/11/2026", "Transfer to Sara Ali", 3000.00, 0.0),
    ("07/11/2026", "Fuel - TotalEnergies Station", 600.00, 0.0),
    ("08/11/2026", "Online Purchase - Amazon", 899.00, 0.0),
    ("09/11/2026", "ATM Withdrawal - Nasr City", 1500.00, 0.0),
    ("10/11/2026", "Bank Fees - Monthly Account Charges", 75.00, 0.0),
    ("11/11/2026", "Transfer from Omar Hassan", 0.0, 1200.00),
    ("12/11/2026", "Supermarket - Hyper One", 980.00, 0.0),
    ("13/11/2026", "Transfer to Mohamed Faisal", 500.00, 0.0),
    ("14/11/2026", "ATM Withdrawal - Giza", 2500.00, 0.0),
    ("15/11/2026", "Online Purchase - Jumia", 1120.00, 0.0),
    ("16/11/2026", "Pharmacy - Seif Pharmacy", 320.00, 0.0),
    ("17/11/2026", "Fuel - Shell Station", 450.00, 0.0),
    ("18/11/2026", "Transfer from Khaled Ibrahim", 0.0, 750.00),
    ("19/11/2026", "Bank Fees - SMS Service", 25.00, 0.0),
    ("20/11/2026", "Supermarket - Metro Market", 1650.00, 0.0),  # empty balance cell
    ("21/11/2026", "Transfer to Rent - Landlord", 4000.00, 0.0),
    ("22/11/2026", "ATM Withdrawal - Maadi", 1000.00, 0.0),
    ("23/11/2026", "Online Purchase - Noon", 640.00, 0.0),
    ("24/11/2026", "Fuel - Mobil Station", 380.00, 0.0),
    ("25/11/2026", "Transfer from Freelance Client", 0.0, 3500.00),
]

EMPTY_BALANCE_ROW_INDEX = 19  # 0-based index into TRANSACTIONS (row 20)


def _fmt(amount: float) -> str:
    """Format with commas + 2 decimals; empty string for zero."""
    if amount == 0.0:
        return ""
    return f"{amount:,.2f}"


def compute_expected() -> dict:
    total_in = sum(c for _, _, _, c in TRANSACTIONS)
    total_out = sum(d for _, _, d, _ in TRANSACTIONS)
    closing = OPENING_BALANCE + total_in - total_out
    return {
        "count": len(TRANSACTIONS),
        "total_in": round(total_in, 2),
        "total_out": round(total_out, 2),
        "opening": OPENING_BALANCE,
        "closing": round(closing, 2),
    }


EXPECTED = compute_expected()


def build_pdf(output_path: str = OUTPUT_PATH) -> dict:
    expected = compute_expected()
    # Sanity: running balances must reconcile with the closing balance.
    running = OPENING_BALANCE
    for _, _, debit, credit in TRANSACTIONS:
        running = running + credit - debit
    assert abs(running - expected["closing"]) < 0.01, "balances do not reconcile"

    styles = getSampleStyleSheet()
    story = [
        Paragraph("Delta Commercial Bank", styles["Title"]),
        Paragraph("DEMO — FICTIONAL SAMPLE STATEMENT — Not real data", styles["Normal"]),
        Spacer(1, 12),
        Paragraph("Account Holder: Mohamed Faisal (Demo)", styles["Normal"]),
        Paragraph("Demo Account — 1234 5678", styles["Normal"]),
        Paragraph("Period: 01/11/2026 - 30/11/2026", styles["Normal"]),
        Paragraph(f"Opening Balance: {_fmt(OPENING_BALANCE)}", styles["Normal"]),
        Paragraph(f"Closing Balance: {_fmt(expected['closing'])}", styles["Normal"]),
        Spacer(1, 12),
    ]

    header = ["Date", "Description", "Debit", "Credit", "Balance"]
    rows = [header]
    running = OPENING_BALANCE
    for i, (date, description, debit, credit) in enumerate(TRANSACTIONS):
        running = running + credit - debit
        balance_cell = "" if i == EMPTY_BALANCE_ROW_INDEX else _fmt(running)
        rows.append([date, description, _fmt(debit), _fmt(credit), balance_cell])

    table = Table(rows, colWidths=[70, 230, 70, 70, 80], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f3864")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f2f2f2")]),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    story.append(table)

    doc = SimpleDocTemplate(output_path, pagesize=A4)
    doc.build(story)
    return expected


def main() -> None:
    expected = build_pdf()
    print(f"Wrote {OUTPUT_PATH}")
    print(f"EXPECTED: {expected}")


if __name__ == "__main__":
    main()
