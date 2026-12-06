"""Bank statement PDF parser for Kashef (كاشف).

Fully offline: pdfplumber for text/table extraction, pandas for the
resulting transaction table. Handles English + Arabic headers and
descriptions, comma-formatted amounts, parenthesised negatives and
Arabic-Indic digits.
"""

from __future__ import annotations

import io
import re
from datetime import datetime

import pandas as pd
import pdfplumber

from categories import categorize

# ---------------------------------------------------------------------------
# Amounts and dates
# ---------------------------------------------------------------------------

_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
_ARABIC_SEPARATORS = str.maketrans({"٫": ".", "٬": ","})

_DATE_FORMATS = ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d.%m.%Y")


def parse_amount(text) -> float:
    """Parse a money string to float.

    Handles "1,250.00", "(250.00)" -> -250.0, Arabic-Indic digits,
    surrounding spaces. Empty / None / unparseable -> 0.0.
    """
    if text is None:
        return 0.0
    s = str(text).strip()
    if not s:
        return 0.0
    s = s.translate(_ARABIC_DIGITS).translate(_ARABIC_SEPARATORS)
    negative = False
    if s.startswith("(") and s.endswith(")"):
        negative = True
        s = s[1:-1].strip()
    # Trailing minus, e.g. "250.00-"
    if s.endswith("-"):
        negative = True
        s = s[:-1].strip()
    s = s.replace(",", "").replace(" ", "").replace("\u00a0", "")
    if s.startswith("-"):
        negative = True
        s = s[1:]
    try:
        value = float(s)
    except ValueError:
        return 0.0
    return -value if negative else value


def parse_date(text) -> str:
    """Normalize DD/MM/YYYY, DD-MM-YYYY, YYYY-MM-DD, DD.MM.YYYY -> "DD/MM/YYYY".

    Returns "" when the text is not a parseable date.
    """
    if text is None:
        return ""
    s = str(text).strip()
    if not s:
        return ""
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).strftime("%d/%m/%Y")
        except ValueError:
            continue
    return ""


# ---------------------------------------------------------------------------
# Raw table extraction
# ---------------------------------------------------------------------------

def _clean_cell(cell) -> str:
    if cell is None:
        return ""
    return str(cell).strip()


def extract_raw_tables(pdf_bytes: bytes) -> list[list[list[str]]]:
    """Extract all tables from a PDF (bytes) with pdfplumber.

    Tries both lattice (lines) and text strategies per page. The lattice
    strategy is preferred whenever it yields a real table (>= 2 rows):
    it keeps long descriptions in one cell, while the text strategy
    fragments them. Falls back to the text strategy for borderless
    tables. Returns raw rows of strings (empty string for empty cells).
    """
    tables: list[list[list[str]]] = []
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for page in pdf.pages:
            lattice: list[list[list[str]]] = []
            text: list[list[list[str]]] = []
            for settings, bucket in (
                ({"vertical_strategy": "lines", "horizontal_strategy": "lines"}, lattice),
                ({"vertical_strategy": "text", "horizontal_strategy": "text"}, text),
            ):
                try:
                    found = page.extract_tables(table_settings=settings) or []
                except Exception:
                    found = []
                bucket.extend(
                    [[_clean_cell(c) for c in row] for row in table]
                    for table in found
                    if table
                )
            use_lattice = any(len(t) >= 2 for t in lattice)
            tables.extend(lattice if use_lattice else text)
    return tables


# ---------------------------------------------------------------------------
# Column detection
# ---------------------------------------------------------------------------

_HEADER_KEYWORDS: dict[str, list[str]] = {
    "date": ["التاريخ", "date"],
    "description": ["البيان", "description", "particulars", "narration", "details"],
    "debit": ["مدين", "debit", "withdrawal"],
    "credit": ["دائن", "credit", "deposit"],
    "balance": ["الرصيد", "balance"],
}


def detect_columns(header_row: list[str]) -> dict:
    """Map header cells to canonical column names.

    Returns {} unless date + description + at least one of debit/credit
    are confidently matched.
    """
    mapping: dict[str, int] = {}
    for idx, cell in enumerate(header_row):
        cell_norm = str(cell).strip().lower()
        if not cell_norm:
            continue
        for canonical, keywords in _HEADER_KEYWORDS.items():
            if canonical in mapping:
                continue
            if any(kw in cell_norm for kw in keywords):
                mapping[canonical] = idx
                break
    if "date" not in mapping or "description" not in mapping:
        return {}
    if "debit" not in mapping and "credit" not in mapping:
        return {}
    return mapping


# ---------------------------------------------------------------------------
# Meta extraction from full text
# ---------------------------------------------------------------------------

_AMOUNT_RE = r"\(?[\d\u0660-\u0669][\d\u0660-\u0669,.\s]*\)?"

