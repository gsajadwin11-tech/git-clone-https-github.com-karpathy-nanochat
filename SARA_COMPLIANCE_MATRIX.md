# ماتریس انطباق قانون سارا با سورس 0.4.56

تاریخ ممیزی: 2026-11-28  
مبنای ممیزی: سورس 0.4.56؛ قانون سارا 1.4 مرجع الزامات است.
تعریف وضعیت: `Implemented` یعنی مسیر کد قابل استفاده وجود دارد؛ `Partial` یعنی بخشی از نیاز پیاده‌سازی شده؛ `Missing` یعنی پیاده‌سازی معناداری یافت نشد؛ `Unverified` یعنی شواهد محیط مقصد/عملکرد واقعی کافی نیست. این برچسب‌ها معادل `Verified` نهایی نیستند.

| حوزه قانون سارا | وضعیت 0.4.48 | شواهد سورس/تست | شکاف مهم |
|---|---|---|---|
| هویت، Persona و حافظه | Partial | `persona.py`, `knowledge_bank.py`, `owner_access.py`; `test_persona.py`, `test_owner_access.py`, `test_chat_workspace_integration.py` | کنترل‌های امنیتی و حافظه جامع شرکت/مالک نیازمند تکمیل و ممیزی بیشتر |
| گفت‌وگو و Chat Workspace | Partial | `chat.py`, `main_window.py`, `test_chat.py`, `test_chat_attachments.py` | تجربه چت کامل و همه جریان‌های محصول هنوز یکپارچه نیست |
| برنامه‌نویسی و ویرایش پروژه | Partial | `project_editing.py`, Code editor در `main_window.py`; `test_project_editing.py`, `test_code_editor_ui_contract.py` | چرخه توسعه مستقل و اجرای کامل پروژه‌ها با QA خودکار هنوز محدود است |
| Multi-Agent و Orchestration | Partial | `agents.py`, `orchestrator.py`, `agent_workflow_service.py`; `test_agent_workflow_service.py`, `test_core_engine.py` | Agentها و ابزارهای تخصصی همه حوزه‌ها به یک گردش‌کار کامل متصل نیستند؛ مدل واقعی مقصد تست نشده |
| تست واقعی ویندوز | Partial | `windows_lab.py`, `windows_qa.py`؛ سناریوهای مرحله‌ای، کنترل پایه GUI، screenshot hash، assertion فایل، گزارش JSON و checkpoint | تست‌های فعلی mock هستند؛ اجرای GUI روی Windows مقصد و اتصال کامل به Tool Gateway/UI تأیید نشده |
| بینایی ماشین و تحلیل اسکرین‌شات | Partial | قرارداد `VisionAdapter` و `vision_check` در `windows_qa.py` | backend واقعی vision/OCR، مقایسه بصری و ارزیابی روی تصاویر واقعی هنوز وجود ندارد؛ بدون backend نتیجه unverified است |
| صوت STT/TTS و مکالمه زنده | Partial | `voice.py`, `main_window.py`; `test_voice.py` | نیازمند مدل‌ها و وابستگی‌های محلی؛ کیفیت فارسی و اجرای واقعی روی Windows مقصد تأیید نشده |
| تشخیص/تفکیک گوینده | Partial | `voice_intelligence.py`; `test_voice_intelligence.py` | embedding backend محلی اختیاری و نیازمند پیکربندی؛ هویت صوتی روش احراز هویت نیست |
| معلم و آکادمی | Partial | `academy.py`, `training_manager.py`; `test_academy.py`, `test_training_manager.py` | درخواست معلم عمدتاً فایل قابل انتقال/ورود درس است؛ مربی خودکار، برنامه آموزشی، تمرین و آزمون جامع متصل نیست |
| مسیر آموزش مبتنی بر مهارت | Partial (0.4.55) | `sara/core/curriculum.py`; `tests/test_curriculum.py`; Capability Registry `skill_curriculum` | معلم انسانی/مدل واقعی متصل نیست؛ تعمیم تسلط به مسائل جدید اثبات نشده است |
| مدیریت پروژه | Partial | `project_manager.py`, `project_planner.py`, `workforce/service.py`; `test_project_manager.py`, `test_workforce.py` | کنترل پروژه سطح سازمانی، زمان‌بندی، منابع، هزینه و داشبورد کامل نیست |
| CRM و فروش | Partial | `SaraWorkforce` و مدل `SalesLead`; `test_workforce.py` | CRM محدود به سرنخ و قیف پایه؛ ارتباطات، فعالیت‌ها، مشتری کامل، quote workflow و داشبورد ناقص |
| پایش سایت | Partial | `SaraWorkforce.check_site`; `test_workforce.py` | health check دستی؛ پایش تغییر محتوا، زمان‌بندی، هشدار و مدیریت گسترده سایت‌ها ناقص |
| Opportunity Hunter | Partial | `workforce/opportunities.py`, `OPPORTUNITY_HUNTER_FA.md`; `test_opportunity_hunter.py` | خزنده محدود هم‌دامنه و keyword matching؛ Scheduler/Notification و تحلیل معنایی متصل نیست |
| Tender End-to-End | Partial (0.4.51) | `sara/workforce/tender.py`; `tests/test_tender_workflow.py`; Capability Registry `tender_management` | استخراج خودکار اسناد/OCR، ارسال خارجی، انطباق استانداردی و تأیید مالی انسان وجود ندارند |
| ورود اسناد مناقصه (OCR) | Partial (0.4.53) | `sara/workforce/tender_intake.py`; `tests/test_tender_intake.py`; Capability Registry `tender_document_intake` | موتور OCR محلی نصب نیست؛ چیدمان/جداول حفظ نمیشوند و الزامات تا بازبینی انسان unverifiedاند |
| رابط تأیید مالک | Partial (0.4.53) | `OperationLedger.list_awaiting_approval/reject`; `MainWindow` approval panel; `tests/test_approval_ui_contract.py` | اجرای بصری GUI روی Windows مقصد تأیید نشده؛ تأیید به عملیات دیگری تعمیم نمیشابد |
| RFQ و Procurement | Partial (0.4.51) | `sara/workforce/procurement.py`; `tests/test_procurement.py`; Capability Registry `rfq_procurement` | ارسال واقعی RFQ، کاتالوگ معتبر، سفارش خرید/پرداخت و تصمیم نهایی انسان وجود ندارند |
| مدیریت اسناد | Partial | `files.py`, `chat_attachments.py`; تست‌های پیوست و فایل | چرخه اسناد شرکت، OCR/استخراج کامل، نسخه‌بندی و گردش تأیید جامع نیست |
| مهندسی | Partial | `engineering.py`; آزمون‌های محدود مرتبط | دامنه محاسبات و اعتبارسنجی استانداردها محدود؛ ابزارهای مهندسی تخصصی کامل نیستند |
| CAD برق (ماده ۴۶) | Partial / Prototype | `sara/cad/electrical.py`, `sara/cad/service.py`; تست‌های `test_electrical_cad.py`, `test_cad_workspace.py`; Capability Registry | ویرایشگر گرافیکی، تبادل DXF/DWG/PDF، PLC/کابل کامل، انطباق استانداردی و سازگاری EPLAN وجود ندارد |
| مکانیک جرثقیل و CAD/CAE (ماده ۴۷) | Partial / Prototype | `sara/cad/crane.py`, `cad_io.py`, `cad_connector.py`; تست‌های `test_crane_engineering.py`, `test_cad_io.py` | خستگی/FEA کامل، خواندن هندسه واقعی، اتصال API رسمی به SolidWorks/Inventor/AutoCAD و امضای مهندس وجود ندارد |
| پژوهش وب | Partial | `research.py`, `safe_http.py`; `test_web_research_security.py`, `test_safe_http.py` | تحقیق امن پایه؛ جست‌وجوی جامع، رتبه‌بندی اعتبار و یادگیری مستندات به گردش‌کار کامل نیاز دارد |
| مدل و Runtime محلی | Partial | `runtime.py`, `model_management.py`, `intelligence_gateway.py`; runtime tests | Runtime محلی و Gateway وجود دارد؛ inference واقعی و عملکرد مدل روی دستگاه مقصد تأیید نشده |
| استقلال سخت‌افزاری | Partial | `hardware.py`, `model_management.py`; `test_autonomy_foundation.py`, `test_windows_runtime_diagnostics.py` | تشخیص NVIDIA متمرکزتر از پوشش عمومی CPU/GPU؛ Multi-GPU و benchmark واقعی نیازمند توسعه |
| امنیت ویندوز و تأیید انسانی | Partial | `policy_engine.py`, `tool_gateway.py`, `owner_access.py`, `operation_ledger.py`, `windows_qa.py`; اجرای QA به Workspace محدود و launch نیازمند callback تأیید است | Sandbox واقعی OS، محدودسازی ACL/Job Objects، approval UI یکپارچه، backup/rollback عمومی و پوشش کامل همه ابزارها هنوز تأیید نشده؛ Tool Gateway به‌تنهایی Sandbox نیست |
| گزارش‌دهی روزانه/هفتگی/ماهانه | Partial | `activity_report.py`, `store.py`, `main_window.py`; گزارش‌های سه بازه از دفتر SQLite و با شناسه رویداد تولید می‌شوند | همه زیرسامانه‌ها/فایل‌ها/مدت زمان/تغییرات هنوز پوشش کامل و tamper-evident ندارند؛ زمان‌بندی خودکار دوره‌ای و پوشش ۱۰۰٪ تأیید نشده است |
| بازیابی و Audit | Partial | `recovery.py`, `recovery_coordinator.py`, `workflow_recovery.py`, `operation_ledger.py`; تست‌های مربوط | بازیابی برخی جریان‌ها موجود؛ همه workflowهای شرکتی و UI بازیابی یکپارچه نیستند |
| موتور بینایی محلی | Unverified (0.4.54) | `sara/core/vision.py`; `tests/test_local_vision.py`; Capability Registry `local_vision_adapter` | موتور OCR نصب نیست؛ اجرای GUI و دقت تشخیص روی Windows مقصد آزمون نشدهاند |
| Sandbox سطح OS | Partial (0.4.56) | `sara/core/sandbox.py`; `tests/test_sandbox_gate.py`; Capability Registry `sandbox_gate` | Sandbox واقعی Windows، Job Objects و ACL تأیید نشدهاند؛ فقط دروازه fail-closed وجود دارد |
| پوشش دفتر فعالیت | Partial (0.4.56) | `ActivityReporter.coverage()`; `tests/test_activity_coverage.py` | پوشش ۱۰۰٪ زیرسامانهها تأیید نشده؛ مناطق ثبتنشده صریحاً اعلام میشوند |
| زمانبند گزارشها | Partial (0.4.56) | `sara/core/report_scheduler.py`; `tests/test_report_scheduler.py` | بدون enable مالک اجرا نمیشود؛ آزمون عملیاتی Windows مقصد نشده |
| Command Center | Partial (0.4.52) | `sara/core/command_center.py`; `tests/test_command_center.py`; `tests/test_command_center_ui_contract.py`; `MainWindow` panel | رابط گرافیکی فقطخواندنی متصل است؛ اجرای بصری GUI روی Windows مقصد، سامانههای بیرونی و اقدامات خارجی تأیید نشدهاند |
| سخت‌افزار/مدل قابل تعویض | Partial | Gateway و Runtime manager | abstraction اولیه هست؛ پوشش کامل backendها و سنجش عملی لازم است |

