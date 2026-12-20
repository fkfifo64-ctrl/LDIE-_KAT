-- ILDE PostgreSQL Schema — Independent Lead Discovery Engine
-- مخطط بيانات متكامل للأصول والفروع ونقاط الالتقاط والأحداث والفرص

-- الأصول (Origins) — النطاقات الأعلى مستوى
CREATE TABLE IF NOT EXISTS origins (
    origin_id TEXT PRIMARY KEY,
    domain TEXT NOT NULL UNIQUE,
    homepage_url TEXT,
    technologies JSONB DEFAULT '[]',
    language TEXT,
    market TEXT,
    first_seen TIMESTAMPTZ DEFAULT NOW(),
    last_checked TIMESTAMPTZ,
    last_discovery TIMESTAMPTZ,
    resume_token TEXT,
    active BOOLEAN DEFAULT TRUE,
    priority INTEGER DEFAULT 5,
    discovery_source TEXT, -- searxng, commoncrawl, cdx, connector, referral
    discovery_path TEXT,   -- المسار الذي قادت عبره إلى هذا الأصل
    qualified_leads INTEGER DEFAULT 0,
    total_posts INTEGER DEFAULT 0,
    total_events INTEGER DEFAULT 0,
    health_status TEXT DEFAULT 'unknown', -- healthy, degraded, down
    last_health_check TIMESTAMPTZ
);

-- الحالات (Instances) — نطاقات فرعية أو مسارات تحت الأصل
CREATE TABLE IF NOT EXISTS instances (
    instance_id TEXT PRIMARY KEY,
    origin_id TEXT REFERENCES origins(origin_id) ON DELETE CASCADE,
    url TEXT NOT NULL,
    kind TEXT DEFAULT 'subdomain', -- subdomain, path, mirror, mobile
    status_code INTEGER,
    technologies JSONB DEFAULT '[]',
    language TEXT,
    market TEXT,
    first_seen TIMESTAMPTZ DEFAULT NOW(),
    last_checked TIMESTAMPTZ,
    resume_token TEXT,
    active BOOLEAN DEFAULT TRUE,
    priority INTEGER DEFAULT 5,
    capture_method TEXT -- rss, websub, jetstream, rest, adaptive, crawl
);

-- الفروع (Branches) — أقسام، منتديات، خلاصات، واجهات بيانات داخل instance
CREATE TABLE IF NOT EXISTS branches (
    branch_id TEXT PRIMARY KEY,
    instance_id TEXT REFERENCES instances(instance_id) ON DELETE CASCADE,
    url TEXT NOT NULL,
    kind TEXT DEFAULT 'page', -- page, section, forum, feed, api, sitemap, rss, atom
    capture_method TEXT, -- rss, websub, jetstream, rest, adaptive_scrape, sitemap
    etag TEXT,
    last_modified TEXT,
    first_seen TIMESTAMPTZ DEFAULT NOW(),
    last_checked TIMESTAMPTZ,
    last_collected TIMESTAMPTZ,
    resume_token TEXT,
    active BOOLEAN DEFAULT TRUE,
    priority INTEGER DEFAULT 5,
    events_count INTEGER DEFAULT 0,
    leads_count INTEGER DEFAULT 0,
    health_status TEXT DEFAULT 'unknown'
);

-- نقاط الالتقاط (Endpoints) — عناوين محددة للمحتوى
CREATE TABLE IF NOT EXISTS endpoints (
    endpoint_id TEXT PRIMARY KEY,
    branch_id TEXT REFERENCES branches(branch_id) ON DELETE CASCADE,
    url TEXT NOT NULL,
    etag TEXT,
    last_modified TEXT,
    last_collected TIMESTAMPTZ,
    next_collect TIMESTAMPTZ,
    collect_interval_seconds INTEGER DEFAULT 3600,
    active BOOLEAN DEFAULT TRUE,
    priority INTEGER DEFAULT 5,
    fingerprint TEXT, -- content hash for change detection
    consecutive_failures INTEGER DEFAULT 0
);

