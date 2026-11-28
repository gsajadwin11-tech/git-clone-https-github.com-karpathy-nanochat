# گزارش اعتبارسنجی SARA AI ENGINE — نسخه 0.4.42

## دامنه
- همگام‌سازی زمینه پروژه با سرویس چت مشترک در `sara/ui/main_window.py`.
- آزمون یکپارچگی نشست‌های مالک/مهمان، تاریخچه پایدار و دسترسی پیوست‌ها در `tests/test_chat_workspace_integration.py`.

## نتایج تأییدشده
- `python -W error::ResourceWarning -m unittest discover -s tests -v`: **202 تست موفق، 0 ناموفق**.
- آزمون‌ها شامل چهار سناریوی یکپارچگی جدید هستند: ماندگاری تاریخچه پس از restart، جداسازی نشست مهمان/مالک، جداسازی دسترسی پیوست‌ها و انتخاب دانش پروژه فعال.
- `python -m compileall -q sara tests main.py scripts`: موفق.
- بستهٔ ZIP با `scripts/package_release.py` ساخته و با `ZipFile.testzip()` بررسی می‌شود؛ هماهنگی README/VERSION و نبود cache در آرشیو نیز کنترل می‌شود.

## محدودیت
PySide6 در محیط ساخت موجود نیست (`ModuleNotFoundError`)؛ آزمون GUI تعاملی و Dock/Undock واقعی روی Windows 11 انجام نشده است. این گزارش ادعای تأیید رفتار بصری یا رویدادهای واقعی Qt ندارد. اجرای GGUF/llama.cpp و benchmark سخت‌افزاری نیز انجام نشده است.
