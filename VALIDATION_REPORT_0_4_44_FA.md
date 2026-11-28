# گزارش اعتبارسنجی SARA AI ENGINE — نسخه 0.4.44

## تغییرات آزموده‌شده
- تجزیه سربرگ GGUF شامل magic، version، tensor_count و metadata_count.
- رد فایل کوتاه‌تر از 24 بایت، نسخه خارج از 1 تا 3، تعداد Tensor صفر/غیرمنطقی و Metadata بیش از سقف محافظتی.
- بازگرداندن جزئیات سربرگ در RuntimePreflight.
- استفاده از اعتبارسنجی مشترک در ModelRegistry.add و جلوگیری از ثبت فایل GGUF نامعتبر.

## نتایج اجرا
- `python -W error::ResourceWarning -m unittest discover -s tests -v`: **209 تست موفق، 0 ناموفق**.
- `python -m compileall -q sara tests main.py scripts`: موفق.

## دامنه و محدودیت
- آزمون‌ها از فایل‌های کوچک ساختگی با سربرگ GGUF استفاده می‌کنند؛ هیچ مدل زبانی واقعی بارگذاری نشده است.
- صحت کل payload، tensor offsets و metadata values توسط این preflight سبک بررسی نمی‌شوند.
- CUDA، llama-cpp-python با build CUDA و inference روی RTX 4060 باید روی Windows 11 مقصد آزمایش شوند.
- GUI و Dock/Undock واقعی در این محیط آزموده نشده‌اند.
