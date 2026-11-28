# تغییرات نسخه 0.4.19

- افزودن OperationLedger پایدار با کلید یکتا و کنترل تعارض payload/action.
- وضعیت‌های prepared، executing، confirmed، uncertain و failed.
- جلوگیری از شروع عملیات بدون تأیید انسانی در مواردی که approval_required فعال است.
- نگه‌داشتن عملیات uncertain برای reconciliation؛ بدون retry خودکار.
- اتصال OperationLedger به MemoryStore.
- اصلاح مسیر دیتابیس ResilienceEngine تا کنار دیتابیس انتخاب‌شدهٔ MemoryStore قرار گیرد؛ جلوگیری از اشتراک ناخواستهٔ دیتابیس تاب‌آوری بین Storeهای مستقل.
- افزودن تست‌های چرخه وضعیت، تأیید انسانی، تعارض کلید، ماندگاری و وضعیت نامطمئن.

محدودیت: executorهای واقعی هنوز باید به صورت مرحله‌ای به ledger متصل شوند. این نسخه exactly-once در سرویس خارجی را تضمین نمی‌کند.
