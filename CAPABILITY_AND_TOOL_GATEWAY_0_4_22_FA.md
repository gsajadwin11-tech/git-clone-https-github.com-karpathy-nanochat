# SARA AI ENGINE 0.4.22 — Capability Registry و Tool Execution Gateway

## تغییرات

- `CapabilityRegistry`: فهرست پایدار قابلیت‌ها با وضعیت‌های `planned / partial / implemented / tested / blocked`، نقاط اتصال، شواهد و محدودیت‌ها.
- baseline اولیه از قابلیت‌های موجود ساخته می‌شود؛ وضعیت‌ها عمداً محافظه‌کارانه‌اند. وجود یک ماژول به‌تنهایی به معنی اتصال کامل نیست.
- `ToolExecutionGateway`: اجرای فقط ابزارهای ثبت‌شده، بررسی capability، کنترل workspace از طریق `ToolGuard`، ثبت عملیات در `OperationLedger` و توقف برای approval در عملیات حساس.
- کلید عملیات باید پایدار باشد؛ استفاده دوباره از کلید با payload متفاوت رد می‌شود.
- اگر callback خطا بدهد، نتیجه `uncertain` ثبت می‌شود؛ چون ممکن است اثر جانبی قبل از خطا رخ داده باشد. تکرار خودکار انجام نمی‌شود.
- `MemoryStore` اکنون registry و gateway را در دسترس قرار می‌دهد.

## وضعیت اتصال

در این نسخه gateway به‌عنوان سرویس مرکزی در `MemoryStore` ساخته شده، اما ابزارهای موجود و تمام executorها هنوز به آن مهاجرت نکرده‌اند. بنابراین نمی‌توان گفت همهٔ عملیات برنامه تحت کنترل این gateway هستند. همچنین این gateway یک کنترل سطح برنامه است، نه sandbox سیستم‌عامل.

## محدودیت‌ها و قدم بعد

- اتصال Orchestrator و executorهای واقعی به gateway و capability declarations.
- اضافه‌کردن جزئیات قابلیت‌ها در UI و نمایش شواهد/محدودیت‌ها.
- طراحی runtime adapter پایدار برای اجرای Orchestrator داخل worker و checkpoint امن قابل بازیابی.
- تست GUI ویندوز در محیط دارای PyQt6؛ در محیط ساخت فعلی PyQt6 نصب نیست.
