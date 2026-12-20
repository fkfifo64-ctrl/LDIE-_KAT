"""ILDE — طبقة التخزين (PostgreSQL) مع مؤشرات الاستئناف وحالة المصادر."""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional
from contextlib import contextmanager

try:
    import psycopg2
    from psycopg2.extras import RealDictCursor
except ImportError:  # pragma: no cover
    psycopg2 = None
    RealDictCursor = None

try:
    from .models import (
        Origin, Instance, Branch, Endpoint, CollectedEvent, QualifiedLead,
        now_iso, new_id,
    )
except ImportError:  # عند الاستيراد كم'unité أعلى مستوى (الاختبارات)
    from models import (
        Origin, Instance, Branch, Endpoint, CollectedEvent, QualifiedLead,
        now_iso, new_id,
    )


class ILDEStore:
    def __init__(self, dsn: Optional[str] = None):
        self.dsn = dsn or os.getenv(
            "ILDE_DATABASE_URL",
            "postgresql://ilde:ilde@postgres:5432/ilde",
        )
        self._init_schema()

    def _connect(self):
        return psycopg2.connect(self.dsn)

    @contextmanager
    def _cursor(self, commit: bool = False):
        conn = self._connect()
        try:
            cur = conn.cursor(cursor_factory=RealDictCursor)
            yield cur
            if commit:
                conn.commit()
        finally:
            cur.close()
            conn.close()

    def _init_schema(self) -> None:
        statements = [
            """
            CREATE TABLE IF NOT EXISTS origins (
                origin_id TEXT PRIMARY KEY,
                domain TEXT NOT NULL,
                homepage_url TEXT,
                technologies JSONB DEFAULT '[]',
                language TEXT,
                market TEXT,
                first_seen TIMESTAMPTZ DEFAULT NOW(),
                last_checked TIMESTAMPTZ,
                resume_token TEXT,
                active BOOLEAN DEFAULT TRUE,
                priority INTEGER DEFAULT 5,
                qualified_leads INTEGER DEFAULT 0,
                total_posts INTEGER DEFAULT 0
            );
            """,
            """
            CREATE TABLE IF NOT EXISTS instances (
                instance_id TEXT PRIMARY KEY,
                origin_id TEXT REFERENCES origins(origin_id),
                url TEXT NOT NULL,
                kind TEXT DEFAULT 'subdomain',
                active BOOLEAN DEFAULT TRUE,
                first_seen TIMESTAMPTZ DEFAULT NOW(),
                last_checked TIMESTAMPTZ,
                resume_token TEXT
            );
            """,
            """
            CREATE TABLE IF NOT EXISTS branches (
                branch_id TEXT PRIMARY KEY,
                instance_id TEXT REFERENCES instances(instance_id),
                url TEXT NOT NULL,
                kind TEXT DEFAULT 'page',
                capture_method TEXT,
                active BOOLEAN DEFAULT TRUE,
                first_seen TIMESTAMPTZ DEFAULT NOW(),
                last_checked TIMESTAMPTZ,
                resume_token TEXT
            );
            """,
            """
            CREATE TABLE IF NOT EXISTS endpoints (
                endpoint_id TEXT PRIMARY KEY,
                branch_id TEXT REFERENCES branches(branch_id),
                url TEXT NOT NULL,
                etag TEXT,
                last_modified TEXT,
                last_collected TIMESTAMPTZ,
                active BOOLEAN DEFAULT TRUE
            );
            """,
            """
            CREATE TABLE IF NOT EXISTS collected_events (
                event_id TEXT PRIMARY KEY,
                source_origin TEXT,
                source_instance TEXT,
                source_branch TEXT,
                source_endpoint TEXT,
                connector_key TEXT,
                collected_at TIMESTAMPTZ,
                payload JSONB,
                raw_url TEXT,
                language TEXT,
                fingerprint TEXT,
                UNIQUE(raw_url, fingerprint)
            );
            """,
            """
            CREATE TABLE IF NOT EXISTS qualified_leads (
                lead_id TEXT PRIMARY KEY,
                owner_name TEXT,
                business_name TEXT NOT NULL,
                business_type TEXT,
                country TEXT,
                language TEXT,
                service_key TEXT,
                service_name TEXT,
                evidence_quote TEXT,
                source_url TEXT,
                published_at TIMESTAMPTZ,
                discovered_at TIMESTAMPTZ DEFAULT NOW(),
                relationship_proof TEXT,
                contact_channels JSONB DEFAULT '[]',
                quality_score REAL DEFAULT 0,
                confidence TEXT DEFAULT 'medium',
                qualification_reasons JSONB DEFAULT '[]',
                status TEXT DEFAULT 'new',
                missing_review JSONB DEFAULT '[]',
                producing_sources JSONB DEFAULT '[]'
            );
            """,
            """
            CREATE TABLE IF NOT EXISTS pipeline_state (
                key TEXT PRIMARY KEY,
                value TEXT,
                updated_at TIMESTAMPTZ DEFAULT NOW()
            );
            """,
        ]
        with self._cursor(commit=True) as cur:
            for stmt in statements:
                cur.execute(stmt)

    # ---- Origins ----
    def upsert_origin(self, o: Origin) -> None:
        with self._cursor(commit=True) as cur:
            cur.execute(
                """
                INSERT INTO origins (origin_id, domain, homepage_url, technologies, language, market,
                                     first_seen, last_checked, resume_token, active, priority,
                                     qualified_leads, total_posts)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (origin_id) DO UPDATE SET
                    last_checked=EXCLUDED.last_checked,
                    resume_token=EXCLUDED.resume_token,
                    active=EXCLUDED.active,
                    priority=EXCLUDED.priority,
                    qualified_leads=origins.qualified_leads,
                    total_posts=origins.total_posts,
                    technologies=EXCLUDED.technologies
                """,
                (
                    o.origin_id, o.domain, o.homepage_url, o.technologies, o.language, o.market,
                    o.first_seen, o.last_checked, o.resume_token, o.active, o.priority,
                    o.qualified_leads, o.total_posts,
                ),
            )

    def get_origins(self, active_only: bool = True) -> List[Dict[str, Any]]:
        with self._cursor() as cur:
            if active_only:
                cur.execute("SELECT * FROM origins WHERE active=TRUE ORDER BY priority ASC, qualified_leads DESC")
            else:
                cur.execute("SELECT * FROM origins ORDER BY priority ASC, qualified_leads DESC")
            return [dict(r) for r in cur.fetchall()]

    def get_origin(self, origin_id: str) -> Optional[Dict[str, Any]]:
        with self._cursor() as cur:
            cur.execute("SELECT * FROM origins WHERE origin_id=%s", (origin_id,))
            r = cur.fetchone()
            return dict(r) if r else None

    # ---- Instances ----
    def upsert_instance(self, inst: Instance) -> None:
        with self._cursor(commit=True) as cur:
            cur.execute(
                """
                INSERT INTO instances (instance_id, origin_id, url, kind, active, first_seen,
                                       last_checked, resume_token)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (instance_id) DO UPDATE SET
                    last_checked=EXCLUDED.last_checked,
                    resume_token=EXCLUDED.resume_token,
                    active=EXCLUDED.active
                """,
                (
                    inst.instance_id, inst.origin_id, inst.url, inst.kind, inst.active,
                    inst.first_seen, inst.last_checked, inst.resume_token,
                ),
            )

    def get_instances(self, origin_id: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._cursor() as cur:
            if origin_id:
                cur.execute("SELECT * FROM instances WHERE origin_id=%s AND active=TRUE ORDER BY url", (origin_id,))
            else:
                cur.execute("SELECT * FROM instances WHERE active=TRUE ORDER BY url")
            return [dict(r) for r in cur.fetchall()]

    # ---- Branches ----
    def upsert_branch(self, b: Branch) -> None:
        with self._cursor(commit=True) as cur:
            cur.execute(
                """
                INSERT INTO branches (branch_id, instance_id, url, kind, capture_method, active,
                                      first_seen, last_checked, resume_token)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (branch_id) DO UPDATE SET
                    last_checked=EXCLUDED.last_checked,
                    resume_token=EXCLUDED.resume_token,
                    active=EXCLUDED.active,
                    capture_method=EXCLUDED.capture_method
                """,
                (
                    b.branch_id, b.instance_id, b.url, b.kind, b.capture_method, b.active,
                    b.first_seen, b.last_checked, b.resume_token,
                ),
            )

    def get_branches(self, instance_id: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._cursor() as cur:
            if instance_id:
                cur.execute("SELECT * FROM branches WHERE instance_id=%s AND active=TRUE ORDER BY url",
                            (instance_id,))
            else:
                cur.execute("SELECT * FROM branches WHERE active=TRUE ORDER BY url")
            return [dict(r) for r in cur.fetchall()]

    # ---- Endpoints ----
    def upsert_endpoint(self, e: Endpoint) -> None:
        with self._cursor(commit=True) as cur:
            cur.execute(
                """
                INSERT INTO endpoints (endpoint_id, branch_id, url, etag, last_modified,
                                       last_collected, active)
                VALUES (%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (endpoint_id) DO UPDATE SET
                    etag=EXCLUDED.etag,
                    last_modified=EXCLUDED.last_modified,
                    last_collected=EXCLUDED.last_collected,
                    active=EXCLUDED.active
                """,
                (
                    e.endpoint_id, e.branch_id, e.url, e.etag, e.last_modified,
                    e.last_collected, e.active,
                ),
            )

    def get_endpoints(self, branch_id: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._cursor() as cur:
            if branch_id:
                cur.execute("SELECT * FROM endpoints WHERE branch_id=%s AND active=TRUE ORDER BY url",
                            (branch_id,))
            else:
                cur.execute("SELECT * FROM endpoints WHERE active=TRUE ORDER BY url")
            return [dict(r) for r in cur.fetchall()]

    # ---- Collected Events ----
    def insert_event(self, ev: CollectedEvent) -> bool:
        """إدراج حدث مع منع التكرار (idempotency). يعيد True إذا أُدرج فعلياً."""
        with self._cursor(commit=True) as cur:
            cur.execute(
                """
                INSERT INTO collected_events (event_id, source_origin, source_instance, source_branch,
                                              source_endpoint, connector_key, collected_at, payload,
                                              raw_url, language, fingerprint)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (raw_url, fingerprint) DO NOTHING
                RETURNING event_id
                """,
                (
                    ev.event_id, ev.source_origin, ev.source_instance, ev.source_branch,
                    ev.source_endpoint, ev.connector_key, ev.collected_at, ev.payload,
                    ev.raw_url, ev.language, ev.fingerprint,
                ),
            )
            return cur.fetchone() is not None

    def get_recent_events(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._cursor() as cur:
            cur.execute(
                "SELECT * FROM collected_events ORDER BY collected_at DESC LIMIT %s", (limit,)
            )
            return [dict(r) for r in cur.fetchall()]

    # ---- Qualified Leads ----
    def upsert_lead(self, lead: QualifiedLead) -> None:
        with self._cursor(commit=True) as cur:
            cur.execute(
                """
                INSERT INTO qualified_leads (lead_id, owner_name, business_name, business_type,
                                             country, language, service_key, service_name,
                                             evidence_quote, source_url, published_at, discovered_at,
                                             relationship_proof, contact_channels, quality_score,
                                             confidence, qualification_reasons, status, missing_review,
                                             producing_sources)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (lead_id) DO UPDATE SET
                    status=EXCLUDED.status,
                    quality_score=EXCLUDED.quality_score,
                    confidence=EXCLUDED.confidence,
                    qualification_reasons=EXCLUDED.qualification_reasons,
                    missing_review=EXCLUDED.missing_review,
                    producing_sources=EXCLUDED.producing_sources
                """,
                (
                    lead.lead_id, lead.owner_name, lead.business_name, lead.business_type,
                    lead.country, lead.language, lead.service_key, lead.service_name,
                    lead.evidence_quote, lead.source_url, lead.published_at, lead.discovered_at,
                    lead.relationship_proof, lead.contact_channels, lead.quality_score,
                    lead.confidence, lead.qualification_reasons, lead.status, lead.missing_review,
                    lead.producing_sources,
                ),
            )

    def get_leads(self, status: Optional[str] = None, limit: int = 100) -> List[Dict[str, Any]]:
        with self._cursor() as cur:
            if status:
                cur.execute(
                    "SELECT * FROM qualified_leads WHERE status=%s ORDER BY discovered_at DESC LIMIT %s",
                    (status, limit),
                )
            else:
                cur.execute(
                    "SELECT * FROM qualified_leads ORDER BY discovered_at DESC LIMIT %s", (limit,)
                )
            return [dict(r) for r in cur.fetchall()]

    def get_lead(self, lead_id: str) -> Optional[Dict[str, Any]]:
        with self._cursor() as cur:
            cur.execute("SELECT * FROM qualified_leads WHERE lead_id=%s", (lead_id,))
            r = cur.fetchone()
            return dict(r) if r else None

    def update_lead_status(self, lead_id: str, status: str) -> bool:
        with self._cursor(commit=True) as cur:
            cur.execute(
                "UPDATE qualified_leads SET status=%s WHERE lead_id=%s", (status, lead_id)
            )
            return cur.rowcount > 0

    # ---- Pipeline state (resume tokens) ----
    def set_state(self, key: str, value: str) -> None:
        with self._cursor(commit=True) as cur:
            cur.execute(
                """
                INSERT INTO pipeline_state (key, value, updated_at)
                VALUES (%s,%s,NOW())
                ON CONFLICT (key) DO UPDATE SET value=EXCLUDED.value, updated_at=NOW()
                """,
                (key, value),
            )

    def get_state(self, key: str) -> Optional[str]:
        with self._cursor() as cur:
            cur.execute("SELECT value FROM pipeline_state WHERE key=%s", (key,))
            r = cur.fetchone()
            return r["value"] if r else None

    # ---- Stats ----
    def stats(self) -> Dict[str, Any]:
        with self._cursor() as cur:
            cur.execute("SELECT COUNT(*) AS c FROM origins WHERE active=TRUE")
            origins = cur.fetchone()["c"]
            cur.execute("SELECT COUNT(*) AS c FROM instances WHERE active=TRUE")
            instances = cur.fetchone()["c"]
            cur.execute("SELECT COUNT(*) AS c FROM branches WHERE active=TRUE")
            branches = cur.fetchone()["c"]
            cur.execute("SELECT COUNT(*) AS c FROM endpoints WHERE active=TRUE")
            endpoints = cur.fetchone()["c"]
            cur.execute("SELECT COUNT(*) AS c FROM collected_events")
            events = cur.fetchone()["c"]
            cur.execute("SELECT COUNT(*) AS c FROM qualified_leads")
            leads = cur.fetchone()["c"]
            cur.execute("SELECT status, COUNT(*) AS c FROM qualified_leads GROUP BY status")
            lead_status = {r["status"]: r["c"] for r in cur.fetchall()}
        return {
            "origins": origins,
            "instances": instances,
            "branches": branches,
            "endpoints": endpoints,
            "collected_events": events,
            "qualified_leads": leads,
            "leads_by_status": lead_status,
        }
