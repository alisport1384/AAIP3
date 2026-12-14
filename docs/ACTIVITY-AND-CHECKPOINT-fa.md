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

- 8 تست اولیه از 8 تست پاس شد؛ پس از افزودن RAG و ارزیابی/جستجوی زنده، 22 تست از 22 تست پاس شد.
- تست‌ها: citation، حذف source تکراری، جستجوی mock، Bash مجاز، مسدودسازی Bash خطرناک، ترجمه با/بدون provider، trace سه‌بخشی، lifecycle دانش، BM25، ابزارهای دانش، adapter جستجوی زنده و harness ارزیابی.
- `runtime-report.json` با وضعیت `passed` ساخته شد.
- compile همه فایل‌های Python موفق بود.

## چک‌پوینت فعلی

- **پذیرفته شده:** طراحی سه‌بخشی، workflow CPU-only، قرارداد ابزار، گزارش‌نویسی، تست‌های runtime، دانلود واقعی دو checkpoint 4B و smoke-test CPU در GitHub Actions.
- **هنوز ادعا نشده:** سرعت قابل قبول production، کیفیت معنایی پاسخ، و اتصال backend جستجوی زنده.
- **دلیل:** موفقیت یک smoke generation فقط بارگذاری و اجرای مدل را اثبات می‌کند؛ معیار کیفیت یا backend نیست.
- **قدم بعدی:** اتصال backend جستجوی زنده، افزودن مجموعه ارزیابی کیفیت مستقل، و تفکیک smoke-test از گیت انتشار. تغییر manifest مدل‌ها باید دوباره همین workflow را اجرا کند.

## مرحله E — اجرای واقعی GitHub Actions

- workflow: `AAIP3 CPU-only three-part build`.
- run: `49389823674`.
- نتیجه نهایی: `success`.
- زمان‌ها: runtime حدود 12 ثانیه، thinking دقیقه 3:48، search دقیقه 4:35.
- `Qwen3-4B-Thinking-2507-Q4_K_M.gguf`: `2,497,281,152` بایت؛ SHA256 برابر `ddd52e18200baab281c5c46f70d544ce4d4fe4846eab1608f2fff48a64554212`.
- `II-Search-4B-q4_k_m.gguf`: `2,985,987,104` بایت؛ SHA256 برابر `94d8c99b74054abd248a59b44ca1a5fa7226c22d0c4550c070f836ede1941405`.
- هر دو فایل magic `GGUF` و آستانه اندازه را پاس کردند و هر دو روی CPU یک generation واقعی تولید کردند.
- artifactها دانلود و در `public_reports/aaip3/` ذخیره شدند؛ نتیجه فقط در لاگ GitHub باقی نمانده است.
- مثال نقض نهایی: موفقیت smoke نشان می‌دهد ادعای «این مدل‌ها روی CPU قابل اجرا نیستند» رد می‌شود، اما این موفقیت هیچ ادعایی درباره سرعت production یا کیفیت پاسخ ایجاد نمی‌کند.

## محدودیت‌های تصمیم

- `Q4_K_M` یک توازن حجم/کیفیت است، نه هم‌ارزی با BF16.
- context طولانی برای مدل thinking مصرف RAM اضافه می‌کند؛ در CPU باید context محدود شود.
- mock search فقط برای تست قرارداد است و نباید شواهد واقعی تلقی شود.
- موفقیت build به‌تنهایی گواه ایمنی یا انتشار مدل نیست.

## مرحله F — RAG و ذخیرهٔ دانش در Hugging Face

### پژوهش پیش از پیاده‌سازی

- ساخت/آپلود Dataset در Hugging Face: https://huggingface.co/docs/huggingface_hub/guides/upload
- افزودن Dataset به Hub: https://huggingface.co/docs/hub/datasets-adding
- مستندات RAG: https://huggingface.co/docs/transformers/model_doc/rag
- نمونهٔ agent/RAG: https://huggingface.co/learn/cookbook/agent_rag
- امنیت توکن: https://huggingface.co/docs/hub/security-tokens
- اتصال GitHub Actions به Hugging Face: https://huggingface.co/docs/hub/repositories-github-actions

### تصمیم‌ها و مثال‌های نقض

