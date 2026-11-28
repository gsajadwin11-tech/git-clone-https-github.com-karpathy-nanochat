# تغییرات نسخه 0.4.20 — Durable Workflow Recovery

- `ExecutionCoordinator.start_recovered(workflow)`: بازیابی آخرین checkpoint ذخیره‌شده، حفظ task ID و شروع مجدد صریح worker.
- `ExecutionCoordinator.read_persisted_snapshot()`: خواندن snapshot بدون شروع مجدد.
- اعتبارسنجی ساختار checkpoint و رد فایل خراب، شناسه خالی و وضعیت پایانی.
- `DurableWorkflowRecovery`: دسته‌بندی taskهای قابل ادامه، منتظر تأیید انسانی و وضعیت‌های ناشناخته.
- `Orchestrator.resume()` اکنون task با وضعیت `working` را نیز می‌پذیرد تا عامل قطع‌شده از همان مرحله دوباره اجرا شود.
- سه تست جدید برای بازیابی checkpoint و task، و جلوگیری از ادامه خودکار وضعیت‌های منتظر انسان.

## محدودیت‌های صریح
- این نسخه زیرساخت/API بازیابی را می‌دهد؛ startup خودکار UI هنوز به آن وصل نشده است.
- callback باید checkpoint را به workflow واقعی نگاشت کند؛ `ExecutionCoordinator` نمی‌تواند منطق workflow را از JSON حدس بزند.
- تکرار `working` ممکن است تولید مدل را دوباره انجام دهد؛ برای side effect خارجی مجاز نیست.
- عملیات خارجی `executing/uncertain` باید با مقصد تطبیق داده شوند و قبل از retry از `OperationLedger` reconcile شوند.
- exactly-once در سرویس خارجی تضمین نمی‌شود.
