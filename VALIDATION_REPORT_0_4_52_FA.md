# گزارش اعتبارسنجی SARA AI ENGINE 0.4.52

تاریخ: 2026-11-28  
محیط: Python 3.12، SQLite محلی؛ رابط PySide6 در محیط ساخت فقط بهصورت AST بررسی شد، اجرای GUI واقعی انجام نشد.

## تغییرات این انتشار
- پنل فقطخواندنی Command Center در `MainWindow`.
- مهاجرت دوم Capability Registry و سه تست قرارداد UI.

## نتایج اجراشده
| گیت | فرمان | نتیجه |
|---|---|---|
| آزمون کامل | `python -W error::ResourceWarning -m unittest discover -s tests -q` | **۲۷۹ تست موفق، ۰ ناموفق** |
| تست هدف | `python -m unittest tests.test_command_center_ui_contract tests.test_capability_registry -q` | ۱۱ تست موفق |
| کامپایل | `python -m compileall -q sara tests main.py scripts` | موفق |
| بستهبندی | `python scripts/package_release.py --output ...` | ۲۲۷ فایل، `ZipFile.testzip()` بدون خطا |
| هش منابع | فایلهای تغییریافته | `RELEASE_MANIFEST_0_4_52.sha256` |

## پوشش تستهای تازه
- قرارداد UI: وجود پنل فقطخواندنی در `conversation_tabs`، اتصال دکمه و تغییر تب، منبع دادهٔ `build/render_fa` و نبود تماس شبکهای در مسیر تازهسازی.
- رجیستری: ارتقای رکورد دستنخوردهٔ 0.4.51 به شواهد UI و عدم بازنویسی وضعیت سفاری مالک.

## محدودیت اعتبار
- هیچیک از تستها رابط گرافیکی را واقعی اجرا نکردهاند؛ تستها سطح سورس (AST)اند.
- وضعیت `command_center` `partial` باقی میماند و `verified` تنها پس از اجرای GUI روی Windows مقصد و بازبینی انسان مجاز است.
- برای جلوگیری از ارجاع به خود، هش منابع در فایل جداگانه ثبت شد.
