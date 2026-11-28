# گزارش اعتبارسنجی SARA AI ENGINE — نسخه 0.4.45

## تغییرات آزموده‌شده
- تشخیص چند GPU و تبدیل حافظه گزارش‌شده از MiB به GiB.
- خواندن نسخه درایور NVIDIA.
- تشخیص build دارای GPU offload، build بدون GPU offload و build فاقد API تشخیص قابلیت.
- مدیریت نبود `nvidia-smi`، خطای درایور و نبود `llama-cpp-python` بدون crash.
- عدم ادعای آمادگی CUDA در صورت نامشخص بودن GPU یا Runtime.

## نتایج اجرا
- `python -W error::ResourceWarning -m unittest discover -s tests -v`: **213 تست موفق، 0 ناموفق**.
- `python -m compileall -q sara tests main.py scripts`: موفق.
- اجرای واقعی `python scripts/diagnose_local_runtime.py` در محیط ساخت: اسکریپت بدون crash گزارش JSON تولید کرد؛ ابزار `nvidia-smi` و ماژول `llama-cpp-python` در این محیط در دسترس نبودند، بنابراین وضعیت inference سخت‌افزاری تأیید نشد.

## دامنه و محدودیت
آزمون‌ها با خروجی‌های mock شده انجام می‌شوند؛ سخت‌افزار واقعی NVIDIA، درایور ویندوز، build CUDA و بارگذاری مدل GGUF در این محیط در دسترس نیستند. برای تأیید نهایی باید اسکریپت تشخیص و سپس بارگذاری یک مدل واقعی روی Windows 11 اجرا شود.