- **نیاز به حساب Hugging Face:** فقط برای نوشتن در یک Dataset خصوصی لازم است؛ دانلود مدل‌های عمومی و RAG محلی بدون حساب/توکن کار می‌کند. برای انتشار باید یک توکن fine-grained با دسترسی نوشتن به همان Dataset تنها در `HF_TOKEN` ذخیره شود؛ توکن نباید commit شود.
- **حافظهٔ خودکار مدل نیست:** یک checkpoint مدل پس از inference دانش جدید را داخل وزن‌های خود ذخیره نمی‌کند. راه‌حل این نوبت یک store خارجی شامل `knowledge.jsonl`، metadata، دسته، منبع و وضعیت است. بازیابی بعدی با BM25 انجام می‌شود؛ embedding/FAISS بعداً قابل افزودن است.
- **انتشار خودکار رد شد:** خروجی مدل/جستجو فقط با `knowledge_propose` با وضعیت `proposed` ثبت می‌شود. انتشار به HF فقط پس از `approve` انسانی انجام می‌شود. مثال نقض: اگر مدل یک ادعای نادرست را مستقیم منتشر کند، RAG به منبع خطا تبدیل می‌شود؛ بنابراین approval gate الزامی است.
- **CPU-only:** نمایه‌سازی BM25 و نگهداری JSONL بدون GPU انجام می‌شود. این لایه full fine-tuning مدل 4B را تغییر نمی‌دهد و همچنان خارج از scope است.

### پیاده‌سازی

- `src/aaip3/knowledge.py`: مدل `KnowledgeChunk`، taxonomy شش‌گانه، classifier قابل‌توضیح، ذخیرهٔ JSONL، بازیابی BM25 و publisher اختیاری `HuggingFaceKnowledgeStore`.
- `scripts/aaip3_rag_manager.py`: فرمان‌های `init`، `ingest`، `categorize`، `approve`، `retrieve`، `sync` و `status`.
- `ToolRouter`: ابزارهای `knowledge_search` و `knowledge_propose`؛ ابزاری برای approval مدلی وجود ندارد.
- `ThreePartAgent`: در صورت فعال‌بودن store، قطعات دانش تأییدشده را در evidence وارد می‌کند.
- `sync` فقط ردیف‌های `approved` را به Dataset خصوصی می‌فرستد؛ فایل‌های `data/` و توکن‌ها در Git نیستند.

### آزمون‌های کنترل‌شده

- lifecycle پیشنهاد → دسته‌بندی → تأیید.
- حذف/بازنویسی ردیف تکراری در JSONL.
- بازیابی BM25 و عدم نمایش پیشنهادهای تأییدنشده به‌صورت پیش‌فرض.
- ابزار `knowledge_propose` فقط وضعیت `proposed` می‌سازد.
- اتصال agent به قطعات دانش تأییدشده.

### چک‌پوینت RAG

- **پذیرفته شده:** RAG محلی، دسته‌بندی، بازیابی، approval gate و publisher اختیاری HF.
- **هنوز ادعا نشده:** بازیابی معنایی سطح production، همگام‌سازی چندکاربره، و انتشار خودکار دانش.
- **قدم بعدی:** افزودن embedding model کوچک و FAISS فقط در صورت نیاز؛ افزودن backend جستجوی زنده و مجموعه ارزیابی مستقل.


## مرحله G — backend جستجوی زنده و ارزیابی مستقل

### پژوهش پیش از پیاده‌سازی

- Tavily Search API برای agentها: https://api.tavily.com/search
- مستندات SearXNG Search API: https://docs.searxng.org/dev/search_api.html
- تنظیم JSON در SearXNG: https://docs.searxng.org/admin/settings/settings_search.html
- روش‌های ارزیابی RAG و تفکیک retrieval از generation: https://huggingface.co/learn/cookbook/agent_rag
- ارزیابی faithfulness/citation: https://mlflow.org/articles/catch-regressions-early-with-rag-evaluation-and-mlflow-for-engineers/

### تصمیم‌ها

- **adapter زنده:** `TavilySearchProvider` برای API میزبانی‌شده و `SearxngSearchProvider` برای instance خودمیزبان اضافه شدند. انتخاب با `TAVILY_API_KEY` یا `SEARXNG_URL` انجام می‌شود؛ برای تست‌ها همچنان mock انتخاب می‌شود.
- **بدون browsing داخل مدل:** مدل فقط از طریق `ToolRouter` جستجو می‌کند؛ هیچ‌کدام از checkpointها اینترنت را مستقیم باز نمی‌کنند.
- **فقط HTTPS:** نتیجه‌های HTTP در mapping نتایج حذف می‌شوند تا citation ledger ورودی ناامن نگیرد.
- **ارزیابی مستقل:** `evals/quality_cases.jsonl` با پاسخ‌های مرجع، اصطلاحات الزامی/ممنوعه و URLهای مورد انتظار ساخته شد. این مجموعه برای training یا tuning استفاده نمی‌شود.
- **بدون LLM judge:** harness معیارهای deterministic شامل answer coverage، recall مدرک، citation coverage و safety را گزارش می‌کند تا نتیجه روی CPU قابل تکرار باشد.

