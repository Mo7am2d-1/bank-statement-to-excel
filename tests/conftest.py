"""Shared fixtures for Kashef tests."""

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sample_data.generate_sample import EXPECTED  # noqa: E402


@pytest.fixture(scope="session")
def sample_pdf_bytes() -> bytes:
    path = ROOT / "sample_data" / "sample-statement.pdf"
    if not path.exists():
        from sample_data.generate_sample import build_pdf

        build_pdf(str(path))
    return path.read_bytes()


@pytest.fixture(scope="session")
def expected() -> dict:
    return EXPECTED
