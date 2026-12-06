"""Tests for categories.py."""

import pytest

from categories import CATEGORIES, CATEGORY_KEYWORDS, categorize


def test_categories_list():
    assert CATEGORIES == ["راتب", "تحويل", "سحب نقدي", "رسوم", "مشتريات", "أخرى"]


@pytest.mark.parametrize(
    "description,expected",
    [
        # راتب — Arabic + English
        ("راتب شهر نوفمبر", "راتب"),
        ("مرتب الموظف", "راتب"),
        ("Salary payment", "راتب"),
        ("Monthly payroll deposit", "راتب"),
        # تحويل
        ("تحويل من أحمد", "تحويل"),
        ("حوالة واردة", "تحويل"),
        ("Bank transfer received", "تحويل"),
        # سحب نقدي
        ("سحب من الصراف", "سحب نقدي"),
        ("ATM Withdrawal - Cairo", "سحب نقدي"),
        ("Cash withdrawal", "سحب نقدي"),
        ("صراف آلي", "سحب نقدي"),
        # رسوم
        ("رسوم الحساب", "رسوم"),
        ("عمولة بنكية", "رسوم"),
        ("Monthly fees", "رسوم"),
        ("Bank charges", "رسوم"),
        ("مصاريف إدارية", "رسوم"),
        # مشتريات
        ("شراء من المتجر", "مشتريات"),
        ("مشتريات سوبر ماركت", "مشتريات"),
        ("POS purchase - Carrefour", "مشتريات"),
        ("Online purchase", "مشتريات"),
        ("سوبر ماركت", "مشتريات"),
    ],
)
def test_each_keyword_maps_to_right_category(description, expected):
    assert categorize(description) == expected


@pytest.mark.parametrize(
    "description",
    [
        "Pharmacy - El Ezaby",  # no pharmacy keyword (by design)
        "Fuel - Shell Station",
        "Something totally random",
        "",
        "12345",
    ],
)
def test_unknown_description_is_other(description):
    assert categorize(description) == "أخرى"


def test_case_insensitive():
    assert categorize("SALARY PAYMENT") == "راتب"
    assert categorize("atm withdrawal") == "سحب نقدي"


def test_first_match_wins_in_priority_order():
    # Contains both a transfer keyword and a salary keyword: راتب wins.
    assert categorize("تحويل راتب الموظف") == "راتب"
    # Contains fees + purchase: رسوم wins (checked before مشتريات).
    assert categorize("رسوم شراء أونلاين") == "رسوم"


def test_all_categories_have_keywords():
    for category in CATEGORIES[:-1]:  # "أخرى" is the fallback, no keywords
        assert CATEGORY_KEYWORDS[category], f"{category} has no keywords"
