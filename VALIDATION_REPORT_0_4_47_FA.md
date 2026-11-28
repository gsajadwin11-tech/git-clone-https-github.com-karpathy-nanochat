# گزارش اعتبارسنجی SARA AI ENGINE — نسخه 0.4.47

## دامنه تغییر
- افزودن Windows QA Scenario Runner و قرارداد UI/Vision adapter.
- ثبت شواهد screenshot با hash، گزارش JSON، assertion فایل، محدودسازی Workspace و checkpoint امن.
- الزام approval برای اجرای برنامه و جلوگیری از shell command string.
- ارتقای شفاف وضعیت Windows QA و Visual QA در Capability Registry.

## نتایج
- `python -W error::ResourceWarning -m unittest discover -s tests -q`: **228 تست موفق، 0 ناموفق** (6.176 ثانیه).
- `python -m compileall -q sara tests main.py scripts`: موفق.
- تست‌های سناریو در محیط توسعه با mock adapter هستند؛ این‌ها صحت منطق orchestration را می‌سنجند، نه صحت برنامه روی دسکتاپ Windows.

## محدودیت‌ها
- backend واقعی Vision/OCR هنوز متصل نیست.
- GUI automation باید روی Windows 11 مقصد با PyAutoGUI و برنامه واقعی آزمایش شود.
- اتصال مستقیم به Tool Gateway و Approval UI در گام بعد تکمیل می‌شود.

