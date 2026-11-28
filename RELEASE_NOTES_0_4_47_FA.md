# یادداشت انتشار SARA AI ENGINE 0.4.47

## Windows QA Scenario Engine
- ماژول `sara/core/windows_qa.py` برای اجرای سناریوهای QA مرحله‌ای اضافه شد.
- اقدامات مجاز شامل اجرای برنامه با آرایه آرگومان (بدون shell string)، کلیک، تایپ، کلید، میانبر، انتظار، screenshot و assertion فایل هستند.
- اجرای برنامه نیازمند callback تأیید صریح است؛ مسیرهای سناریو به Workspace محدود می‌شوند.
- سناریو در هر مرحله می‌تواند با `ExecutionCoordinator.safe_point` checkpoint ثبت کند و پس از اولین شکست متوقف می‌شود.
- screenshotها با SHA-256 و جزئیات زمان/مرحله ثبت می‌شوند؛ وضعیت `verified` به screenshot صرف داده نمی‌شود.
- قرارداد `VisionAdapter` برای اتصال موتور بینایی فراهم شد. در نبود backend، مرحله بصری `unverified` گزارش می‌شود.
- Capability Registry وضعیت Windows QA و Visual QA را از `planned` به `partial` ارتقا می‌دهد و محدودیت‌های باقی‌مانده را ثبت می‌کند.

## محدودیت‌های صریح
- این نسخه موتور بینایی واقعی یا مدل OCR/vision را عرضه نمی‌کند.
- تست‌های فعلی با mock adapter در محیط توسعه هستند و اجرای GUI واقعی Windows را اثبات نمی‌کنند.
- اتصال کامل به UI اصلی، Tool Gateway/Approval UI و چرخه خودکار تشخیص-اصلاح-بازآزمایی هنوز باقی است.

