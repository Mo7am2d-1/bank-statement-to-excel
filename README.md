# كاشف — حوّل كشف حسابك إلى Excel

**Kashef** — Bank statement PDF → clean Excel. Arabic-first, fully offline.

---

## المشكلة | The Problem

المحاسبون يعيدون كتابة ٨٠–٣٥٠ عملية يدويًا من كل كشف حساب بنكي PDF.
الأدوات الموجودة تنكسر مع التخطيطات العربية، وأسعارها اشتراكات شهرية.

Accountants retype 80–350 transactions by hand from every bank-statement PDF.
Existing tools break on Arabic layouts and charge monthly subscriptions.

## المميزات | Features

- 📄 يقرأ كشف الحساب PDF ويستخرج العمليات (التاريخ، البيان، مدين، دائن، الرصيد)
- 🏷️ تصنيف تلقائي للعمليات (راتب، تحويل، سحب نقدي، رسوم، مشتريات، أخرى) — قابل للتعديل يدويًا
- ✅ التحقق من الأرصدة: الرصيد الافتتاحي + الداخل − الخارج = الرصيد الختامي
- 📊 تحليلات: المصروفات حسب التصنيف، والداخل مقابل الخارج شهريًا
- ✏️ جدول مراجعة قابل للتعديل قبل التصدير
- 🔧 تعيين أعمدة يدوي للبنوك التي لا يتعرف عليها القارئ تلقائيًا
- 📥 تصدير Excel نظيف (عناوين عربية) + CSV
- 🔒 **يعمل بدون إنترنت وبدون ذكاء اصطناعي** — كل المعالجة على جهازك،
  ولا تُرفع بياناتك لأي خادم. لا مفاتيح API ولا أسرار مطلوبة.

## التشغيل محليًا | Run locally

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

ثم افتح http://localhost:8501 في المتصفح.

## النشر على Streamlit Cloud | Deploy

1. ارفع هذا المجلد إلى مستودع GitHub.
2. في [Streamlit Cloud](https://share.streamlit.io) اختر المستودع.
3. الملف الرئيسي: `app.py` — ولا حاجة لأي Secrets.

## حدود صادقة | Honest limits (v1)

- ملفات PDF نصية فقط — لا يدعم الكشوفات الممسوحة ضوئيًا (لا OCR للعربية بعد).
- بعض البنوك تحتاج تعيين الأعمدة يدويًا (الواجهة توفر ذلك).
- التحقق من الأرصدة يحتاج وجود رصيد افتتاحي وختامي داخل الكشف.
- الملف التجريبي بيانات وهمية لأغراض العرض فقط.

## الملفات | Files

- `app.py` — واجهة Streamlit (عربية RTL)
- `parser.py` — استخراج العمليات من PDF
- `categories.py` — قوائم التصنيفات
- `sample_data/sample-statement.pdf` — كشف تجريبي وهمي
- `tests/` — اختبارات pytest