-- الأحداث المجمعة (Collected Events) — أحداث جمع موحدة عبر NATS
CREATE TABLE IF NOT EXISTS collected_events (
    event_id TEXT PRIMARY KEY,
    source_origin TEXT,
    source_instance TEXT,
    source_branch TEXT,
    source_endpoint TEXT,
    connector_key TEXT NOT NULL,
    collected_at TIMESTAMPTZ DEFAULT NOW(),
    payload JSONB,
    raw_url TEXT NOT NULL,
    language TEXT,
    fingerprint TEXT NOT NULL,
    content_hash TEXT, -- hash of extracted content for dedup
    processed BOOLEAN DEFAULT FALSE,
    processed_at TIMESTAMPTZ,
    UNIQUE(raw_url, fingerprint)
);

-- الفرص المؤهلة (Qualified Leads) — مخرجات التأهيل النهائية
CREATE TABLE IF NOT EXISTS qualified_leads (
    lead_id TEXT PRIMARY KEY,
    owner_name TEXT,
    business_name TEXT NOT NULL,
    business_type TEXT,
    country TEXT NOT NULL,
    language TEXT NOT NULL,
    service_key TEXT NOT NULL CHECK (service_key IN (
        'ai_agents_intelligent_assistants',
        'business_automation_systems',
        'website_ecommerce_development'
    )),
    service_name TEXT NOT NULL,
    evidence_quote TEXT NOT NULL,
    source_url TEXT NOT NULL,
    published_at TIMESTAMPTZ,
    discovered_at TIMESTAMPTZ DEFAULT NOW(),
    relationship_proof TEXT NOT NULL,
    contact_channels JSONB DEFAULT '[]',
    quality_score REAL DEFAULT 0,
    confidence TEXT DEFAULT 'medium' CHECK (confidence IN ('low','medium','high')),
    qualification_reasons JSONB DEFAULT '[]',
    status TEXT DEFAULT 'new' CHECK (status IN ('new','under_review','contacted','excluded')),
    missing_review JSONB DEFAULT '[]',
    producing_sources JSONB DEFAULT '[]',
    source_origin TEXT REFERENCES origins(origin_id),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- حالة الأنابيب (Pipeline State) — مؤشرات الاستئناف والنقاط المحفوظة
CREATE TABLE IF NOT EXISTS pipeline_state (
    key TEXT PRIMARY KEY,
    value TEXT,
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- سجل صحة الخدمات (Service Health) — مراقبة صحة المكونات
CREATE TABLE IF NOT EXISTS service_health (
    service_name TEXT PRIMARY KEY,
    status TEXT NOT NULL DEFAULT 'unknown', -- healthy, degraded, down
    last_check TIMESTAMPTZ DEFAULT NOW(),
    latency_ms INTEGER,
    error_message TEXT,
    metadata JSONB DEFAULT '{}'
);

-- فهارس للأداء
CREATE INDEX IF NOT EXISTS idx_events_origin ON collected_events(source_origin);
CREATE INDEX IF NOT EXISTS idx_events_collected_at ON collected_events(collected_at DESC);
CREATE INDEX IF NOT EXISTS idx_events_fingerprint ON collected_events(fingerprint);
CREATE INDEX IF NOT EXISTS idx_leads_status ON qualified_leads(status);
CREATE INDEX IF NOT EXISTS idx_leads_discovered_at ON qualified_leads(discovered_at DESC);
CREATE INDEX IF NOT EXISTS idx_leads_country ON qualified_leads(country);
CREATE INDEX IF NOT EXISTS idx_leads_service ON qualified_leads(service_key);
CREATE INDEX IF NOT EXISTS idx_branches_instance ON branches(instance_id);
CREATE INDEX IF NOT EXISTS idx_endpoints_branch ON endpoints(branch_id);
CREATE INDEX IF NOT EXISTS idx_instances_origin ON instances(origin_id);
CREATE INDEX IF NOT EXISTS idx_health_service ON service_health(service_name);
