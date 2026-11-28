# معماری هدف SARA AI ENGINE بر اساس قانون سارا

## لایه‌ها

1. **SARA Core** — هویت، شخصیت، حافظه، مکالمه، استدلال و برنامه‌ریزی مستقل از مدل.
2. **Supervisor & Orchestrator** — تحلیل درخواست، شکستن کار، زمان‌بندی عامل‌ها، کنترل کیفیت و بازیابی.
3. **Capability & Skill Registry** — قرارداد قابلیت، نسخه، وابستگی، مجوز، معیار پذیرش و شواهد.
4. **Agent Runtime** — اجرای Agentهای کدنویسی، QA، پروژه، CRM، وب، مناقصه، خرید، مهندسی، تحقیق، اسناد و صوت.
5. **Teacher & Learning System** — برنامه درسی، منابع رایگان، تمرین، آزمون، ارزیابی مهارت و دانش تأییدشده.
6. **Business Workspace** — Project, CRM/Sales, Website Monitor, Opportunity, Tender, RFQ/Procurement, Engineering, Admin.
7. **Tool Gateway** — فایل، پایگاه داده، وب، اجرای کد، تعامل گرافیکی و اتصال‌های خارجی با سیاست و مجوز.
8. **Windows QA & Vision** — سناریوهای UI، اجرا، کنترل ورودی، screenshot، تحلیل تصویر، مقایسه بصری و گزارش شواهد.
9. **Voice** — STT، TTS، مدیریت مکالمه زنده و Speaker Recognition اختیاری.
10. **Model & Hardware Abstraction** — provider/runtime قابل تعویض، تشخیص منابع، برنامه‌ریز مدل و benchmark.
11. **Trust & Reliability** — Owner/Guest access، approval، sandbox، audit، idempotency، checkpoint و recovery.
12. **User Experience** — Chat، Detached Chat، پیوست، Activity Report و Command Center.

## وابستگی‌های کلیدی

- UI فقط از طریق سرویس‌های کاربردی با Core و Workspace ارتباط می‌گیرد.
- Agentها فقط از Tool Gateway برای ابزارهای دارای مجوز استفاده می‌کنند.
- Supervisor خروجی Agentها را با قرارداد و Evidence بررسی می‌کند.
- Teacher دانش جدید را مستقیم به سیاست یا کد اصلی اعمال نمی‌کند؛ خروجی ابتدا pending و سپس validate/approve می‌شود.
- Windows QA نتیجه اجرا را به Evidence Store و Capability Registry گزارش می‌کند.
- Model Gateway تنها مسیر دسترسی شناختی به مدل‌هاست؛ حافظه و هویت در Core باقی می‌مانند.
- Business workflows از داده‌های پایدار و شناسه‌های یکتا استفاده می‌کنند.
- Approval Engine قبل از اقدامات حساس کنترل می‌کند؛ Audit همه تصمیم‌ها و نتایج را نگه می‌دارد.

## مسیر اجرای درخواست

User → Conversation/Core → Intent & Requirements → Supervisor → Plan/Skills → Agents → Tool Gateway → Evidence & QA → Human Approval (when required) → Commit/Delivery → Memory & Learning Review.

## اصول طراحی

- ماژولار و قراردادمحور؛ عدم coupling به مدل یا GPU خاص.
- Local-first و بدون API پولی اجباری.
- هر قابلیت دارای وضعیت، تست، evidence و limitation.
- اجرای طولانی غیرهمزمان و قابل pause/checkpoint.
- عملیات حساس قابل تکرار امن یا دارای idempotency key.
- داده‌های مالک/مهمان و پروژه‌ها جدا و مجوزمحور.