### مثال‌های نقض

- **فرض:** «یک مدل search می‌تواند بدون backend واقعی به اینترنت دسترسی داشته باشد.» رد شد؛ adapter باید صریح پیکربندی شود و جستجو فقط ابزار است.
- **فرض:** «فقط درستی پاسخ برای ارزیابی RAG کافی است.» رد شد؛ باید retrieval recall و citation accuracy هم جدا گزارش شوند.
- **فرض:** «مجموعه ارزیابی باید از همان خروجی‌های آموزش ساخته شود.» رد شد؛ quality cases انسانی و مستقل نگه داشته می‌شوند.

### اجرا

- `aaip3_live_search_smoke.py`: smoke-test backend زنده و ثبت `public_reports/aaip3/live-search-report.json`.
- `aaip3_quality_eval.py`: اعتبارسنجی dataset، ارزیابی JSONL نتایج و انتشار اختیاری به Dataset خصوصی در حساب `AliErfun`.
- workflow `aaip3_live_search_smoke.yml`: فقط با ورودی دستی و secret/variable backend اجرا می‌شود.
- workflow CPU اکنون quality dataset را هم اعتبارسنجی می‌کند.


## مرحله H — پیکربندی SearXNG و اتصال dataset عمومی

### نتیجهٔ واقعی

- backend زنده با Tavily با کلید ارائه‌شده آزمایش شد و ۳ نتیجهٔ واقعی با URL و snippet برگشت.
- `SEARXNG_URL` فقط آدرس یک instance فعال SearXNG است؛ مقدار آن از Hugging Face یا Tavily به‌دست نمی‌آید.
- برای local، `docker-compose.searxng.yml` و `deploy/searxng/settings.yml` با فرمت JSON اضافه شد؛ URL پیش‌فرض `http://127.0.0.1:8080` است.
- اگر instance SearXNG وجود ندارد، Tavily انتخاب می‌شود و `SEARXNG_URL` باید خالی بماند.

### Hugging Face عمومی

- ساخت repository یا آپلود فایل حتی برای dataset عمومی به authentication نیاز دارد؛ «عمومی» فقط نیاز به توکن هنگام خواندن را حذف می‌کند.
- `scripts/aaip3_quality_eval.py pull` با `token=None` فقط dataset عمومی را می‌خواند؛ بنابراین پس از ساخت `AliErfun/aaip3-quality-eval` در رابط وب، اتصال بدون توکن ممکن است.
- `publish --public` برای انتشار عمومی اضافه شد، اما همچنان به `HF_TOKEN` نوشتن محدود و جدا نیاز دارد.


## مرحله I — fallback خودکار SearXNG

### پژوهش و مشاهده

- فهرست زندهٔ instanceها در `https://searx.space/data/instances.json` موجود است.
- مستندات SearXNG تأکید می‌کند JSON به‌صورت پیش‌فرض غیرفعال است؛ instanceهای عمومی ممکن است `403` بدهند یا anti-bot برگردانند.
- discovery فقط endpointهای HTTPS با `network_type=normal`، TLS `A-` یا بهتر و uptime ماهانه ≥ ۸۰٪ را انتخاب می‌کند و حداکثر ۳ endpoint را متوالی امتحان می‌کند.

### نتیجهٔ آزمون واقعی

- با Tavily جستجوی زنده موفق بود.
- با حذف Tavily و فعال‌سازی discovery، آدرس‌های عمومی پیدا شدند، اما هیچ‌کدام در آن اجرا JSON معتبر برنگرداندند: `libresearch.space` پاسخ HTML/غیر JSON، `priv.au` محدودیت `429` و `search.chocolatemoo53.com` محدودیت `403` داشت.
- این نتیجه یعنی discovery از نظر فنی کار می‌کند، اما public SearXNG نباید SLA تولیدی تلقی شود.

### تصمیم

- Tavily اولویت اول است؛ در صورت خرابی، discovery عمومی فقط به‌عنوان fallback محدود و بدون fan-out اجرا می‌شود.
- برای کار پایدار، `SEARXNG_URL` به instance شخصی اشاره کند؛ compose محلی در مخزن موجود است.

- dataset عمومی `AliErfun/aaip3-quality-eval` با ۱۲ case ساخته شد و `pull` آن با `token_used=false` تأیید شد.