_OPENING_PATTERNS = [
    r"Opening Balance\s*:?\s*(" + _AMOUNT_RE + r")",
    r"الرصيد الافتتاحي\s*:?\s*(" + _AMOUNT_RE + r")",
    r"Opening Bal\.?\s*:?\s*(" + _AMOUNT_RE + r")",
]
_CLOSING_PATTERNS = [
    r"Closing Balance\s*:?\s*(" + _AMOUNT_RE + r")",
    r"الرصيد الختامي\s*:?\s*(" + _AMOUNT_RE + r")",
    r"Closing Bal\.?\s*:?\s*(" + _AMOUNT_RE + r")",
]


def _search_amount(patterns: list[str], text: str):
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            value = parse_amount(match.group(1))
            # parse_amount returns 0.0 for garbage; only accept real amounts
            if value != 0.0 or "0" in match.group(1):
                return value
    return None


def _extract_meta_text(pdf_bytes: bytes) -> tuple[str, str, str, str, object, object]:
    """Return (full_text, bank_name, account_holder, statement_period,
    opening_balance, closing_balance) from the PDF text."""
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        pages_text = [(page.extract_text() or "") for page in pdf.pages]
    full_text = "\n".join(pages_text)

    bank_name = ""
    account_holder = ""
    statement_period = ""
    for line in full_text.splitlines():
        line = line.strip()
        if not line:
            continue
        if not bank_name and "bank" in line.lower():
            bank_name = line
        m = re.search(r"Account Holder\s*:?\s*(.+)", line, flags=re.IGNORECASE)
        if m and not account_holder:
            account_holder = m.group(1).strip()
        m = re.search(r"Period\s*:?\s*(.+)", line, flags=re.IGNORECASE)
        if m and not statement_period:
            statement_period = m.group(1).strip()
        if bank_name and account_holder and statement_period:
            break

    opening = _search_amount(_OPENING_PATTERNS, full_text)
    closing = _search_amount(_CLOSING_PATTERNS, full_text)
    return full_text, bank_name, account_holder, statement_period, opening, closing


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

_COLUMNS = ["date", "description", "debit", "credit", "balance", "category"]


def parse_statement(pdf_bytes: bytes) -> tuple[pd.DataFrame, dict]:
    """Parse a bank statement PDF into a transactions DataFrame + meta dict."""
    warnings: list[str] = []
    _, bank_name, account_holder, statement_period, opening, closing = (
        _extract_meta_text(pdf_bytes)
    )

    tables = extract_raw_tables(pdf_bytes)
    df = pd.DataFrame(columns=_COLUMNS)
    detected: dict = {}
    all_records: list[dict] = []

    for table in tables:
        header_idx = None
        table_detected: dict = {}
        for i, row in enumerate(table):
            table_detected = detect_columns(row)
            if table_detected:
                header_idx = i
                break
        if header_idx is None:
            continue
        detected = table_detected

        for row in table[header_idx + 1:]:
            def cell(name: str) -> str:
                idx = table_detected.get(name)
                if idx is None or idx >= len(row):
                    return ""
                return row[idx]

            date = parse_date(cell("date"))
            description = cell("description")
            debit = parse_amount(cell("debit"))
            credit = parse_amount(cell("credit"))
            balance_raw = cell("balance")
            balance = parse_amount(balance_raw) if balance_raw else float("nan")

            # Skip empty rows and rows with no date and no amounts.
            if not date and debit == 0.0 and credit == 0.0:
                continue
            all_records.append(
                {
                    "date": date,
                    "description": description,
                    "debit": debit,
                    "credit": credit,
                    "balance": balance,
                    "category": categorize(description),
                }
            )

    if all_records:
        df = pd.DataFrame(all_records, columns=_COLUMNS)

    if df.empty:
        warnings.append(
            "No transaction table detected in this PDF. "
            "Use the manual mapping view (raw tables) to map the columns yourself."
        )
        detected = {}

    if closing is None and not df.empty:
        balances = df["balance"].dropna()
        closing = float(balances.iloc[-1]) if not balances.empty else None

    meta = {
        "bank_name": bank_name,
        "account_holder": account_holder,
        "statement_period": statement_period,
        "currency": "ج.م",
        "opening_balance": opening,
        "closing_balance": closing,
        "parse_warnings": warnings,
        "detected_columns": detected,
        "transaction_count": int(len(df)),
    }
    return df, meta


# ---------------------------------------------------------------------------
# Totals validation
# ---------------------------------------------------------------------------

def validate_totals(df: pd.DataFrame, opening, closing) -> dict:
    """Reconcile opening + in - out against the closing balance."""
    total_in = float(df["credit"].sum()) if not df.empty else 0.0
    total_out = float(df["debit"].sum()) if not df.empty else 0.0

    if opening is None or closing is None:
        return {
            "opening": opening,
            "closing": closing,
            "total_in": total_in,
            "total_out": total_out,
            "expected_closing": None,
            "difference": None,
            "matches": None,
        }

    expected_closing = float(opening) + total_in - total_out
    difference = expected_closing - float(closing)
    return {
        "opening": float(opening),
        "closing": float(closing),
        "total_in": total_in,
        "total_out": total_out,
        "expected_closing": expected_closing,
        "difference": difference,
        "matches": abs(difference) <= 0.01,
    }
