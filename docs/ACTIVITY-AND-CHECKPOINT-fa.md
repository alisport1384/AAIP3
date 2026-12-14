# گزارش فعالیت و چک‌پوینت تصمیم‌ها — AAIP3

## قرارداد این نوبت
- تاریخ ثبت: 2026-12-14.
- پیش از اجرای مرحله، جستجوی وب انجام شد؛ هیچ مرحله پیاده‌سازی قبل از پژوهش شروع نشد.
- هر تصمیم با یک مثال نقض یا آزمون کنترل‌شده بررسی شد.
- نتیجه آزمون محلی از ادعای آمادگی مدل 4B جدا ثبت شده است.
- توکن دسترسی فقط برای دسترسی به مخزن استفاده شد و در Git ثبت نمی‌شود.

## مرحله A — پژوهش وب

منابع اصلی:

1. نمونه اجرای واقعی `Qwen3-4B-Q4_K_M` روی GitHub Actions با 4 vCPU، 16GB RAM و CPU-only: https://github.com/afeni-67/local-llm-actions-benchmark
2. مدل رسمی `Qwen3-4B-Thinking-2507`: https://huggingface.co/Qwen/Qwen3-4B-Thinking-2507
3. نسخه GGUF چهار بیتی: https://huggingface.co/unsloth/Qwen3-4B-Thinking-2507-GGUF
4. مدل جستجوی `II-Search-4B`: https://huggingface.co/Intelligent-Internet/II-Search-4B
5. مستندات GitHub Actions برای artifact: https://github.com/actions/upload-artifact

نتیجه پژوهش:

- اجرای GGUF چهار بیتی مدل 4B روی CPU runner استاندارد شدنی است، اما کند و محدود به context کوچک است.
- Full Fine-tuning مدل 4B روی CPU runner استاندارد واقع‌بینانه نیست. LoRA روی مدل‌های کوچک‌تر ممکن است، اما تضمین کیفیت 4B ایجاد نمی‌کند.
- `Qwen3-4B-Thinking-2507` از قبل thinking است و `II-Search-4B` از قبل برای جستجو/استدلال وب تطبیق داده شده است.
- مدل جستجو بدون backend زنده، نتیجه وب واقعی تولید نمی‌کند.

## مرحله B — مثال‌های نقض و تصمیم

### مثال نقض ۱
فرض: «مدل 4B اصلاً روی GitHub CPU اجرا نمی‌شود.»

این فرض رد شد. مخزن نمونه، Qwen3-4B Q4_K_M را با `llama-cpp-python` و `n_gpu_layers=0` روی runner استاندارد اجرا کرده است. محدودیت نتیجه: این فقط اثبات inference است، نه fine-tuning.

### مثال نقض ۲
فرض: «برای داشتن قابلیت thinking و search حتماً باید مدل‌ها را دوباره آموزش داد.»

این فرض رد شد. checkpointهای Qwen3 Thinking و II-Search قابل استفاده‌اند. آموزش فقط برای سفارشی‌سازی دامنه/زبان لازم است و CPU محل مناسبی برای full fine-tuning مدل 4B نیست.

### مثال نقض ۳
فرض: «موفق‌شدن workflow به‌تنهایی یعنی فایل مدل قابل دانلود است.»

این فرض رد شد. در AAIP2 اجرای موفق `#82` فقط artifact شش کیلوبایتی گزارش ساخت؛ `upload-artifact` فقط مسیر گزارش‌ها را می‌فرستاد. بنابراین AAIP3 گزارش هر component را جدا می‌سازد و فایل‌های GGUF را از Hugging Face دانلود/اعتبارسنجی می‌کند؛ آن‌ها را در Git commit نمی‌کند.

## مرحله C — پیاده‌سازی

- workflow سه component مستقل ساخت: `thinking`، `search`، `runtime`.
- مدل استدلال: `unsloth/Qwen3-4B-Thinking-2507-GGUF` با `Q4_K_M`.
- مدل جستجو: `Mungert/II-Search-4B-GGUF` با `q4_k_m`.
- لایه runtime شامل `ToolRouter`، mock search provider، `RestrictedBashExecutor`، citation ledger و trace چندبخشی است.
- Bash فقط با allow-list اجرا می‌شود؛ دستورات shell خطرناک، redirect، pipe، حذف فایل، curl و git مسدود شده‌اند.
- workflow فقط گزارش JSON آپلود می‌کند و فایل وزن را artifact نمی‌کند.

## مرحله D — آزمون محلی

فرمان‌ها:

```text
PYTHONPATH=src python -m unittest discover -s tests -v
PYTHONPATH=src python scripts/aaip3_build_component.py --component runtime
python -m compileall -q src scripts tests
```

نتیجه واقعی:

- 8 تست از 8 تست پاس شد.
- تست‌ها: citation، حذف source تکراری، جستجوی mock، Bash مجاز، مسدودسازی Bash خطرناک، ترجمه با/بدون provider و trace سه‌بخشی.
- `runtime-report.json` با وضعیت `passed` ساخته شد.
- compile همه فایل‌های Python موفق بود.

## چک‌پوینت فعلی

- **پذیرفته شده:** طراحی سه‌بخشی، workflow CPU-only، قرارداد ابزار، گزارش‌نویسی، و تست‌های runtime.
- **هنوز ادعا نشده:** دانلود واقعی دو checkpoint 4B در GitHub Actions، اجرای smoke model، سرعت CPU، کیفیت پاسخ، و اتصال backend جستجو.
- **دلیل:** این موارد فقط با اجرای workflow روی runner واقعی قابل اثبات هستند.
- **قدم بعدی:** push تغییرات به `AAIP3` و اجرای workflow با `model_smoke=true`. پس از موفقیت artifactهای `thinking-report.json` و `search-report.json` باید اندازه و SHA256 واقعی را بررسی کرد.

## محدودیت‌های تصمیم

- `Q4_K_M` یک توازن حجم/کیفیت است، نه هم‌ارزی با BF16.
- context طولانی برای مدل thinking مصرف RAM اضافه می‌کند؛ در CPU باید context محدود شود.
- mock search فقط برای تست قرارداد است و نباید شواهد واقعی تلقی شود.
- موفقیت build به‌تنهایی گواه ایمنی یا انتشار مدل نیست.
