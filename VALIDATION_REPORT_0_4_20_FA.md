# گزارش اعتبارسنجی نسخه 0.4.20

- مبنا: سورس نسخه 0.4.19.
- تغییرات: بازیابی checkpoint در ExecutionCoordinator، مشاهده snapshot، DurableWorkflowRecovery و پشتیبانی از resume وضعیت working.
- تست واحد: 117 تست، همگی موفق.
- `python -m compileall -q sara tests`: موفق.
- تست‌های جدید: بازیابی task ID و checkpoint، رد checkpoint پایانی/خراب، طبقه‌بندی task قطع‌شده، ادامه task و جلوگیری از ادامه خودکار وضعیت منتظر انسان.
- تست ZIP: پس از بسته‌بندی بررسی شود.

## محدودیت‌ها
- UI startup و همهٔ مسیرهای اجرای ابزار هنوز به بازیابی متصل نشده‌اند.
- callback workflow باید checkpoint را تفسیر کند؛ بازیابی خودکار هر workflow دلخواه تضمین نیست.
- عملیات خارجی نامعلوم نیازمند reconciliation است؛ exactly-once تضمین نمی‌شود.
- اجرای GUI، میکروفون و مدل GGUF روی ویندوز مقصد تست نشده است.
