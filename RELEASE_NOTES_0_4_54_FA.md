# یادداشت انتشار SARA AI ENGINE 0.4.54

## محور انتشار
شکاف شماره ۲ ماتریس انطباق: موتور Vision/OCR محلی و رفتار fail-closed در Windows QA (مواد ۴ و ۲۸ قانون سارا 1.4).

## تغییرات
- `sara/core/vision.py`: `LocalVisionAdapter` با OCR اختیاری، الگوی `expectation` ساخت‌یافته (`text_contains`)، هش تصویر و متن، و وضعیت `passed/failed/unverified`.
- `UnavailableVisionAdapter` و factory `build_vision_adapter()` که تنها در صورت نصب بودن pytesseract و باینری tesseract adapter واقعی برمیگرداند.
- `compare_screenshots()` نتایج pixel-diff را صرفاً `supporting_evidence` مینامد و صریحاً میگوید تفاوت پیکسل اثبات عملکرد نیست.
- `MemoryStore.vision` با همان سیاست fail-closed متصل شد.
- قابلیت `local_vision_adapter` در Capability Registry با وضعیت `unverified` ثبت شد.

## محدودیتها
- موتور OCR (pytesseract/tesseract) در محیط ساخت نصب نیست؛ تمام تحلیلها در حالت عملی `unverified` میمانند.
- اجرای واقعی GUI، اسکرینشات Windows مقصد و سنجش دقت تشخیص انجام نشد؛ Windows QA همچنان `partial` و قابلیت موتور محلی `unverified` است.
- هیچ نتیجهٔ بصری بهتنهایی موفقیت تست عملکردی محسوب نمیشود.
