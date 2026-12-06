"""Tests for parser.py: amounts, dates, table extraction, sample PDF."""

import math

import pytest

from categories import categorize
from parser import (
    detect_columns,
    extract_raw_tables,
    parse_amount,
    parse_date,
    parse_statement,
)


# --- parse_amount -----------------------------------------------------------

@pytest.mark.parametrize(
    "raw,expected",
    [
        ("1,250.00", 1250.0),
        ("(250.00)", -250.0),
        ("  2,500.50  ", 2500.5),
        ("١٢٣٤٫٥", 1234.5),  # Arabic decimal separator
        ("١٢٥٠٫٠٠", 1250.0),
        ("١٢٥٠", 1250.0),  # Arabic-Indic digits
        ("٢٥٠٫٠٠", 250.0),
        ("١٬٢٥٠٫٠٠", 1250.0),  # Arabic thousands + decimal separators
        ("", 0.0),
        (None, 0.0),
        ("abc", 0.0),
        ("-75.00", -75.0),
        ("0.00", 0.0),
    ],
)
def test_parse_amount(raw, expected):
    assert parse_amount(raw) == expected


def test_parse_amount_arabic_indic_digits():
    assert parse_amount("٥٠٠") == 500.0
    assert parse_amount("(٢٥٠٫٠٠)") == -250.0


# --- parse_date -------------------------------------------------------------

@pytest.mark.parametrize(
    "raw,expected",
    [
        ("01/11/2026", "01/11/2026"),
        ("01-11-2026", "01/11/2026"),
        ("2026-11-01", "01/11/2026"),
        ("01.11.2026", "01/11/2026"),
        ("25/12/2026", "25/12/2026"),
        ("not a date", ""),
        ("", ""),
        (None, ""),
        ("32/13/2026", ""),
    ],
)
def test_parse_date(raw, expected):
    assert parse_date(raw) == expected


# --- detect_columns ---------------------------------------------------------

def test_detect_columns_english():
    mapping = detect_columns(["Date", "Description", "Debit", "Credit", "Balance"])
    assert mapping == {"date": 0, "description": 1, "debit": 2, "credit": 3, "balance": 4}


def test_detect_columns_arabic():
    mapping = detect_columns(["التاريخ", "البيان", "مدين", "دائن", "الرصيد"])
    assert mapping == {"date": 0, "description": 1, "debit": 2, "credit": 3, "balance": 4}


def test_detect_columns_no_confident_match():
    assert detect_columns(["Foo", "Bar", "Baz"]) == {}
    # date + description but no debit/credit -> not confident
    assert detect_columns(["Date", "Description", "Balance"]) == {}


# --- sample PDF -------------------------------------------------------------

def test_sample_parses_to_expected_count(sample_pdf_bytes, expected):
    df, meta = parse_statement(sample_pdf_bytes)
    assert len(df) == expected["count"] == 25
    assert meta["transaction_count"] == 25


def test_sample_totals_match_expected(sample_pdf_bytes, expected):
    df, _ = parse_statement(sample_pdf_bytes)
    assert df["credit"].sum() == pytest.approx(expected["total_in"])
    assert df["debit"].sum() == pytest.approx(expected["total_out"])


def test_sample_opening_closing_detected(sample_pdf_bytes, expected):
    _, meta = parse_statement(sample_pdf_bytes)
    assert meta["opening_balance"] == pytest.approx(expected["opening"])
    assert meta["closing_balance"] == pytest.approx(expected["closing"])


def test_sample_comma_amounts_parsed(sample_pdf_bytes):
    df, _ = parse_statement(sample_pdf_bytes)
    carrefour = df[df["description"].str.contains("Carrefour")]
    assert len(carrefour) == 1
    assert carrefour.iloc[0]["debit"] == pytest.approx(1250.0)
    salary = df[df["description"].str.contains("Salary")]
    assert salary.iloc[0]["credit"] == pytest.approx(18500.0)


def test_sample_empty_balance_row_is_nan(sample_pdf_bytes):
    df, _ = parse_statement(sample_pdf_bytes)
    metro = df[df["description"].str.contains("Metro Market")]
    assert len(metro) == 1
    assert math.isnan(metro.iloc[0]["balance"])


def test_sample_columns_and_categories(sample_pdf_bytes):
    df, meta = parse_statement(sample_pdf_bytes)
    assert list(df.columns) == ["date", "description", "debit", "credit", "balance", "category"]
    assert meta["detected_columns"]["date"] == 0
    assert set(df["category"].unique()) <= {"راتب", "تحويل", "سحب نقدي", "رسوم", "مشتريات", "أخرى"}
    assert (df["category"] == "راتب").sum() == 1  # the salary row


def test_raw_tables_extracted(sample_pdf_bytes):
    tables = extract_raw_tables(sample_pdf_bytes)
    assert tables, "expected at least one table"
    assert any(
        any("Date" in cell for cell in row) for table in tables for row in table
    ), "expected a header row containing 'Date'"


# --- Arabic descriptions categorized ----------------------------------------

@pytest.mark.parametrize(
    "description,expected_category",
    [
        ("راتب شهر نوفمبر", "راتب"),
        ("تحويل من أحمد محمد", "تحويل"),
        ("سحب من الصراف الآلي", "سحب نقدي"),
        ("رسوم الحساب الشهري", "رسوم"),
        ("شراء من سوبر ماركت", "مشتريات"),
        ("Salary - ABC Company", "راتب"),
        ("ATM Withdrawal", "سحب نقدي"),
    ],
)
def test_arabic_descriptions_categorized(description, expected_category):
    assert categorize(description) == expected_category


# --- no-table PDF -----------------------------------------------------------

def test_no_table_pdf_returns_empty_with_warning():
    from io import BytesIO

    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate

    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4)
    doc.build([Paragraph("Just some text, no table here.", getSampleStyleSheet()["Normal"])])
    df, meta = parse_statement(buf.getvalue())
    assert df.empty
    assert meta["transaction_count"] == 0
    assert meta["parse_warnings"], "expected a warning explaining no table was found"
