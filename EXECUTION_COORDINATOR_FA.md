# هماهنگ‌کننده اجرای امن سارا

این نسخه یک زیرساخت تعاونی برای مکث/ادامه گردش‌کار فراهم می‌کند. هر workflow باید پس از پایان هر عملیات اتمی (به‌ویژه پس از اتمام کامل نوشتن فایل) `safe_point(step, checkpoint)` را فراخوانی کند. درخواست مکث thread را وسط نوشتن یا فراخوانی ابزار قطع نمی‌کند؛ در نزدیک‌ترین safe point مکث می‌کند.

```python
from pathlib import Path
from sara.core.execution import ExecutionCoordinator
coordinator = ExecutionCoordinator(Path.home()/'.sara_ai_engine'/'execution.json')

def workflow(control):
    # انجام یک عملیات اتمی...
    control.safe_point('module A written', {'module': 'A', 'index': 1})
    # عملیات بعدی...

coordinator.start(workflow)
coordinator.request_pause()
if coordinator.wait_until_paused(timeout=30):
    # گفتگو/بررسی تغییر کاربر؛ سپس:
    coordinator.resume()
```

نکات: checkpoint با نوشتن موقت + fsync + replace ذخیره می‌شود. داده checkpoint باید JSON-serializable باشد و فقط وضعیت معتبر پس از پایان عملیات اتمی را توصیف کند. این API به‌تنهایی sandbox یا توقف اجباری برای workflowهایی که safe_point را فراخوانی نمی‌کنند ایجاد نمی‌کند. اتصال کامل به تمام agentها و transaction/rollback تغییر فایل، کار مرحله بعد است.

## اتصال به زنجیره عامل‌ها در 0.4.6
`Orchestrator.run(task, execution=control)` اکنون safe point را در مرز بین عامل‌ها فراخوانی می‌کند. نمونه:

```python
coordinator.start(lambda control: orchestrator.run(task, execution=control))
```

هر checkpoint شامل snapshot سریال‌پذیر Task و تعداد عامل‌های تکمیل‌شده است. اگر یک عامل در حال اجرای inference باشد، درخواست مکث تا پایان همان فراخوانی منتظر می‌ماند. این checkpoint امکان ادامهٔ workflow را در همان اجرای زنده فراهم می‌کند؛ بازیابی خودکار پس از بسته‌شدن برنامه هنوز نیازمند مرحلهٔ recovery integration است.

گزارش رویدادهای Orchestrator نیز فیلد `transparency` دارد: `what_done`, `what_remains`, `next_step`, `recommendation`, `evidence`, `limitations`, `confidence`. سطح `verified` بدون شواهد قابل ارجاع پذیرفته نمی‌شود.
