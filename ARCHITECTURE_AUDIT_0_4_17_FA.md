# گزارش ممیزی معماری SARA AI ENGINE — مبنای 0.4.17

تاریخ بررسی: 2026-11-27  
دامنه: بررسی ایستای سورس نسخه 0.4.17، اجرای مجموعه تست، بررسی یکپارچگی ZIP و smoke test محدود. این گزارش جایگزین تست GUI روی Windows، آزمون شبکه واقعی یا آزمون نفوذ نیست.

## خلاصه اجرایی

- نسخهٔ پایه در ZIP سالم بود و مقدار `VERSION` برابر 0.4.17 بود.
- مجموعهٔ تست پایه در محیط بررسی: 104 تست، همگی موفق.
- نسخهٔ توسعه‌یافته 0.4.18 پس از افزودن پنج تست تاب‌آوری: 109 تست، همگی موفق.
- زیرساخت‌هایی برای orchestrator چندعاملی، snapshot وظایف در SQLite، checkpoint اتمیک اجرای تعاونی، fallback مدل و ToolGuard وجود دارند.
- با این حال، وضعیت فعلی هنوز «موتور خودترمیم یکپارچه» نیست. چند زیرساخت مستقل وجود دارد اما اتصال سراسری و بازیابی خودکار پس از restart کامل نیست.

## یافته‌های ممیزی

| حوزه | شواهد در کد | ارزیابی |
|---|---|---|
| زنجیرهٔ ۷ عامل | `sara/core/orchestrator.py` و `agents.py` | پیاده‌سازی پایه وجود دارد؛ اجرای واقعی وابسته به runtime adapter تزریقی است. |
| ذخیرهٔ وضعیت وظایف | `Orchestrator._persist` و `MemoryStore.latest_task_snapshots` | Snapshot در SQLite ثبت و آخرین وضعیت هر task قابل بازیابی است. |
| بازیابی وظایف | `Orchestrator.recover_latest(project)` | بازیابی داده به حافظهٔ فعال انجام می‌شود؛ راه‌اندازی خودکار workflow پس از restart و کنترل side effectها کامل نیست. |
| checkpoint اجرای طولانی | `sara/core/execution.py` | نوشتن اتمیک فایل و safe point / pause / resume در همان پردازه وجود دارد. |
| بازیابی checkpoint بعد از restart | سازندهٔ `ExecutionCoordinator` | فایل قبلی خوانده و به اجرای قابل ادامه تبدیل نمی‌شود؛ این یک شکاف مهم است. |
| fallback مدل | `sara/core/recovery.py`, `runtime.py` | جست‌وجوی PLP پیش از انتخاب مدل جایگزین و retry محدود وجود دارد؛ وضعیت سلامت مدل بین فراخوانی‌ها پایدار نیست. |
| ToolGuard | `sara/core/policy_engine.py` | خود فایل صریحاً می‌گوید API guard است، نه OS sandbox؛ اتصال اجباری به همهٔ executorها اثبات نشده است. |
| QualityGate | `sara/core/policy_engine.py` | primitive کنترل release وجود دارد؛ اثبات نشده که همهٔ مسیرهای تحویل آن را الزاماً اجرا کنند. |
| پایش فرصت | `sara/workforce/opportunities.py` | crawler محدود و بررسی دستی فرصت‌ها وجود دارد؛ scheduler ماندگار و اعلان کامل از این ماژول اثبات نمی‌شود. |
| ذخیره‌سازی | `sara/core/store.py` | SQLite و event log وجود دارد؛ رمزنگاری پایگاه داده و سیاست retention/backup کامل در این ممیزی اثبات نشد. |

## ریسک‌های اولویت‌دار

### P0 — بازیابی پس از restart
`ExecutionCoordinator` در زمان ساخت فقط state پیش‌فرض ایجاد می‌کند و checkpoint موجود را بارگذاری نمی‌کند. بنابراین checkpoint فعلی برای مکث/ادامه در همان اجرای زنده مناسب است، اما به‌تنهایی تضمین‌کنندهٔ resume پس از بسته‌شدن برنامه یا crash نیست.