## تغییر قانون در 0.4.48
- قانون سارا به نسخه 1.1 ارتقا یافت و الزامات گزارش‌دهی روزانه/هفتگی/ماهانه و امنیت Windows به‌صورت مواد مستقل و دروازه‌های اجباری افزوده شدند.
- این نسخه تغییر مستندات/سیاست است؛ پیاده‌سازی کامل OS sandbox، پوشش جامع Activity Ledger، گزارش زمان‌بندی‌شده و rollback عمومی در این انتشار انجام نشده است.

## نتایج اعتبارسنجی پایه

- آزمون واحد: `python -W error::ResourceWarning -m unittest discover -s tests -q` — **311 تست موفق، 0 ناموفق** در محیط ساخت فعلی (0.4.56).
- تست کامپایل: `python -m compileall -q sara tests main.py scripts` — موفق.
- این تست‌ها عمدتاً unit/integration و در موارد سخت‌افزار mock هستند؛ اثبات اجرای واقعی Windows GUI، GPU واقعی، مدل واقعی یا کیفیت گفتار فارسی نیستند.
- README نسخه 0.4.45 نیز تصریح می‌کند آزمون بصری GUI روی Windows مقصد در محیط ساخت انجام نشده است.

## اولویت شکاف‌ها

1. اتصال Windows QA Scenario Runner به Tool Gateway و Approval UI؛ سپس backend واقعی Vision/OCR و اجرای آزمون روی Windows مقصد.
2. اتصال Teacher/Academy به چرخه آموزشی واقعی: curriculum، تمرین، آزمون، سنجش مهارت و بانک دانش تأییدشده.
3. تکمیل Capability Registry و وصل کردن وضعیت واقعی هر قابلیت به UI/گزارش.
4. تکمیل CRM/Project و اتصال گردشکار Tender/RFQ تکمیلشدهٔ 0.4.51 به منابع واقعی و رابط تأیید مالک.
5. تکمیل انطباق Command Center متصلشدهٔ 0.4.52 با آزمون GUI واقعی Windows مقصد و اتصال سامانههای بیرونی.

