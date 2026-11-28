# SARA AI ENGINE 0.4.56

## Release 0.4.56 — Sandbox fail-closed، پوشش دفتر و زمانبند گزارشها
- `sara/core/sandbox.py`: ارزیابی fail-closed؛ عملیات high/critical بدون probe تأییدشدهٔ OS رد میشود. Tool Gateway Sandbox نیست.
- `ActivityReporter.coverage()`: مناطق ثبتشده/ثبتنشدهٔ دفتر رویداد را صریحاً گزارش میدهد.
- `sara/core/report_scheduler.py`: زمانبند آفلاین daily/weekly/monthly با tick صریح، تنظیمات مالک و ثبت هر اجرا؛ تا آزمون مقصد عملیاتی معرفی نمیشود.
- جزئیات: `RELEASE_NOTES_0_4_56_FA.md`, `VALIDATION_REPORT_0_4_56_FA.md`.


## Release 0.4.55 — مسیر آموزش مبتنی بر مهارت
- `sara/core/curriculum.py`: پیشسنجش از پاسخهای واقعی، طراحی مسیر، تمرین، تلاش با هش واقعی و ارزیابی تسلط تنها پس از موفقیت در حداقل دو تمرین مستقل.
- قابلیت `skill_curriculum` با وضعیت `partial` ثبت شد؛ تسلط به مسائل جدید تعمیم نیافته است.
- جزئیات: `RELEASE_NOTES_0_4_55_FA.md`, `VALIDATION_REPORT_0_4_55_FA.md`.


## Release 0.4.54 — موتور بینایی محلی fail-closed
- `sara/core/vision.py`: adapter OCR محلی برای `vision_check`، جایگزین صادقانهٔ `unverified` هنگام نبودن موتور، و مقایسهٔ پیکسل تنها بهعنوان شاهد کمکی (نه اثبات عملکرد).
- قابلیت `local_vision_adapter` با وضعیت `unverified` ثبت شد چون موتور OCR در محیط ساخت نصب نیست.
- محدودیت مهم: اجرای واقعی Windows QA و تأیید دقت تشخیص روی Windows مقصد همچنان انجام نشده و نمیشود ادعا شود.
- جزئیات: `RELEASE_NOTES_0_4_54_FA.md`, `VALIDATION_REPORT_0_4_54_FA.md`.


## Release 0.4.53 — ورود اسناد مناقصه و تأیید موردی مالک
- `sara/workforce/tender_intake.py`: استخراج متن محلی (txt/PDF/docx/xlsx)با adapter و هش منبع؛ الزامات استخراجشده `unverified` و دارای محل خط میشوند؛ اسکن تصویری بدون موتور OCR رد میگردد و متنی جعل نمیشود.
- `OperationLedger.list_awaiting_approval()` و `reject()`: فهرست عملیات منتظر تأیید و رد صریح تکعملیاتی.
- پنل «تأیید عملیات» در MainWindow فقط برای صاحب اصلی احرازشده؛ نمایش اقدام، شناسه و هش و ثبت تصمیم با دامنهٔ تکعملیاتی.
- Capability Registry دو قابلیت تازهٔ `tender_document_intake` و `approval_ui` را با وضعیت صادقانهٔ `partial` اضافه میکند.
- جزئیات: `RELEASE_NOTES_0_4_53_FA.md`, `VALIDATION_REPORT_0_4_53_FA.md`.


## Release 0.4.52 — اتصال Command Center به رابط گرافیکی
- پنل فقطخواندنی «مرکز کنترل» به تبهای گفتگو در `MainWindow` اضافه شد؛ همان منبع دادهٔ `CommandCenter` را با دکمهٔ تازهسازی و تازهسازی هنگام انتخاب تب نمایش میدهد.
- هیچ اقدام خارجی از این پنل انجام نمیشود؛ تنها رویداد `command_center_refreshed` با منبع `persisted_local_data` ثبت میگردد.
- Capability Registry پنل را در `integration_points` و شواهد قرارداد UI ثبت میکند؛ وضعیت `partial` باقی میماند و اجرای GUI واقعی Windows تأیید نشده است.
- جزئیات: `RELEASE_NOTES_0_4_52_FA.md`, `VALIDATION_REPORT_0_4_52_FA.md`, `tests/test_command_center_ui_contract.py`.


