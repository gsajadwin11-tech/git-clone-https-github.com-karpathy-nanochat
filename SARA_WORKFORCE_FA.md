# فضای کاری یکپارچه SARA — نسخه 0.4.16

این نسخه یک لایه سرویس اولیه برای سه حوزه اضافه می‌کند:

- **کنترل پروژه:** ثبت وظایف، مسئول، موعد، اولویت و وضعیت؛ فیلتر و مرتب‌سازی وظایف.
- **فروش:** ثبت سرنخ مشتری، ارزش تخمینی، منبع، مرحله قیف فروش و اقدام بعدی.
- **پایش سایت:** بررسی دستی HTTP/HTTPS با timeout محدود، ثبت وضعیت/کد HTTP/زمان پاسخ و تاریخچه.
- **کنترل اقدام خارجی:** ارسال پیش‌فاکتور/ایمیل، انتشار محتوا و تغییر CRM خارجی فقط به‌صورت درخواست تأیید؛ این نسخه هیچ ایمیل یا پیشنهاد قیمتی را خودکار ارسال نمی‌کند.

## مرزهای این نسخه

این یک لایه سرویس و ذخیره‌سازی است، نه هنوز داشبورد کامل گرافیکی و نه سامانه زمان‌بندی‌شدهٔ پایش. برای پایش دوره‌ای باید scheduler، سیاست نگهداری داده، هشدار و مدیریت credential با مجوزهای محدود اضافه شود. پایش فعلی فقط با فراخوانی `check_site(url)` اجرا می‌شود و درخواست GET می‌فرستد؛ URLهای دارای credential رد می‌شوند. اجرای آن روی سایت‌های خصوصی/داخلی باید فقط با مجوز مالک سایت انجام شود.

## نمونه استفاده

```python
from sara.core.store import MemoryStore
store = MemoryStore()
wf = store.workforce

# Project control
task = wf.add_task("Crane-01", "تکمیل نقشه برق", owner="تیم برق", priority="high")
wf.update_task(task.task_id, status="in_progress")

# Sales CRM
lead = wf.add_lead("شرکت نمونه", source="website", estimated_value=250000000, currency="IRR")
wf.update_lead(lead.lead_id, stage="proposal", next_action="پیگیری پیش‌فاکتور")

# Manual website health check
result = wf.check_site("https://example.com")

# External action is queued until owner approval
approval_id = wf.request_external_action("send_quote", {"lead_id": lead.lead_id, "quote_ref": "Q-001"})
```

## آزمون

`python -m unittest discover -s tests -v`
`python -m compileall -q sara tests`
