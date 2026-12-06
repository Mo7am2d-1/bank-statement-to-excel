# كاشف — حوّل كشف حسابك البنكي PDF إلى ملف Excel نظيف
# يعمل بدون إنترنت وبدون ذكاء اصطناعي — كل المعالجة على جهازك.
import io
import re
from pathlib import Path

import pandas as pd
import streamlit as st
from openpyxl import Workbook
from openpyxl.styles import Font

from parser import parse_statement, validate_totals, extract_raw_tables
from categories import CATEGORIES

# --- Helpers إضافية: نستخدم نسخ parser إن وُجدت، وإلا بدائل محلية ---
try:  # noqa: F401
    from parser import parse_amount as _parser_parse_amount
except Exception:  # pragma: no cover
    _parser_parse_amount = None

try:  # noqa: F401
    from parser import parse_date as _parser_parse_date
except Exception:  # pragma: no cover
    _parser_parse_date = None

try:  # noqa: F401
    from categories import categorize as _categories_categorize
except Exception:  # pragma: no cover
    _categories_categorize = None


_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def _to_float(value):
    """تحويل قيمة نصية/رقمية إلى float (للتعيين اليدوي)."""
    if _parser_parse_amount is not None:
        try:
            return _parser_parse_amount(value)
        except Exception:
            pass
    if value is None:
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip().translate(_ARABIC_DIGITS)
    if not s:
        return 0.0
    negative = False
    if s.startswith("(") and s.endswith(")"):
        negative = True
        s = s[1:-1]
    s = s.replace(",", "").replace("ج.م", "").replace("EGP", "").strip()
    if s.endswith("-"):
        negative = True
        s = s[:-1]
    try:
        num = float(s)
    except ValueError:
        return 0.0
    return -num if negative else num


def _to_date_str(value):
    """تحويل قيمة تاريخ إلى نص DD/MM/YYYY أو None."""
    if _parser_parse_date is not None:
        try:
            out = _parser_parse_date(value)
            if out:
                return str(out)
        except Exception:
            pass
    if value is None:
        return None
    s = str(value).strip().translate(_ARABIC_DIGITS)
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d.%m.%Y", "%d/%m/%y"):
        try:
            return pd.to_datetime(s, format=fmt).strftime("%d/%m/%Y")
        except (ValueError, TypeError):
            continue
    parsed = pd.to_datetime(s, dayfirst=True, errors="coerce")
    if pd.isna(parsed):
        return None
    return parsed.strftime("%d/%m/%Y")


def _categorize(description: str) -> str:
    if _categories_categorize is not None:
        try:
            return _categories_categorize(description)
        except Exception:
            pass
    text = (description or "").lower()
    if any(k in text for k in ("راتب", "salary", "مرتب")):
        return "راتب"
    if any(k in text for k in ("تحويل", "transfer")):
        return "تحويل"
    if any(k in text for k in ("سحب", "atm", "صراف", "نقدي")):
        return "سحب نقدي"
    if any(k in text for k in ("رسوم", "عمولة", "fees", "charge", "مصاريف")):
        return "رسوم"
    if any(k in text for k in ("شراء", "متجر", "سوبر", "purchase", "pos", "تسوق")):
        return "مشتريات"
    return "أخرى"


# ---------------------------------------------------------------------------
# إعداد الصفحة + RTL
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="كاشف — حوّل كشف حسابك إلى Excel",
    page_icon="🔍",
    layout="wide",
)