این ماتریس یک ممیزی ساختاری به‌روز است؛ برای هر وضعیت باید در توسعه‌های بعدی معیار پذیرش و تست اختصاصی اضافه شود.


## تغییرات ممیزی 0.4.50 — قانون سارا 1.4
- مرجع الزامات به قانون سارا 1.4 ارتقا یافت (مواد ۴۶ و ۴۷ و پیوستهای تکمیلی).
- هسته داده CAD برق، توپولوژی اتصال، قواعد/گزارشها و سرویس متصل به Capability Registry و Activity Log پیادهسازی شدند: `electrical_cad_core` و `electrical_topology_engine` در وضعیت `implemented`، `electrical_rules_reporting` در `partial`، `electrical_cad_editor` در `designed` و `electrical_file_exchange` در `blocked` ثبت شدند.
- محاسبات مقدماتی جرثقیل، بازرسی ایمن فایل و طرح اتصال fail-closed اضافه شدند: `crane_engineering_calculations`, `crane_cad_file_reading` و `image_to_cad` در وضعیت `partial` و `crane_cad_application_link` در وضعیت `blocked` ثبت شدند.
- وضعیتها برچسب محصول `Prototype/Partial` را حفظ میکنند؛ هیچیک از قابلیتهای جدید `verified` نیستند و هیچ انطباق استانداردی، تبادل فایل واقعی، اتصال API رسمی یا تأیید مهندسی ادعا نمیشود.
- جزئیات: `SARA_ELECTRICAL_CAD_0_4_50_FA.md` و `SARA_CRANE_CAD_0_4_50_FA.md`.


