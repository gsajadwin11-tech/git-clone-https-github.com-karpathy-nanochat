# گزارش اعتبارسنجی SARA AI ENGINE 0.4.33

- نسخهٔ پایه: 0.4.32
- تغییر اصلی: پنجرهٔ مستقل چت با Dock/Undock و استفادهٔ مشترک از همان ویجت‌ها و نشست اصلی.
- `python -m compileall -q sara tests main.py`: موفق.
- `python -m unittest discover -s tests -q`: 179 تست موفق، صفر شکست.
- `python -m compileall -q sara tests main.py`: موفق.
- تست بصری PySide6 و تعامل واقعی پنجره‌ها در این محیط انجام نشده؛ PySide6 نصب نیست.
- هشدارهای `ResourceWarning` اتصال‌های SQLite در مسیر persona در زمان تست‌ها همچنان مشاهده شد؛ تست‌ها موفق بودند.
- آزمون مقصد لازم: Windows 11، بازشدن پنجرهٔ چت، مخفی/بازیابی، Dock/Undock چندباره، حفظ متن پیش‌نویس و پیوست، ارسال پیام، تغییر پروژه حین اجرا و بستن برنامه.