### P0 — جلوگیری از تکرار عملیات جانبی
`Orchestrator.resume` می‌تواند taskهای ذخیره‌شده را دوباره اجرا کند، اما در کد فعلی سازوکار سراسری idempotency برای عملیات خارجی/تعهدآور مشاهده نشد. برای ارسال پیشنهاد، ثبت‌نام، پرداخت یا بارگذاری اسناد باید ledger عملیات، وضعیت تأیید و بررسی نتیجهٔ قبلی پیش از retry اضافه شود.

### P1 — اتصال اجباری کنترل امنیتی
ToolGuard در دسترس است، اما تا وقتی تمام مسیرهای اجرای ابزار آن را اجباری نکنند، نباید کل سیستم را sandbox‌شده توصیف کرد.

### P1 — سلامت مدل و سرویس‌ها
fallback مدل وجود دارد، ولی circuit breaker پایدار، پنجرهٔ سلامت سرویس و محدودیت retry مشترک بین ابزارها در نسخهٔ پایه مشاهده نشد. در نسخهٔ 0.4.18 یک هستهٔ اولیه برای این بخش افزوده شده است.

### P1 — امنیت crawler
محدودیت‌های اولیهٔ دامنه و IP در OpportunityHunter وجود دارد؛ بررسی عمیق redirect، DNS rebinding، IPv6، محدودیت اندازه/زمان پاسخ و مقابله با crawl trap هنوز لازم است.

## تغییر واقعی انجام‌شده در 0.4.18

- افزودن `sara/core/resilience.py` با SQLite-backed incident log و Circuit Breaker پایه.
- وضعیت‌های `closed`، `open` و `half_open`.
- ثبت شکست و موفقیت و حفظ وضعیت پس از بازشدن مجدد دیتابیس.
- دروازهٔ retry با سقف تلاش، transient بودن خطا و idempotency.
- اتصال نمونهٔ `ResilienceEngine` به `MemoryStore` از مسیر `store.resilience`.
- افزودن `tests/test_resilience.py` شامل پنج تست.

## محدودیت‌های نسخهٔ 0.4.18

- Circuit breaker هنوز به همهٔ model executorها، crawler و ابزارهای وب/دسکتاپ متصل نشده است.
- `half_open` وضعیت را محاسبه می‌کند، اما lease اتمیک بین چند پردازه برای محدودکردن probe ندارد.
- retry gate فعلاً API سیاست است؛ تمام call siteها هنوز از آن عبور نمی‌کنند.
- recovery workflow پس از restart و idempotency ledger عملیات خارجی هنوز پیاده‌سازی نشده‌اند.
- تست GUI ویندوز، تست میکروفون زنده، تست سایت واقعی و تست نفوذ انجام نشده‌اند.

## برنامهٔ اصلاح بعدی

1. طراحی و پیاده‌سازی durable workflow resume با schema نسخه‌دار، اعتبارسنجی checkpoint و recovery state machine.
2. افزودن operation ledger با کلید یکتا و وضعیت‌های prepared / executing / confirmed / uncertain / failed؛ retry عملیات uncertain فقط پس از بررسی وضعیت مقصد یا تأیید انسانی.
3. اتصال circuit breaker و retry policy به `AdaptiveAgentRuntime` و سپس crawler و ابزارهای بیرونی.
4. اعمال ToolGuard به‌صورت اجباری در یک ToolExecutor مرکزی؛ محدودیت فایل‌سیستم/شبکه و process isolation جداگانه.
5. سخت‌سازی crawler و تست با mock HTTP server برای redirect، DNS، timeout، حجم پاسخ و URLهای چرخه‌ای.
6. افزودن integration tests و سناریوهای crash/restart، نه صرفاً unit tests.

## فرمان‌های اعتبارسنجی اجراشده

- `unzip -t` روی ZIP پایه: سالم.
- `python -m unittest discover -s tests -q` روی پایه: 104 تست موفق.
- همان فرمان روی 0.4.18: 109 تست موفق.
- `python -m compileall -q sara tests`: موفق.
- smoke test ساخت `MemoryStore` و ثبت رخداد در `store.resilience`: موفق.

نتیجهٔ نهایی: 0.4.18 یک گام واقعی و تست‌شده در ایجاد لایهٔ تاب‌آوری است، اما هنوز نباید آن را بازیابی خودکار سراسری یا خودترمیم کامل نامید.