## تغییرات ممیزی 0.4.56 — Sandbox، پوشش و زمانبند
- SandboxGate عملیات high/critical را بدون probe تأییدشده رد میکند؛ Tool Gateway Sandbox محسوب نمیشود.
- پوشش دفتر فعالیت صریحاً مناطق ثبتشده و ثبتنشده را گزارش میدهد.
- زمانبند آفلاین daily/weekly/monthly با tick صریح و ثبت هر اجرا اضافه شد؛ تا آزمون مقصد عملیاتی معرفی نمیشود.
- 311 تست موفق؛ جزئیات: `VALIDATION_REPORT_0_4_56_FA.md`.

## تغییرات ممیزی 0.4.55 — curriculum و آزمون مهارت
- پیشسنجش فقط از پاسخهای ثبتشده، مسیر آموزشی مبتنی بر درسها، تمرین و تلاش با هش واقعی.
- تسلط تنها با موفقیت در حداقل دو تمرین مستقل؛ تکرار تمرین واحد حساب نمیشود.
- قابلیت `skill_curriculum` با وضعیت `partial` ثبت شد.
- 299 تست موفق؛ جزئیات: `VALIDATION_REPORT_0_4_55_FA.md`.

## تغییرات ممیزی 0.4.54 — موتور بینایی محلی fail-closed
- `LocalVisionAdapter` تطابق متن OCR را با هش تصویر و متن ثبت میکند و در نبود موتور وضعیت `unverified` میدهد.
- `compare_screenshots` تنها شاهد کمکی است و صریحاً اعلام میکند تفاوت پیکسل اثبات عملکرد نیست.
- قابلیت `local_vision_adapter` با وضعیت `unverified` ثبت شد؛ Windows QA و دقت تشخیص مقصد تأیید نشدند.
- 294 تست موفق؛ جزئیات: `VALIDATION_REPORT_0_4_54_FA.md`.

