# گزارش اعتبارسنجی SARA AI ENGINE — نسخه 0.4.41

## دامنه تغییرات
- مدیریت shutdown برنامه در `sara/ui/main_window.py`.
- API انتظار برای پایان workflow در `sara/core/execution.py`.
- تست‌های جدید چرخهٔ عمر Workspace و تست انتظار برای پایان thread.

## نتایج
نتایج اجرای نهایی فرمان‌های زیر پس از تکمیل در این گزارش ثبت می‌شود:

```bash
python -W error::ResourceWarning -m unittest discover -s tests -v
python -m compileall -q sara tests main.py scripts
```

## محدودیت‌های محیط
- PySide6 در محیط فعلی نصب نیست؛ بنابراین آزمون GUI تعاملی، جابه‌جایی واقعی widgetها بین پنجره‌ها، و آزمون بصری روی Windows 11 انجام نشده است.
- مدل GGUF/llama.cpp روی سخت‌افزار مقصد اجرا و benchmark نشده است.

## ملاحظهٔ خاموش‌شدن
خاموش‌شدن عمداً cooperative است و برای جلوگیری از نابودی worker فعال یا بستن SQLite در حین استفاده، ممکن است تا پایان عملیات جاری محلی منتظر بماند. از توقف اجباری thread استفاده نمی‌شود.

## نتایج نهایی اجرای محیط ساخت
- `python -W error::ResourceWarning -m unittest discover -s tests -v`: **198 تست موفق، 0 ناموفق**؛ هیچ `ResourceWarning`ای رخ نداد.
- `python -m compileall -q sara tests main.py scripts`: موفق.
- آزمون‌های جدید: 4 تست قراردادی shutdown و 1 تست join شدن thread اجرای workflow؛ همه موفق.
- `PySide6` در محیط ساخت موجود نیست (`ModuleNotFoundError`)؛ اجرای `main.py` و آزمون widgetهای واقعی ممکن نبود.
