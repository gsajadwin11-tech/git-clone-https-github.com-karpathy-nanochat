# موتور تاب‌آوری و بازیابی سارا — پایهٔ نسخه 0.4.18

## هدف
ثبت ماندگار رخدادهای شکست/موفقیت سرویس‌ها، ارائهٔ وضعیت Circuit Breaker و تصمیم محافظه‌کارانه دربارهٔ retry.

## قابلیت‌های پیاده‌سازی‌شده
- ذخیرهٔ وضعیت سرویس و تاریخچهٔ رخدادها در SQLite.
- وضعیت‌های `closed`، `open` و `half_open` بر اساس آستانه و زمان بازیابی.
- جلوگیری از درخواست جدید در وضعیت `open` از طریق `allow_request`.
- بازنشانی شمارندهٔ شکست پس از موفقیت.
- دروازهٔ retry محدود با بررسی transient بودن خطا، سقف تلاش و idempotency.
- جلوگیری از retry خودکار عملیات غیر idempotent، مگر اینکه کلید idempotency ارائه شده باشد.

## محدودیت‌های صادقانه
- این نسخه هنوز Circuit Breaker را به تمام executorها، crawler، عملیات وب/دسکتاپ یا رابط کاربری متصل نکرده است؛ مصرف‌کننده باید `allow_request` و ثبت رخداد را فراخوانی کند.
- `half_open` فقط وضعیت را گزارش می‌کند؛ قفل/lease توزیع‌شده برای تضمین «فقط یک probe» در چند پردازه هنوز وجود ندارد.
- کلید idempotency صرفاً شرط سیاست retry است؛ اجرای یکتای عملیات باید توسط سیستم مقصد یا ledger تراکنشی جداگانه تضمین شود.
- بازیابی workflow پس از restart همچنان به workflow و checkpoint سازگار نیاز دارد؛ این ماژول به‌تنهایی اجرای workflow را از نو راه‌اندازی نمی‌کند.
- هیچ CAPTCHA، 2FA، پرداخت، امضا یا ارسال تعهدآور را خودکار انجام نمی‌دهد.

## نمونه استفاده
```python
engine = ResilienceEngine("~/.sara_ai_engine/resilience.sqlite3")
if engine.allow_request("local-model:coder"):
    try:
        result = call_model()
        engine.record_success("local-model:coder")
    except TimeoutError as exc:
        engine.record_failure("local-model:coder", str(exc))
```

مسیر `~` در مثال باید پیش از ساخت نمونه با `Path.home()` گسترش داده شود.