## Release 0.4.51 — تکمیل قابلیتهای Missing قانون سارا
- گردشکار مناقصهٔ انتهابهانتهای محلی (`sara/workforce/tender.py`): الزامات، صلاحیت، برآورد با نرخ/تاریخ صریح، بستهٔ قابل بازبینی و ارسال کاملاً گیتدار با OperationLedger.
- گردشکار RFQ و تأمین (`sara/workforce/procurement.py`): تأمینکننده با وضعیت بررسی، پیشنهادها، مقایسهٔ وزندار قابل تکرار و اعطای نیازمند تأیید انسان.
- مرکز کنترل (`sara/core/command_center.py`): تجمیع فقطخواندنی دادههای واقعی محلی با اعلام صریح پوشش و برچسب تخمینی بودن اعداد.
- Capability Registry سه قابلیت را از `planned` به `partial` ارتقا داد؛ هیچیک `verified` نیست و هیچ ارسال یا تأیید خارجی خودکار وجود ندارد.
- جزئیات و شواهد: `SARA_ENGINEERING_WORKFLOWS_0_4_51_FA.md`, `RELEASE_NOTES_0_4_51_FA.md`, `VALIDATION_REPORT_0_4_51_FA.md`.


## Windows QA Scenario Engine
- موتور سناریوهای QA در `sara/core/windows_qa.py` اضافه شد.
- اجرای مرحله‌ای launch/click/type/press/hotkey/wait/screenshot و assertion فایل با گزارش JSON.
- ثبت SHA-256 برای شواهد screenshot؛ تصویر ثبت‌شده به‌تنهایی تأیید بصری محسوب نمی‌شود.
- اتصال checkpoint به `ExecutionCoordinator`، توقف پس از خطا، محدودسازی مسیرها به Workspace و الزام تأیید صریح برای اجرای برنامه.
- قرارداد `VisionAdapter` اضافه شده؛ تا وقتی backend واقعی متصل نباشد، نتیجه تحلیل تصویر `unverified` است.
- تست‌های این نسخه در محیط فعلی با adapterهای mock اجرا می‌شوند؛ تست GUI واقعی Windows هنوز لازم است.


## قانون سارا و ممیزی معماری
- مرجع اصلی محصول: `SARA_LAW_FA.md`
- ماتریس وضعیت قابلیت‌ها: `SARA_COMPLIANCE_MATRIX.md`
- معماری هدف: `SARA_ARCHITECTURE_TARGET_FA.md`
- ممیزی سورس مبنا: `SARA_AUDIT_0_4_45_FA.md`
- Capability Registry اکنون baseline قانون سارا را بدون بازنویسی وضعیت‌های سفارشی موجود تکمیل می‌کند.


این پروژه بر پایه مسیر PySide6 و سیاست وابستگی‌های بدون هزینه توسعه می‌یابد. لایه مشترک اعتبارسنجی ارتباطات خروجی HTTP/HTTPS محدودیت پورت و تعداد redirect را اعمال می‌کند. قابلیت‌های مدیریت پیوست‌ها و پیام‌ها حفظ شده‌اند؛ پیام‌های وابسته به درخواست ویرایش‌شده به‌جای حذف، به آرشیو تاریخچه منتقل می‌شوند و پیوست‌هایشان باقی می‌ماند. تاریخچهٔ کنارگذاشته‌شده از داخل Chat Viewer قابل مشاهده است. قابلیت‌های مدیریت پیوست‌ها شامل: افزودن فایل با انتخاب‌گر یا Drag & Drop، نمایش آیکون فایل با نام/پسوند در Hover، حذف پیوست پیش از ارسال، ویرایش درخواست ارسال‌شده و حذف پیوست/پیام با حفظ فایل اصلی کاربر.

