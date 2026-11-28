# موتور سناریوهای Windows QA — نسخه 0.4.47

## هدف
این ماژول چارچوب اجرای تکرارپذیر سناریوهای آزمون دسکتاپ را فراهم می‌کند. اجرای واقعی GUI فقط روی Windows انجام می‌شود. تست‌های mock در سیستم‌عامل دیگر صرفاً منطق هماهنگ‌سازی را بررسی می‌کنند و هرگز به‌عنوان تست واقعی ویندوز گزارش نمی‌شوند.

## اقدامات پشتیبانی‌شده
- `launch`: اجرای برنامه با آرایه آرگومان‌ها، بدون shell string و فقط پس از تأیید callback.
- `click`, `type_text`, `press`, `hotkey`: کنترل پایه GUI از طریق `UIActionAdapter`؛ پیاده‌سازی PyAutoGUI اختیاری است.
- `wait`: مکث محدود بین مراحل.
- `screenshot`: گرفتن تصویر و ثبت SHA-256، زمان و شناسه مرحله.
- `assert_file_exists`, `assert_file_contains`: assertionهای فایل.
- `vision_check`: ارسال تصویر و انتظار متنی به `VisionAdapter`؛ بدون adapter نتیجه `unverified` است.

## مرزهای امنیتی
- مسیرهای کاری، فایل‌های assertion و تصاویر باید داخل Workspace باشند.
- پوشه گزارش و شواهد نیز باید داخل Workspace قرار بگیرند.
- اجرای برنامه نیازمند تأیید صریح callback است؛ در صورت نبود callback یا رد تأیید، اجرا انجام نمی‌شود.
- فرمان اجرای برنامه باید به‌صورت فهرست آرگومان باشد؛ رشته shell پذیرفته نمی‌شود.
- تعداد مراحل حداکثر ۲۰۰، زمان انتظار حداکثر ۶۰ ثانیه و timeout اجرای برنامه حداکثر ۶۰۰ ثانیه است.
- با شکست یک مرحله، سناریو متوقف می‌شود.
- اگر `ExecutionCoordinator` داده شود، قبل از هر مرحله `safe_point` فراخوانی می‌شود.
- screenshot صرفاً مدرک capture است و به‌تنهایی صحت بصری UI را ثابت نمی‌کند.

## نمونه استفاده

```python
from pathlib import Path
from sara.core.windows_lab import WindowsLab
from sara.core.windows_qa import WindowsQAScenarioRunner, PyAutoGUIAdapter

workspace = Path(r"C:\SARA\workspace")
runner = WindowsQAScenarioRunner(
    windows_lab=WindowsLab(),
    ui=PyAutoGUIAdapter(),
    evidence_dir=workspace / "qa_evidence",
    report_dir=workspace / "qa_reports",
    workspace_root=workspace,
    approval_callback=lambda request: owner_approved_this_launch(request),
)

scenario = {
    "scenario_id": "desktop_smoke_001",
    "steps": [
        {"id": "open_app", "action": "launch",
         "command": [r"C:\SARA\SARA.exe"], "cwd": str(workspace)},
        {"id": "settle", "action": "wait", "seconds": 2},
        {"id": "capture_home", "action": "screenshot"},
    ],
}
report = runner.run(scenario)
print(report.to_dict())
```

`owner_approved_this_launch` در مثال، نقطه اتصال به UI تأیید انسانی است و باید توسط برنامه میزبان پیاده‌سازی شود؛ این تابع در کتابخانه تعریف نشده است. برای تحلیل بصری باید یک backend واقعی مطابق قرارداد `VisionAdapter.analyze(image_path, expectation)` متصل شود.

## وضعیت قابلیت در 0.4.47
- Windows QA Scenario Runner: `partial` — چارچوب سناریو، adapterها، شواهد و گزارش پیاده‌سازی و با تست‌های خودکار بررسی شده‌اند.
- Visual QA: `partial` — قرارداد اتصال وجود دارد؛ backend واقعی Vision/OCR هنوز ارائه نشده است.
- اجرای واقعی Windows: `unverified` تا زمان اجرای بسته روی Windows مقصد و ثبت شواهد از برنامه واقعی.

## آزمون‌ها
تست‌های `tests/test_windows_qa.py` با mockها، رفتار runner، کنترل مسیر، approval، checkpoint، گزارش، ثبت hash و وضعیت unverified را می‌سنجند. آن‌ها جایگزین آزمون روی Windows 11 واقعی نیستند.
