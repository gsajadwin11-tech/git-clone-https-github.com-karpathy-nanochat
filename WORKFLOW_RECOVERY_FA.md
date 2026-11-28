# بازیابی گردش‌کار پس از Crash — نسخه 0.4.20

## APIهای افزوده‌شده

### ExecutionCoordinator
- `read_persisted_snapshot()` آخرین checkpoint را فقط می‌خواند و چیزی را تغییر نمی‌دهد.
- `start_recovered(workflow)` checkpoint را اعتبارسنجی می‌کند، task ID و داده checkpoint را نگه می‌دارد و worker را با callback جدید راه می‌اندازد. callback باید با `coordinator.snapshot().checkpoint` نقطه ادامه را تعیین کند.
- checkpointهای خراب یا وضعیت‌های پایانی قابل بازیابی نیستند.

### DurableWorkflowRecovery

نمونه استفاده:

```python
from sara.core.orchestrator import Orchestrator
from sara.core.workflow_recovery import DurableWorkflowRecovery

engine = Orchestrator(store, runtime_adapter)
recovery = DurableWorkflowRecovery(engine)
items = recovery.inspect("project-name")
# پس از انتخاب صریح کاربر:
result = recovery.resume(task_id)
# عملیات خارجی نامعلوم:
pending = recovery.pending_external_operations()
```

`inspect(project)` taskهای ذخیره‌شده را طبقه‌بندی می‌کند:
- `manual_resume`: queued/running/retry_required/working
- `await_human`: waiting_for_user/awaiting_supervisor/awaiting_human_approval
- `none`: وضعیت پایانی
- `review`: وضعیت ناشناخته

`resume(task_id)` فقط وضعیت‌های قابل بازیابی را ادامه می‌دهد. وضعیت‌های منتظر انسان خودکار اجرا نمی‌شوند.

## قرارداد ایمنی

- Task در وضعیت `working` ممکن است عامل جاری را دوباره اجرا کند؛ در معماری فعلی این مرحله تولید پاسخ مدل است.
- هیچ side effect خارجی نباید صرفاً از روی وضعیت `working` تکرار شود.
- عملیات ledger با وضعیت `executing` یا `uncertain` باید با مقصد واقعی reconcile شوند.
- اگر workflow از checkpoint استفاده کند، داده آن باید پس از هر مرز اتمیک کافی ذخیره شود.
- این API هنوز به راه‌اندازی خودکار UI و تمام executorهای ابزار متصل نشده است.
