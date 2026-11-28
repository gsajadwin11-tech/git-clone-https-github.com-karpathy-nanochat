# گزارش اعتبارسنجی SARA AI ENGINE 0.4.54

تاریخ: 2026-11-28  
محیط: Python 3.12، SQLite محلی؛ بدون موتور OCR و بدون Windows مقصد.

## تغییرات این انتشار
- adapter بینایی/OCR محلی fail-closed و شاهد کمکی pixel-diff.
- قابلیت `local_vision_adapter` با وضعیت `unverified`.

## نتایج اجراشده
| گیت | فرمان | نتیجه |
|---|---|---|
| آزمون کامل | `python -W error::ResourceWarning -m unittest discover -s tests -q` | **294 تست موفق، 0 ناموفق** |
| تست هدف | `python -m unittest tests.test_local_vision -q` | ۶ تست موفق |
| کامپایل | `python -m compileall -q sara tests main.py scripts` | موفق |
| بستهبندی | `python scripts/package_release.py --output ...` | موفق، `ZipFile.testzip()` بدون خطا |
| هش منابع | فایلهای تغییریافته | `RELEASE_MANIFEST_0_4_54.sha256` |

## پوشش تستهای تازه
- جایگزین unavailable، factory fail-closed، تطابق متن OCR با الگوی ساخت‌یافته، شکست تطابق، expectation نامعتبر، شکست OCR، محدودیت Workspace و مقایسه پیکسل همراه با محدودیت صداقت.

## محدودیت اعتبار
- موتور OCR نصب نیست؛ مسیر واقعی OCR آزمون نشد و تمام نتایج عملیاتی `unverified`اند.
- اجرای Windows QA و دقت بینایی روی Windows مقصد تأیید نشد؛ وضعیتها `partial` و `unverified` باقی میمانند.
- هش منابع در فایل جداگانه ثبت شد تا از ارجاع به خود جلوگیری شود.