- سیاست مجوزها و وابستگی‌های رایگان: `DEPENDENCY_POLICY_FA.md`
- مشخصات رابط و محدودیت‌ها: `CHAT_VIEWER_0_4_26_FA.md`
- یادداشت انتشار: `RELEASE_NOTES_0_4_27_FA.md`
- گزارش اعتبارسنجی: `VALIDATION_REPORT_0_4_27_FA.md`

## نصب و اجرا

```bash
pip install -r requirements.txt
python main.py
```

## آزمون‌ها

```bash
python -m unittest discover -s tests -v
python -m compileall -q sara tests main.py
```

## مرزهای مهم
- فایل‌های پیوست در پوشه مدیریت‌شده سارا کپی می‌شوند؛ حذف پیوست، فایل اصلی را حذف نمی‌کند.
- استخراج متن فقط برای فرمت‌های پیاده‌سازی‌شده فعال است.
- PySide6 GUI باید روی Windows مقصد آزمایش شود؛ محیط ساخت فعلی آزمون بصری GUI را انجام نداده است.

- ممیزی امنیت شبکه: `SECURITY_AUDIT_0_4_31_FA.md`
- یادداشت انتشار: `RELEASE_NOTES_0_4_31_FA.md`

- ممیزی امنیت شبکه: `SECURITY_AUDIT_0_4_32_FA.md`
- یادداشت انتشار: `RELEASE_NOTES_0_4_32_FA.md`
- گزارش اعتبارسنجی: `VALIDATION_REPORT_0_4_32_FA.md`

- یادداشت انتشار: `RELEASE_NOTES_0_4_33_FA.md`
- گزارش اعتبارسنجی: `VALIDATION_REPORT_0_4_33_FA.md`
- یادداشت انتشار: `RELEASE_NOTES_0_4_34_FA.md`
- گزارش اعتبارسنجی: `VALIDATION_REPORT_0_4_34_FA.md`

- یادداشت انتشار: `RELEASE_NOTES_0_4_35_FA.md`
- گزارش اعتبارسنجی: `VALIDATION_REPORT_0_4_35_FA.md`


نسخه 0.4.36: محیط Code دارای ویرایشگر تب‌دار فایل‌های متنی/کد، بازکردن فایل از Project Explorer، ذخیره اتمیک، تشخیص تغییر ذخیره‌نشده و پنل Output/Problems است. فایل‌های خارج از پروژه یا بزرگ‌تر از ۲ مگابایت در ویرایشگر باز نمی‌شوند.

- یادداشت انتشار: `RELEASE_NOTES_0_4_36_FA.md`
- گزارش اعتبارسنجی: `VALIDATION_REPORT_0_4_36_FA.md`


نسخه 0.4.37: ویرایشگر Code دارای شماره خطوط، برجسته‌سازی نحوی پایه آفلاین و نشانگر سطر جاری است. این قابلیت‌ها بدون وابستگی خارجی اضافه شده‌اند.

- یادداشت انتشار: `RELEASE_NOTES_0_4_37_FA.md`
- گزارش اعتبارسنجی: `VALIDATION_REPORT_0_4_37_FA.md`


نسخه 0.4.38: تکمیل خودکار واژه‌محور آفلاین و بررسی نحوی Python با `ast.parse` اضافه شده است؛ این بررسی کد را اجرا نمی‌کند.

نسخه 0.4.39: فرایند انتشار سخت‌گیرانه‌تر شده است؛ نسخه README با فایل VERSION همگام است، فایل‌های موقت پایتون از بسته حذف می‌شوند و سلامت آرشیو پس از ساخت بررسی می‌شود.

- یادداشت انتشار: `RELEASE_NOTES_0_4_39_FA.md`
- گزارش اعتبارسنجی: `VALIDATION_REPORT_0_4_39_FA.md`

- یادداشت انتشار: `RELEASE_NOTES_0_4_40_FA.md`
- گزارش اعتبارسنجی: `VALIDATION_REPORT_0_4_40_FA.md`
- ممیزی وابستگی‌ها: `DEPENDENCY_AUDIT_0_4_40_FA.md`