## تغییرات ممیزی 0.4.53 — اسناد مناقصه و تأیید مالک
- زنجیرهٔ adapter استخراج متن با هش منبع، محل خط و برچسب `unverified`؛ اسکن تصویری بدون OCR صریحاً `unavailable` و بدون جعل متن.
- دفتر عملیات فهرست تأییدها و رد صریح تکعملیاتی را پشتیبانی میکند؛ پنلMainWindow فقط برای صاحب اصلی احرازشده قابل استفاده است.
- قابلیتهای `tender_document_intake` و `approval_ui` با وضعیت `partial` ثبت شدند.
- 288 تست موفق؛ جزئیات: `VALIDATION_REPORT_0_4_53_FA.md`.

## تغییرات ممیزی 0.4.52 — رابط Command Center
- پنل فقطخواندنی «مرکز کنترل» به تبهای MainWindow متصل شد؛ منبع آن همان `CommandCenter.build/render_fa` است و هیچ اقدام خارجی انجام نمیدهد.
- تازهسازی با امضای بدون `generated_at` جلوگیری از تازهسازی بیهوده میکند و رویداد `command_center_refreshed` تنها با درخواست صریح ثبت میشود.
- Capability Registry با مهاجرت مرحلهای دوم شواهد قرارداد UI و نقطهٔ اتصال MainWindow را ثبت میکند؛ وضعیت `partial` باقی میماند.
- 279 تست موفق؛ جزئیات: `VALIDATION_REPORT_0_4_52_FA.md`.

## تغییرات ممیزی 0.4.51 — تکمیل قابلیتهای Missing
- `tender_management`، `rfq_procurement` و `command_center` از `planned`/`Missing` به `partial` ارتقا یافتند؛ وضعیتها برچسبPrototype را حفظ میکنند و هیچیک `verified` نیستند.
- مناقصه: گردشکار محلی با الزامات، صلاحیت، برآورد با نرخ/تاریخ صریح، بسته با هش و ارسال گیتدار (`OperationLedger`). عدم تأیید منجر به `PermissionError` میشود و نتیجهٔ `uncertain` مناقصه را `submitted` نمیکند.
- تأمین: تأمینکننده تا زمان ثبت شاهد `unverified` است؛ مقایسه weights دقیقاً ۱ و هش قابل تکرار؛ اعطا قبل از تأیید تأمینکننده و انسان مسدود است.
- مرکز کنترل: تجمیع فقطخواندنی نه منبع واقعی با زمان، منبع، برچسب `estimated` و فهرست سامانههای متصلنشده؛ جدول غایب `unavailable` گزارش میشود.
- مهاجرت Capability Registry فقط رکوردهای دستنخوردهٔ `planned` را ارتقا میدهد و وضعیت/شواهد سفارشی مالک را بازنویسی نمیکند.
- ۲۷۵ تست موفق، ۰ ناموفق؛ جزئیات: `SARA_ENGINEERING_WORKFLOWS_0_4_51_FA.md` و `VALIDATION_REPORT_0_4_51_FA.md`.

## تغییرات ممیزی 0.4.49
- WindowsLab سخت‌سازی شد؛ شش تست امنیتی جدید اضافه شدند.
- وضعیت Windows QA و امنیت همچنان `partial` است: تست‌ها در محیط توسعه/mock هستند و اجرای Windows 11 مقصد و OS sandbox هنوز اثبات نشده‌اند.
- گزارش‌های روزانه/هفتگی/ماهانه همچنان از رویدادهای ثبت‌شده ساخته می‌شوند؛ پوشش کامل instrumentation و زمان‌بندی خودکار هنوز نیازمند پیاده‌سازی است.
