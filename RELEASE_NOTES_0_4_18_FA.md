# SARA AI ENGINE 0.4.18 — Resilience Foundation

- افزوده‌شدن `ResilienceEngine` برای ثبت رخدادهای پایدار، Circuit Breaker و دروازهٔ retry.
- افزوده‌شدن ۵ تست برای بازشدن/ماندگاری breaker، reset پس از موفقیت و سیاست retry امن.
- این نسخه یک زیرساخت پایه است و هنوز به همهٔ executorها و ابزارهای خارجی متصل نشده است.
- نسخهٔ قبلی `RecoveryManager` و checkpointهای موجود حفظ شده‌اند.