نسخه 0.4.41: چرخهٔ خاموش‌شدن برنامه ایمن‌تر شده است. با بستن پنجرهٔ اصلی یا خروج برنامه، تایمر فعالیت متوقف می‌شود، مکث/لغو تعاونی اجرای عامل‌ها درخواست می‌شود، اجرای جاری و workerهای پس‌زمینه پیش از بسته‌شدن پایگاه‌داده منتظر می‌مانند و منابع مشترک فقط یک‌بار بسته می‌شوند.

- یادداشت انتشار: `RELEASE_NOTES_0_4_41_FA.md`
- گزارش اعتبارسنجی: `VALIDATION_REPORT_0_4_41_FA.md`

نسخه 0.4.42: یکپارچگی نشست Chat و Code تقویت شد؛ سرویس گفتگوی مشترک هنگام فعال‌سازی پروژه، شناسه همان پروژه را دریافت می‌کند تا دانش تأییدشدهٔ پروژه‌ای در زمینه مکالمه قابل بازیابی باشد. آزمون‌های یکپارچگی جدید جداسازی مالک/مهمان و ماندگاری تاریخچه پس از راه‌اندازی مجدد را بررسی می‌کنند.

- یادداشت انتشار: `RELEASE_NOTES_0_4_42_FA.md`
- گزارش اعتبارسنجی: `VALIDATION_REPORT_0_4_42_FA.md`


نسخه 0.4.43: Runtime محلی پیش از بارگذاری، امضای فایل GGUF و تنظیمات Context/GPU/CPU را اعتبارسنجی می‌کند. مسیر فایل با `~` پشتیبانی می‌شود، خطاهای متغیرهای محیطی دقیق‌ترند و در شکست بارگذاری مدل جایگزین، Runtime سالم قبلی حفظ می‌شود.

نمونه تنظیمات PowerShell در Windows:

```powershell
$env:SARA_GGUF_MODEL = "D:\Models\model.gguf"
$env:SARA_N_CTX = "4096"
$env:SARA_N_GPU_LAYERS = "-1"
$env:SARA_N_THREADS = "8"
python main.py
```

`SARA_N_GPU_LAYERS=-1` درخواست offload کامل می‌دهد، اما تضمین‌کننده جا شدن مدل در VRAM نیست. برای آزمون CPU مقدار `0` را قرار بده.

- یادداشت انتشار: `RELEASE_NOTES_0_4_43_FA.md`
- گزارش اعتبارسنجی: `VALIDATION_REPORT_0_4_43_FA.md`


نسخه 0.4.44: اعتبارسنجی ساختاری سربرگ GGUF به Runtime و بانک مدل‌ها افزوده شد. نسخهٔ فرمت، تعداد Tensorها و تعداد Metadata بررسی می‌شوند؛ فایل ناقص یا دارای سربرگ نامعتبر پیش از بارگذاری یا ثبت در بانک مدل رد می‌شود.

- یادداشت انتشار: `RELEASE_NOTES_0_4_44_FA.md`
- گزارش اعتبارسنجی: `VALIDATION_REPORT_0_4_44_FA.md`


نسخه 0.4.45: گزارش تشخیصی آفلاین برای GPUهای NVIDIA، حافظه VRAM، نسخه درایور و قابلیت GPU offload در build نصب‌شدهٔ llama-cpp-python اضافه شد. برای اجرا در Windows یا Linux:

```powershell
python scripts/diagnose_local_runtime.py
```

گزارش صرفاً آمادگی قابل مشاهده را مشخص می‌کند و تضمین جا شدن مدل یا موفقیت inference نیست؛ این موارد به آزمون بارگذاری مدل واقعی نیاز دارند.

- یادداشت انتشار: `RELEASE_NOTES_0_4_45_FA.md`
- گزارش اعتبارسنجی: `VALIDATION_REPORT_0_4_45_FA.md`


