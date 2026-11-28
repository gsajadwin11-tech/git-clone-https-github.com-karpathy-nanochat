# گزارش اعتبارسنجی SARA AI ENGINE 0.4.32

- نسخه داخل بسته: 0.4.32
- `python -m unittest discover -s tests -q`: 176 تست موفق، صفر شکست.
- `python -m compileall -q sara tests`: موفق.
- تست اختصاصی `tests.test_safe_http`: 10 تست موفق.
- در زمان تست‌ها ResourceWarning اتصال SQLite در مسیر persona مشاهده شد؛ تست‌ها با موفقیت کامل شدند.
- تست GUI روی Windows 11، اجرای مدل GGUF روی RTX 4060، میکروفون زنده و آزمون شبکه واقعی در این محیط انجام نشده‌اند.
- DNS rebinding/TOCTOU همچنان ریسک باز است.
