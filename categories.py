"""Arabic-first transaction categorizer for Kashef (كاشف).

Keyword matching is deliberately simple and offline: first matching
keyword wins, checked in a fixed priority order.
"""

CATEGORIES = ["راتب", "تحويل", "سحب نقدي", "رسوم", "مشتريات", "أخرى"]

CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "راتب": ["راتب", "مرتب", "salary", "payroll"],
    "تحويل": ["تحويل", "transfer", "حوالة"],
    "سحب نقدي": ["سحب", "atm", "صراف", "withdrawal", "cash"],
    "رسوم": ["رسوم", "عمولة", "fees", "charges", "مصاريف"],
    "مشتريات": ["شراء", "مشتريات", "pos", "purchase", "متجر", "سوبر ماركت", "carrefour"],
}

# Priority order for matching (first match wins).
_CATEGORY_ORDER = ["راتب", "تحويل", "سحب نقدي", "رسوم", "مشتريات"]


def categorize(description: str) -> str:
    """Return the category for a transaction description.

    Case-insensitive substring match, Arabic-first keywords.
    Returns "أخرى" when nothing matches.
    """
    if not description:
        return "أخرى"
    text = str(description).lower()
    for category in _CATEGORY_ORDER:
        for keyword in CATEGORY_KEYWORDS[category]:
            if keyword.lower() in text:
                return category
    return "أخرى"
