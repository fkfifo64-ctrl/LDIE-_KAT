# ILDE — Independent Lead Discovery Engine

محرك اكتشاف ومراقبة مفتوح لأصول النشر على الإنترنت يقوم على نموذج هرمي من 4 مستويات
(**Origin ← Instance ← Branch ← Endpoint**) و3 حلقات تغذية راجعة مترابطة.

## الفكرة الأساسية

نكتشف أصول النشر أولاً، ونتعرف على بنيتها، ثم نحدد كيفية الوصول إلى محتواها ومراقبته.
الهدف: تحديد أصحاب المشاريع الحقيقية (أصحاب قرار) الذين يحتاجون إلى إحدى الخدمات الثلاث:
1. AI Agents & Intelligent Assistants
2. Business Automation Systems
3. Website & E-commerce Development

## التوليفة التقنية المعتمدة

| المكون | الأداة | الدور |
|--------|--------|-------|
| اكتشاف الأصول | SearXNG, cdx_toolkit, Common Crawl | البحث متعدد محركات البحث، فهارس CDX، اكتشاف النطاقات |
| الفحص والتعرف | ProjectDiscovery httpx, Scrapling | فحص النطاقات، التعرف على التقنيات، استخراج تكيفي |
| الزحف المستمر | Apache StormCrawler 4.0, URLFrontier 2.6 | إدارة طابور الروابط وجدولة الزيارات |
| موصلات الجمع | REST/JSON, Bluesky Jetstream, WebSub, RSS/Atom, RSSHub | جمع مباشر وتدفقات حية وخلاصات |
| الاستخراج | Trafilatura, extruct, Apache Tika, Scrapling | استخراج النص الرئيسي والبيانات المنظمة والملفات |
| الرسائل والتخزين | NATS JetStream, PostgreSQL, OpenSearch | الأحداث الدائمة، الحالة والعلاقات، الفهرسة والبحث |
| المعالجة والذكاء الاصطناعي | Lingua, FlashText, FastEmbed, Qwen3-Reranker-8B, Qwen4-35B-A3B | اللغة، الغربلة السريعة، التمثيلات الدلالية، إعادة الترتيب |

## هيكل المستودع

```
ILDE/
├── config/              # إعدادات المحرك (قابل للتعديل)
├── policies/            # السياسات والقواعد (الخدمات، الأسواق، اللغات، الاستبعادات، الموصلات)
├── services/orchestrator/  # المحور الهندسي (FastAPI + NATS + PostgreSQL + OpenSearch)
├── infrastructure/      # إعدادات Nginx و PostgreSQL init
├── storage/             # taman dati دائم (pgdata, opensearch, nats)
├── web/dashboard/       # واجهة الويب ولوحة التحكم
├── tests/               # اختبارات الوحدة والتكامل
├── docker-compose.yml   # البنية التشغيلية
├── requirements.txt     # الاعتماديات
├── Makefile             # أوامر التشغيل
└── README.md
```

## التشغيل السريع

```bash
# 1. نسخ متغيرات البيئة
cp .env.example .env

# 2. تشغيل البنية التحتية
docker compose up -d

# 3. التحقق من الصحة
curl http://localhost/health

# 4. واجهة التحكم
open http://localhost

# 5. API 뒷背
curl http://localhost:8000/policies
curl http://localhost:8000/origins
curl http://localhost:8000/leads
```

## نقاط النهاية الرئيسية (API)

- `GET /health` — صحة الخدمات
- `GET /policies` — السياسات والقواعد (للواجهة)
- `GET /origins` — قائمة الأصول (Origins)
- `POST /origins` — إضافة أصل جديد
- `GET /instances?origin_id=` — قائمة الحالات تحت أصل
- `GET /branches?instance_id=` — قائمة الفروع
- `GET /endpoints?branch_id=` — قائمة نقاط الالتقاط
- `GET /events` — الأحداث المجمعة حديثاً
- `POST /events` — استقبال حدث جمع
- `GET /leads?status=` — الفرص المؤهلة
- `POST /leads` — إضافة فرصة مؤهلة
- `PATCH /leads/{id}/status` — تحديث حالة الفرصة
- `GET /stats` — إحصائيات الأنابيب
- `POST /discovery/simulate` — محاكاة اكتشاف للتحقق من التكامل

## सीاسات الاستهداف والتأهيل (قابلة للتعديل)

كل القواعد محفوظة في `policies/` ويمكن تعديلها دون إعادة بناء النواة:
- `services.yaml` — الخدمات الثلاث المسموحة فقط
- `markets.yaml` — الأسواق المدرجة والمستبعدة (استبعاد السوق العربي)
- `languages.yaml` — اللغات المدعومة
- `exclusions.yaml` — الاستبعادات الصارمة (Upwork, Fiverr, Freelancer، التوظيف، المناقصات، إلخ)
- `connectors.yaml` — موصلات الجمع وعقود الأحداث

## واجهة الويب

لوحة تحكم عصرية ومتجاوبة تشمل:
- لوحة الفرص المؤهلة (مع فلاتر وبحث وحالة الفرصة)
- خريطة الأصول والمصادر (Origin ← Instance ← Branch ← Endpoint)
- مراقبة صحة الخدمات والتدفق
- محرر السياسات والقواعد

## الاختبار

```bash
make test
```

## الرفع على GitHub

المستودع جاهز للرفع. يمكن ربطه بأي مستودع بعيد:

```bash
git remote add origin <URL>
git push -u origin main
```

## الترخيص

MIT