نسخه 0.4.46: قانون سارا به‌عنوان مرجع اصلی الزامات اضافه شد؛ ماتریس انطباق، معماری هدف و گزارش ممیزی 0.4.45 ثبت شدند. Capability Registry اکنون baseline گسترده‌تری از قابلیت‌های محصول را seed می‌کند، وضعیت‌های قانون سارا (`missing`, `unverified`, `verified`) را می‌پذیرد و در بارگذاری‌های بعدی فقط قابلیت‌های baseline غایب را اضافه می‌کند؛ وضعیت و شواهد سفارشی موجود بازنویسی نمی‌شوند.

- قانون و ممیزی: `SARA_LAW_FA.md`, `SARA_COMPLIANCE_MATRIX.md`, `SARA_ARCHITECTURE_TARGET_FA.md`, `SARA_AUDIT_0_4_45_FA.md`
- یادداشت انتشار: `RELEASE_NOTES_0_4_46_FA.md`
- گزارش اعتبارسنجی: `VALIDATION_REPORT_0_4_46_FA.md`


## قانون سارا 1.1 — گزارش‌دهی و امنیت ویندوز
- مرجع الزام‌آور: `SARA_LAW_FA.md` (نسخه 1.1).
- گزارش‌دهی روزانه، هفتگی و ماهانه باید مبتنی بر رویدادهای واقعی، زمان ثبت‌شده و شواهد قابل ردیابی باشد؛ پوشش ناقص باید آشکارا اعلام شود.
- امنیت Windows بر حداقل دسترسی، محدودیت Workspace، منع عملیات سیستمی پیش‌فرض، تأیید موردی، اجرای ایزوله، backup/rollback و Audit استوار است.
- Tool Gateway یا callback تأیید به‌تنهایی Sandbox سیستم‌عامل محسوب نمی‌شود.
- وضعیت واقعی شکاف‌ها در `SARA_COMPLIANCE_MATRIX.md` و `ACTIVITY_TRANSPARENCY_0_4_48_FA.md` ثبت شده است.
- یادداشت انتشار: `RELEASE_NOTES_0_4_48_FA.md`؛ گزارش اعتبارسنجی: `VALIDATION_REPORT_0_4_48_FA.md`.


## Release 0.4.50 — قانون سارا 1.4 (مواد ۴۶ و ۴۷)

- مرجع الزامات به `SARA_LAW_FA.md` نسخهٔ ۱.۴ ارتقا یافت.
- هسته CAD برق: مدل داده با شناسه پایدار، توپولوژی اتصال (تشخیص تقاطع بدون گره)، قواعد ممیزی، شمارهگذاری با پیشنمایی و تأیید، Undo/Redo و ذخیره/بازگشایی اتمیک با هش و بکاپ منحصربهفرد.
- مهندسی جرثقیل: محاسبات مقدماتی با واحد و کنترل مستقل، بازرسی ایمن فایل در Workspace و طرح fail-closed برای اتصال به نرمافزار CAD.
- تمام قابلیتها با وضعیت صادقانه در Capability Registry ثبت شدند (`implemented`, `partial`, `designed`, `blocked`)؛ هیچکدام `verified` نیستند.
- جزئیات: `SARA_ELECTRICAL_CAD_0_4_50_FA.md`, `SARA_CRANE_CAD_0_4_50_FA.md`, `RELEASE_NOTES_0_4_50_FA.md`, `VALIDATION_REPORT_0_4_50_FA.md`.
- محدودیت مهم: ویرایشگر گرافیکی، تبادل DXF/DWG/PDF، اتصال API رسمی SolidWorks/Inventor/AutoCAD، FEA و تأیید مهندس مسئول وجود ندارند؛ این نسخه Prototype است.


## Release 0.4.49

سخت‌سازی WindowsLab: اجرای shell ممنوع، approval صریح، محدودیت Workspace و مسدودسازی ابزارهای سیستمی حساس. جزئیات: `WINDOWS_SECURITY_HARDENING_0_4_49_FA.md`.
