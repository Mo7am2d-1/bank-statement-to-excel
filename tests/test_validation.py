"""Tests for validate_totals in parser.py."""

import pytest

from parser import parse_statement, validate_totals


def test_validate_totals_matches_on_sample(sample_pdf_bytes, expected):
    df, meta = parse_statement(sample_pdf_bytes)
    result = validate_totals(df, meta["opening_balance"], meta["closing_balance"])
    assert result["matches"] is True
    assert result["total_in"] == pytest.approx(expected["total_in"])
    assert result["total_out"] == pytest.approx(expected["total_out"])
    assert result["expected_closing"] == pytest.approx(expected["closing"])
    assert result["difference"] == pytest.approx(0.0)


def test_validate_totals_tampered_closing(sample_pdf_bytes):
    df, meta = parse_statement(sample_pdf_bytes)
    tampered_closing = meta["closing_balance"] + 100.0
    result = validate_totals(df, meta["opening_balance"], tampered_closing)
    assert result["matches"] is False
    # expected_closing (15,011) - tampered closing (15,111) = -100
    assert result["difference"] == pytest.approx(-100.0)
    assert result["expected_closing"] == pytest.approx(meta["closing_balance"])


def test_validate_totals_opening_none(sample_pdf_bytes):
    df, meta = parse_statement(sample_pdf_bytes)
    result = validate_totals(df, None, meta["closing_balance"])
    assert result["matches"] is None
    assert result["expected_closing"] is None
    assert result["difference"] is None
    assert result["total_in"] == pytest.approx(25950.0)
    assert result["total_out"] == pytest.approx(23339.0)


def test_validate_totals_closing_none(sample_pdf_bytes):
    df, meta = parse_statement(sample_pdf_bytes)
    result = validate_totals(df, meta["opening_balance"], None)
    assert result["matches"] is None
    assert result["expected_closing"] is None


def test_validate_totals_tolerance():
    import pandas as pd

    df = pd.DataFrame({"debit": [100.0], "credit": [50.0]})
    # 0.005 difference is within the 0.01 tolerance
    assert validate_totals(df, 1000.0, 950.005)["matches"] is True
    # 0.05 difference is outside tolerance
    assert validate_totals(df, 1000.0, 950.05)["matches"] is False
