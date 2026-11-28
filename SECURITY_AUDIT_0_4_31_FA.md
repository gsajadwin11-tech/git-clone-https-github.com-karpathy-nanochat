# ممیزی امنیت ارتباطات خروجی — نسخه 0.4.31

## دامنه
بررسی و سخت‌سازی مسیرهای HTTP خروجی در WebResearch، Site Monitor و Opportunity Hunter.

## تغییرات تأییدشده در سورس
1. سیاست مشترک `sara.core.safe_http.validate_public_http_url` برای اعتبارسنجی scheme، credentials، host، port و پاسخ‌های DNS.
2. رد مقصد در صورت مشاهده هر IP غیرعمومی در پاسخ DNS.
3. اعتبارسنجی هر redirect قبل از دنبال‌کردن آن؛ redirect به میزبان دیگر به‌صورت پیش‌فرض رد می‌شود.
4. استفاده WebResearch و Site Monitor از `safe_open`؛ Opportunity Hunter نیز اعتبارسنجی عمومی خود را به تابع مشترک واگذار می‌کند و redirect handler اختصاصی هم‌چنان مقصد هر hop را بررسی می‌کند.
5. خواندن پاسخ WebResearch با سقف بایتی در محل مصرف.

## اعتبارسنجی اجراشده
- `python -m compileall -q sara tests` موفق.
- `python -m unittest discover -s tests -q`: تعداد 173 تست موفق.
- آزمون‌های تازه شامل رد loopback، URL غیر HTTP، DNS خصوصی، DNS ترکیبی عمومی/خصوصی، redirect خصوصی، redirect بین میزبان‌ها و redirect مجاز هم‌میزبان هستند.
- در اجرای تست‌ها چند `ResourceWarning` قدیمی از اتصال‌های SQLite در `sara/core/persona.py` مشاهده شد؛ این هشدارها باعث شکست تست نشدند، اما باید جداگانه اصلاح شوند.

## موارد حل‌نشده
- DNS rebinding/TOCTOU: اعتبارسنجی DNS و اتصال بعدی pin نشده‌اند؛ رفع کامل نیازمند transport متصل‌شونده به IP تأییدشده با حفظ Host و TLS SNI یا پراکسی خروجی کنترل‌شده است.
- کنترل شبکه در سطح سیستم‌عامل و Sandbox واقعی هنوز پیاده‌سازی نشده‌اند.
- اجرای GUI و تست روی Windows 11 مقصد انجام نشده است.
- این نسخه را نباید «مصون در برابر تمام حملات SSRF» یا «دارای sandbox سیستم‌عامل» توصیف کرد.
