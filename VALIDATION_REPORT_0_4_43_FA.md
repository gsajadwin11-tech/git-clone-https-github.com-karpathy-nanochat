# گزارش اعتبارسنجی SARA AI ENGINE — نسخه 0.4.43

## دامنه
- اعتبارسنجی پیش از بارگذاری مدل GGUF در `sara/core/runtime.py`.
- بررسی خطاهای تنظیمات محیطی، حفظ Runtime قبلی در صورت شکست پیکربندی جایگزین و کنترل پاسخ llama.cpp.
- آزمون‌های جدید در `tests/test_local_runtime_preflight.py`.

## نتایج اجرای کل پروژه
- `python -W error::ResourceWarning -m unittest discover -s tests -v`: **208 تست موفق، 0 ناموفق**.
- `python -m compileall -q sara tests main.py scripts`: موفق.
- بسته انتشار با 179 فایل ساخته شد؛ `ZipFile.testzip()` سالم و فایل‌های cache برابر صفر هستند.

## آزمون‌های اختصاصی
- فایل معتبر با امضای GGUF و نرمال‌سازی پارامترها.
- مسیر مفقود، امضای نامعتبر و فایل کوچک.
- محدوده‌های نامعتبر context، GPU layers و threads.
- عدم جایگزینی Runtime قبلی هنگام شکست بارگذاری مدل جدید.
- پیام خطای دقیق برای مقدار غیرعددی متغیر محیطی.
- خطای قابل فهم در نبود `llama-cpp-python` پس از preflight.

## محدودیت‌های صریح
- مدل GGUF واقعی در محیط ساخت موجود نبود؛ inference واقعی اجرا نشده است.
- وجود GPU NVIDIA و ظرفیت VRAM روی سیستم مقصد در این محیط قابل تأیید نیست؛ benchmark RTX 4060 انجام نشده است.
- بارگذاری و عملکرد `llama-cpp-python` با CUDA باید روی Windows 11 مقصد و با مدل واقعی آزمایش شود.
- GUI و Dock/Undock واقعی نیز در این مرحله آزمون نشده‌اند.