st.markdown(
    """
    <style>
    html, body, [class*="css"] { direction: rtl; text-align: right; }
    .stApp { direction: rtl; }
    /* مخططات Vega تُرسم باتجاه LTR حتى لا تُقصّ تسميات المحور العربي */
    div[data-testid="stVegaLiteChart"] { direction: ltr; }
    input, textarea, select { direction: rtl; text-align: right; }
    div[data-testid="stMetricValue"] { direction: ltr; text-align: right; }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("🔍 كاشف — حوّل كشف حسابك إلى Excel")
st.write(
    "حوّل كشف حسابك البنكي PDF إلى ملف Excel نظيف. "
    "يعمل بدون ذكاء اصطناعي. عند تشغيله على جهازك تتم كل المعالجة محلياً "
    "ولا تُرفع بياناتك لأي خادم. أما النسخة التجريبية المستضافة على الإنترنت "
    "فتعالج الملف على خادم."
)
st.caption(
    "الملف التجريبي بيانات وهمية لأغراض العرض فقط. في النسخة المستضافة على الإنترنت "
    "يُعالَج الملف على خادم، فلا ترفع كشوفات حساب حقيقية؛ "
    "للكشوفات الحقيقية شغّل التطبيق على جهازك."
)

SAMPLE_PATH = Path(__file__).parent / "sample_data" / "sample-statement.pdf"

AR_HEADERS = ["التاريخ", "البيان", "مدين", "دائن", "الرصيد", "التصنيف"]
COL_MAP = {
    "date": "التاريخ",
    "description": "البيان",
    "debit": "مدين",
    "credit": "دائن",
    "balance": "الرصيد",
    "category": "التصنيف",
}


def _fmt_money(value) -> str:
    try:
        return f"{float(value):,.2f}"
    except (TypeError, ValueError):
        return "—"


def _to_excel(df: pd.DataFrame) -> bytes:
    """Excel نظيف: عناوين عربية، صف عناوين عريض، صف إجمالي في الأسفل."""
    wb = Workbook()
    ws = wb.active
    ws.title = "كشف الحساب"
    ws.sheet_view.rightToLeft = True
    ws.append(AR_HEADERS)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for _, row in df.iterrows():
        balance = row["balance"]
        ws.append(
            [
                row["date"],
                row["description"],
                float(row["debit"]) if pd.notna(row["debit"]) else 0.0,
                float(row["credit"]) if pd.notna(row["credit"]) else 0.0,
                float(balance) if pd.notna(balance) else "",
                row["category"],
            ]
        )
    total_row = len(df) + 2
    ws.cell(row=total_row, column=2, value="إجمالي").font = Font(bold=True)
    ws.cell(row=total_row, column=3, value=float(df["debit"].sum())).font = Font(bold=True)
    ws.cell(row=total_row, column=4, value=float(df["credit"].sum())).font = Font(bold=True)
    for col_letter, width in zip("ABCDEF", [12, 55, 14, 14, 14, 14]):
        ws.column_dimensions[col_letter].width = width
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _to_csv(df: pd.DataFrame) -> bytes:
    out = df.rename(columns=COL_MAP)[AR_HEADERS]
    return out.to_csv(index=False, encoding="utf-8-sig").encode("utf-8-sig")


def _show_review_ui(df: pd.DataFrame, meta: dict, pdf_bytes: bytes):
    """جدول المراجعة + التحقق + الإحصاءات + التحليلات + التنزيلات."""
    opening = meta.get("opening_balance")
    closing = meta.get("closing_balance")

    # سطر بيانات الكشف
    meta_bits = []
    if meta.get("bank_name"):
        meta_bits.append(f"🏦 البنك: {meta['bank_name']}")
    if meta.get("account_holder"):
        meta_bits.append(f"👤 صاحب الحساب: {meta['account_holder']}")
    if meta.get("statement_period"):
        meta_bits.append(f"📅 الفترة: {meta['statement_period']}")
    if opening is not None:
        meta_bits.append(f"الرصيد الافتتاحي: {_fmt_money(opening)} ج.م")
    if closing is not None:
        meta_bits.append(f"الرصيد الختامي: {_fmt_money(closing)} ج.م")
    if meta_bits:
        st.info(" | ".join(meta_bits))
    for w in meta.get("parse_warnings") or []:
        st.warning(f"⚠️ {w}")

    # جدول المراجعة القابل للتعديل
    st.subheader("✏️ راجع العمليات وعدّل التصنيف")
    edited = st.data_editor(
        df,
        key="tx_editor",
        num_rows="fixed",
        width="stretch",
        column_config={
            "date": st.column_config.TextColumn("التاريخ"),
            "description": st.column_config.TextColumn("البيان"),
            "debit": st.column_config.NumberColumn("مدين", format="%.2f"),
            "credit": st.column_config.NumberColumn("دائن", format="%.2f"),
            "balance": st.column_config.NumberColumn("الرصيد", format="%.2f"),
            "category": st.column_config.SelectboxColumn(
                "التصنيف", options=CATEGORIES, required=True
            ),
        },
    )

    # التحقق من الأرصدة + الإحصاءات من الجدول المعدَّل
    totals = validate_totals(edited, opening, closing)
    if totals.get("matches") is True:
        st.success("✅ الأرصدة متطابقة: الرصيد الافتتاحي + الداخل − الخارج = الرصيد الختامي")
    elif totals.get("matches") is False:
        st.warning(
            f"⚠️ فرق في الأرصدة: المتوقع {_fmt_money(totals.get('expected_closing'))} "
            f"مقابل الختامي {_fmt_money(totals.get('closing'))} "
            f"(الفرق {_fmt_money(totals.get('difference'))}) — راجع الصفوف"
        )
    else:
        st.info("ℹ️ لم يُعثر على رصيد افتتاحي/ختامي في الكشف، فلا يمكن التحقق من الأرصدة")

    total_in = float(totals.get("total_in") or 0.0)
    total_out = float(totals.get("total_out") or 0.0)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("الداخل", f"{_fmt_money(total_in)} ج.م")
    c2.metric("الخارج", f"{_fmt_money(total_out)} ج.م")
    c3.metric("عدد العمليات", len(edited))
    c4.metric("الصافي", f"{_fmt_money(total_in - total_out)} ج.م")

    # التحليلات
    st.subheader("📊 التحليلات")
    if len(edited):
        exp = (
            edited.groupby("category")["debit"]
            .sum()
            .sort_values(ascending=False)
        )
        st.write("المصروفات حسب التصنيف")
        st.bar_chart(exp, horizontal=True)

        dates = pd.to_datetime(edited["date"], format="%d/%m/%Y", errors="coerce")
        monthly = edited.assign(month=dates.dt.strftime("%Y-%m")).dropna(subset=["month"])
        if len(monthly):
            by_month = monthly.groupby("month")[["credit", "debit"]].sum()
            by_month.columns = ["الداخل", "الخارج"]
            st.write("الداخل مقابل الخارج شهرياً")
            st.bar_chart(by_month, horizontal=True)

    # التنزيلات
    st.subheader("📥 تنزيل")
    d1, d2 = st.columns(2)
    d1.download_button(
        "⬇️ تنزيل Excel نظيف",
        data=_to_excel(edited),
        file_name="kashef-clean.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    d2.download_button(
        "⬇️ تنزيل CSV",
        data=_to_csv(edited),
        file_name="kashef-clean.csv",
        mime="text/csv",
    )


def _show_mapping_fallback(pdf_bytes: bytes, meta: dict):
    """تعيين أعمدة يدوي عندما لا يجد القارئ جدولًا."""
    st.subheader("🔧 تعيين الأعمدة يدويًا")
    st.write(
        "لم نتمكن من قراءة جدول العمليات تلقائيًا من هذا الكشف. "
        "عيّن كل عمود يدويًا من الجدول الخام أدناه ثم اضغط «تطبيق التعيين»."
    )
    try:
        raw_tables = extract_raw_tables(pdf_bytes)
    except Exception as e:  # pragma: no cover
        st.error(f"تعذّر استخراج الجداول الخام: {e}")
        return
    if not raw_tables:
        st.error("لم يُعثر على أي جدول في ملف PDF هذا. جرّب كشفًا آخر (ملف نصي، وليس ممسوحًا ضوئيًا).")
        return

    table = raw_tables[0]
    st.write("الجدول الخام (أول 30 صفًا):")
    st.dataframe(pd.DataFrame(table).head(30), width="stretch")

    n_cols = max((len(r) for r in table), default=0)
    col_labels = [f"عمود {i}" for i in range(n_cols)]
    options = ["—"] + col_labels

    def _pick(label, default_idx=None):
        return st.selectbox(
            label,
            options,
            index=(default_idx + 1) if default_idx is not None and default_idx < n_cols else 0,
        )

    c1, c2, c3 = st.columns(3)
    with c1:
        col_date = _pick("التاريخ", 0)
        col_desc = _pick("البيان", 1)
    with c2:
        col_debit = _pick("مدين", 2)
        col_credit = _pick("دائن", 3)
    with c3:
        col_balance = _pick("الرصيد", 4 if n_cols > 4 else None)
    skip_header = st.checkbox("تخطَّ الصف الأول (عناوين)", value=True)

    if st.button("✅ تطبيق التعيين"):
        if col_date == "—" or col_desc == "—":
            st.error("اختر عمودي التاريخ والبيان على الأقل.")
            return
        if col_debit == "—" and col_credit == "—":
            st.error("اختر عمود مدين أو دائن على الأقل.")
            return

        def _idx(choice):
            return int(choice.replace("عمود ", "")) if choice != "—" else None

        i_date, i_desc = _idx(col_date), _idx(col_desc)
        i_debit, i_credit, i_bal = _idx(col_debit), _idx(col_credit), _idx(col_balance)

        rows = []
        for raw in table[1:] if skip_header else table:
            def _cell(i):
                return raw[i] if i is not None and i < len(raw) else ""

            date_str = _to_date_str(_cell(i_date))
            if not date_str:
                continue
            debit = _to_float(_cell(i_debit)) if i_debit is not None else 0.0
            credit = _to_float(_cell(i_credit)) if i_credit is not None else 0.0
            bal_raw = _cell(i_bal) if i_bal is not None else ""
            balance = _to_float(bal_raw) if str(bal_raw).strip() else float("nan")
            desc = str(_cell(i_desc)).strip()
            rows.append(
                {
                    "date": date_str,
                    "description": desc,
                    "debit": debit,
                    "credit": credit,
                    "balance": balance,
                    "category": _categorize(desc),
                }
            )
        if not rows:
            st.error("لم تُستخرج أي عملية من التعيين الحالي — راجع اختيار الأعمدة.")
            return
        mapped = pd.DataFrame(rows, columns=["date", "description", "debit", "credit", "balance", "category"])
        st.session_state["df"] = mapped
        st.session_state["meta"] = meta
        st.success(f"✅ تم تطبيق التعيين: {len(mapped)} عملية.")
        st.rerun()


# ---------------------------------------------------------------------------
# الرفع / الملف التجريبي
# ---------------------------------------------------------------------------
uploaded = st.file_uploader("ارفع كشف الحساب (PDF)", type=["pdf"])

if st.button("🧪 جرّب بالملف التجريبي"):
    if SAMPLE_PATH.exists():
        st.session_state["source_id"] = "sample"
        st.session_state["pdf_bytes"] = SAMPLE_PATH.read_bytes()
    else:
        st.error("الملف التجريبي غير موجود بعد — ارفع ملف PDF بنفسك.")

if uploaded is not None:
    source_id = f"upload:{uploaded.name}:{uploaded.size}"
    if st.session_state.get("source_id") != source_id:
        st.session_state["source_id"] = source_id
        st.session_state["pdf_bytes"] = uploaded.getvalue()

# التحليل عند وجود ملف جديد
if st.session_state.get("pdf_bytes") is not None and st.session_state.get("source_id"):
    if st.session_state.get("parsed_for") != st.session_state["source_id"]:
        try:
            df, meta = parse_statement(st.session_state["pdf_bytes"])
        except Exception as e:  # pragma: no cover
            st.error(f"تعذّر تحليل الملف: {e}")
            df, meta = pd.DataFrame(
                columns=["date", "description", "debit", "credit", "balance", "category"]
            ), {"parse_warnings": [str(e)]}
        st.session_state["df"] = df
        st.session_state["meta"] = meta
        st.session_state["parsed_for"] = st.session_state["source_id"]

# العرض
if st.session_state.get("df") is not None:
    df = st.session_state["df"]
    meta = st.session_state.get("meta") or {}
    if len(df) == 0:
        _show_mapping_fallback(st.session_state["pdf_bytes"], meta)
    else:
        _show_review_ui(df, meta, st.session_state["pdf_bytes"])
