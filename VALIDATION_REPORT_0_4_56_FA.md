# گزارش اعتبارسنجی SARA AI ENGINE 0.4.56

تاریخ: 2026-11-28  
محیط: Python 3.12، SQLite محلی؛ بدون Sandbox تأییدشده و بدون Windows مقصد.

## تغییرات این انتشار
- SandboxGate fail-closed، پوشش دفتر فعالیت و زمانبند آفلاین reportها.

## نتایج اجراشده
| گیت | فرمان | نتیجه |
|---|---|---|
| آزمون کامل | `python -W error::ResourceWarning -m unittest discover -s tests -q` | **311 تست موفق، 0 ناموفق** |
| تست هدف | `python -m unittest tests.test_sandbox_gate tests.test_activity_coverage tests.test_report_scheduler -q` | ۱۲ تست موفق |
| کامپایل | `python -m compileall -q sara tests main.py scripts` | موفق |
| بستهبندی | `python scripts/package_release.py --output ...` | موفق، `ZipFile.testzip()` بدون خطا |
| هش منابع | فایلهای تغییریافته | `RELEASE_MANIFEST_0_4_56.sha256` |

## پوشش تستهای تازه
- رد عملیات high/critical در نبود probe، اجازهمداری با probe تأییدشده، ورودی نامعتبر و probe خراب.
- مناطق ثبتشده/ثبتنشدهٔ دفتر و یادداشت عدم استنتاج کار ثبتنشده.
- زمانبند خاموش، اجرایdaily یکبار در هر دوره، تاریخهایweekly/monthly، پایداری تنظیمات، اعتبارسنجی وعدم ادعای عملیاتی بودن.

## محدودیت اعتبار
- Sandbox سطح OS و Job Objects اثبات نشدند؛ Gate صرفاً fail-closed است.
- پوشش کامل دفتر و اجرای زمانبند در Windows مقصد آزمون نشدند.
- وضعیتها `partial` باقی میمانند و ارتقا به `verified` منوط به آزمون مقصد و بازبینی انسان است.
- هش منابع در فایل جداگانه ثبت شد تا از ارجاع به خود جلوگیری شود.
