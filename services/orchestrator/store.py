"""ILDE — طبقة التخزين (PostgreSQL) مع مؤشرات الاستئناف وحالة المصادر والتكامل مع OpenSearch."""

from __future__ import annotations

import json
import os
from contextlib import contextmanager
from typing import Any, Dict, List, Optional

import psycopg2
from psycopg2.extras import RealDictCursor, Json

try:
    from .contracts import (
        Origin, Instance, Branch, Endpoint, CollectedEvent, QualifiedLead,
        now_iso, content_hash, VALID_SERVICE_KEYS, VALID_STATUSES,
    )
except ImportError:  # عند الاستيراد كوحدة أعلى مستوى (الاختبارات)
    from contracts import (
        Origin, Instance, Branch, Endpoint, CollectedEvent, QualifiedLead,
        now_iso, content_hash, VALID_SERVICE_KEYS, VALID_STATUSES,
    )


class ILDEStore:
    def __init__(self, dsn: Optional[str] = None, opensearch_url: Optional[str] = None):
        self.dsn = dsn or os.getenv(
            "ILDE_DATABASE_URL",
            "postgresql://ilde:ilde@postgres:5432/ilde",
        )
        self.opensearch_url = opensearch_url or os.getenv("ILDE_OPENSEARCH_URL")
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
        schema_path = os.path.join(
            os.path.dirname(__file__), "..", "..", "storage", "postgres", "schema.sql"
        )
        try:
            with open(schema_path, "r", encoding="utf-8") as f:
                schema = f.read()
        except FileNotFoundError:
            return
        with self._cursor(commit=True) as cur:
            for stmt in schema.split(";"):
                stmt = stmt.strip()
                if stmt:
                    cur.execute(stmt)

    # ===================== Origins =====================
    def upsert_origin(self, o: Origin) -> None:
        with self._cursor(commit=True) as cur:
            cur.execute(
                """
                INSERT INTO origins (origin_id, domain, homepage_url, technologies, language, market,
                                     first_seen, last_checked, last_discovery, resume_token, active,
                                     priority, discovery_source, discovery_path, qualified_leads,
                                     total_posts, total_events, health_status, last_health_check)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (domain) DO UPDATE SET
                    homepage_url=EXCLUDED.homepage_url,
                    technologies=EXCLUDED.technologies,
                    language=EXCLUDED.language,
                    market=EXCLUDED.market,
                    last_checked=EXCLUDED.last_checked,
                    resume_token=EXCLUDED.resume_token,
                    active=EXCLUDED.active,
                    priority=EXCLUDED.priority,
                    discovery_source=EXCLUDED.discovery_source,
                    discovery_path=EXCLUDED.discovery_path,
                    total_posts=origins.total_posts,
                    total_events=origins.total_events,
                    health_status=origins.health_status
                """,
                (
                    o.origin_id, o.domain, o.homepage_url, Json(o.technologies),
                    o.language, o.market, o.first_seen, o.last_checked, o.last_discovery,
                    o.resume_token, o.active, o.priority, o.discovery_source, o.discovery_path,
                    o.qualified_leads, o.total_posts, o.total_events, o.health_status,
                    o.last_health_check,
                ),
            )

    def get_origins(self, active_only: bool = True) -> List[Dict[str, Any]]:
        with self._cursor() as cur:
            if active_only:
                cur.execute(
                    "SELECT * FROM origins WHERE active=TRUE ORDER BY priority ASC, qualified_leads DESC"
                )
            else:
                cur.execute("SELECT * FROM origins ORDER BY priority ASC, qualified_leads DESC")
            return [dict(r) for r in cur.fetchall()]

    def get_origin(self, origin_id: str) -> Optional[Dict[str, Any]]:
        with self._cursor() as cur:
            cur.execute("SELECT * FROM origins WHERE origin_id=%s", (origin_id,))
            r = cur.fetchone()
            return dict(r) if r else None

    def get_origin_by_domain(self, domain: str) -> Optional[Dict[str, Any]]:
        with self._cursor() as cur:
            cur.execute("SELECT * FROM origins WHERE domain=%s", (domain,))
            r = cur.fetchone()
            return dict(r) if r else None

    def update_origin_metrics(self, origin_id: str, leads: int = 0, posts: int = 0,
                              events: int = 0, health: Optional[str] = None) -> None:
        with self._cursor(commit=True) as cur:
            cur.execute(
                """
                UPDATE origins
                SET qualified_leads = qualified_leads + %s,
                    total_posts = total_posts + %s,
                    total_events = total_events + %s,
                    health_status = COALESCE(%s, health_status),
                    last_health_check = NOW()
                WHERE origin_id=%s
                """,
                (leads, posts, events, health, origin_id),
            )

    # ===================== Instances =====================
    def upsert_instance(self, inst: Instance) -> None:
        with self._cursor(commit=True) as cur:
            cur.execute(
                """
                INSERT INTO instances (instance_id, origin_id, url, kind, status_code,
                                       technologies, language, market, first_seen, last_checked,
                                       resume_token, active, priority, capture_method)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (instance_id) DO UPDATE SET
                    last_checked=EXCLUDED.last_checked,
                    status_code=EXCLUDED.status_code,
                    technologies=EXCLUDED.technologies,
                    resume_token=EXCLUDED.resume_token,
                    active=EXCLUDED.active,
                    capture_method=EXCLUDED.capture_method
                """,
                (
                    inst.instance_id, inst.origin_id, inst.url, inst.kind, inst.status_code,
                    Json(inst.technologies), inst.language, inst.market, inst.first_seen,
                    inst.last_checked, inst.resume_token, inst.active, inst.priority,
                    inst.capture_method,
                ),
            )

    def get_instances(self, origin_id: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._cursor() as cur:
            if origin_id:
                cur.execute(
                    "SELECT * FROM instances WHERE origin_id=%s AND active=TRUE ORDER BY url",
                    (origin_id,),
                )
            else:
                cur.execute("SELECT * FROM instances WHERE active=TRUE ORDER BY url")
            return [dict(r) for r in cur.fetchall()]

    # ===================== Branches =====================
    def upsert_branch(self, b: Branch) -> None:
        with self._cursor(commit=True) as cur:
            cur.execute(
                """
                INSERT INTO branches (branch_id, instance_id, url, kind, capture_method,
                                      etag, last_modified, first_seen, last_checked,
                                      last_collected, resume_token, active, priority,
                                      events_count, leads_count, health_status)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (branch_id) DO UPDATE SET
                    last_checked=EXCLUDED.last_checked,
                    last_collected=EXCLUDED.last_collected,
                    resume_token=EXCLUDED.resume_token,
                    active=EXCLUDED.active,
                    capture_method=EXCLUDED.capture_method,
                    etag=EXCLUDED.etag,
                    events_count=branches.events_count,
                    leads_count=branches.leads_count,
                    health_status=branches.health_status
                """,
                (
                    b.branch_id, b.instance_id, b.url, b.kind, b.capture_method,
                    b.etag, b.last_modified, b.first_seen, b.last_checked, b.last_collected,
                    b.resume_token, b.active, b.priority, b.events_count, b.leads_count,
                    b.health_status,
                ),
            )

    def get_branches(self, instance_id: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._cursor() as cur:
            if instance_id:
                cur.execute(
                    "SELECT * FROM branches WHERE instance_id=%s AND active=TRUE ORDER BY url",
                    (instance_id,),
                )
            else:
                cur.execute("SELECT * FROM branches WHERE active=TRUE ORDER BY url")
            return [dict(r) for r in cur.fetchall()]

    # ===================== Endpoints =====================
    def upsert_endpoint(self, e: Endpoint) -> None:
        with self._cursor(commit=True) as cur:
            cur.execute(
                """
                INSERT INTO endpoints (endpoint_id, branch_id, url, etag, last_modified,
                                       last_collected, next_collect, collect_interval_seconds,
                                       active, priority, fingerprint, consecutive_failures)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (endpoint_id) DO UPDATE SET
                    etag=EXCLUDED.etag,
                    last_modified=EXCLUDED.last_modified,
                    last_collected=EXCLUDED.last_collected,
                    next_collect=EXCLUDED.next_collect,
                    active=EXCLUDED.active,
                    fingerprint=EXCLUDED.fingerprint,
                    consecutive_failures=EXCLUDED.consecutive_failures
                """,
                (
                    e.endpoint_id, e.branch_id, e.url, e.etag, e.last_modified,
                    e.last_collected, e.next_collect, e.collect_interval_seconds,
                    e.active, e.priority, e.fingerprint, e.consecutive_failures,
                ),
            )

    def get_endpoints(self, branch_id: Optional[str] = None,
                      due_only: bool = False) -> List[Dict[str, Any]]:
        with self._cursor() as cur:
            if branch_id and due_only:
                cur.execute(
                    """
                    SELECT * FROM endpoints
                    WHERE branch_id=%s AND active=TRUE
                      AND (next_collect IS NULL OR next_collect <= NOW())
                    ORDER BY next_collect
                    """,
                    (branch_id,),
                )
            elif branch_id:
                cur.execute(
                    "SELECT * FROM endpoints WHERE branch_id=%s AND active=TRUE ORDER BY url",
                    (branch_id,),
                )
            elif due_only:
                cur.execute(
                    """
                    SELECT * FROM endpoints
                    WHERE active=TRUE
                      AND (next_collect IS NULL OR next_collect <= NOW())
                    ORDER BY next_collect
                    """,
                )
            else:
                cur.execute("SELECT * FROM endpoints WHERE active=TRUE ORDER BY url")
            return [dict(r) for r in cur.fetchall()]

    def get_due_endpoints(self, limit: int = 100) -> List[Dict[str, Any]]:
        """إرجاع نقاط الالتقاط المستحقة للجمع (للجدولة المستمرة)."""
        with self._cursor() as cur:
            cur.execute(
                """
                SELECT e.*, b.instance_id, i.origin_id
                FROM endpoints e
                JOIN branches b ON e.branch_id = b.branch_id
                JOIN instances i ON b.instance_id = i.instance_id
                WHERE e.active=TRUE AND b.active=TRUE AND i.active=TRUE
                  AND (e.next_collect IS NULL OR e.next_collect <= NOW())
                ORDER BY e.next_collect
                LIMIT %s
                """,
                (limit,),
            )
            return [dict(r) for r in cur.fetchall()]

    # ===================== Collected Events =====================
    def insert_event(self, ev: CollectedEvent) -> bool:
        """إدراج حدث مع منع التكرار (idempotency). يعيد True إذا أُدرج فعلياً."""
        if not ev.content_hash and ev.payload:
            ev.content_hash = content_hash(json.dumps(ev.payload, sort_keys=True))
        with self._cursor(commit=True) as cur:
            cur.execute(
                """
                INSERT INTO collected_events (event_id, source_origin, source_instance,
                                              source_branch, source_endpoint, connector_key,
                                              collected_at, payload, raw_url, language,
                                              fingerprint, content_hash, processed)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (raw_url, fingerprint) DO NOTHING
                RETURNING event_id
                """,
                (
                    ev.event_id, ev.source_origin, ev.source_instance, ev.source_branch,
                    ev.source_endpoint, ev.connector_key, ev.collected_at, Json(ev.payload),
                    ev.raw_url, ev.language, ev.fingerprint, ev.content_hash, ev.processed,
                ),
            )
            return cur.fetchone() is not None

    def get_recent_events(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._cursor() as cur:
            cur.execute(
                "SELECT * FROM collected_events ORDER BY collected_at DESC LIMIT %s",
                (limit,),
            )
            return [dict(r) for r in cur.fetchall()]

    def get_unprocessed_events(self, limit: int = 100) -> List[Dict[str, Any]]:
        with self._cursor() as cur:
            cur.execute(
                """
                SELECT * FROM collected_events
                WHERE processed=FALSE
                ORDER BY collected_at ASC
                LIMIT %s
                """,
                (limit,),
            )
            return [dict(r) for r in cur.fetchall()]

    def mark_event_processed(self, event_id: str) -> None:
        with self._cursor(commit=True) as cur:
            cur.execute(
                "UPDATE collected_events SET processed=TRUE, processed_at=NOW() WHERE event_id=%s",
                (event_id,),
            )

    # ===================== Qualified Leads =====================
    def upsert_lead(self, lead: QualifiedLead) -> Dict[str, Any]:
        errors = lead.validate()
        if errors:
            raise ValueError(f"lead validation failed: {errors}")
        with self._cursor(commit=True) as cur:
            cur.execute(
                """
                INSERT INTO qualified_leads (lead_id, owner_name, business_name, business_type,
                                             country, language, service_key, service_name,
                                             evidence_quote, source_url, published_at,
                                             discovered_at, relationship_proof, contact_channels,
                                             quality_score, confidence, qualification_reasons,
                                             status, missing_review, producing_sources,
                                             source_origin, created_at, updated_at)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (lead_id) DO UPDATE SET
                    status=EXCLUDED.status,
                    quality_score=EXCLUDED.quality_score,
                    confidence=EXCLUDED.confidence,
                    qualification_reasons=EXCLUDED.qualification_reasons,
                    missing_review=EXCLUDED.missing_review,
                    producing_sources=EXCLUDED.producing_sources,
                    updated_at=NOW()
                RETURNING *
                """,
                (
                    lead.lead_id, lead.owner_name, lead.business_name, lead.business_type,
                    lead.country, lead.language, lead.service_key, lead.service_name,
                    lead.evidence_quote, lead.source_url, lead.published_at, lead.discovered_at,
                    lead.relationship_proof, Json(lead.contact_channels), lead.quality_score,
                    lead.confidence, Json(lead.qualification_reasons), lead.status,
                    Json(lead.missing_review), Json(lead.producing_sources), lead.source_origin,
                    lead.created_at, lead.updated_at,
                ),
            )
            return dict(cur.fetchone())

    def get_leads(self, status: Optional[str] = None, limit: int = 100,
                  country: Optional[str] = None,
                  service_key: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._cursor() as cur:
            query = "SELECT * FROM qualified_leads WHERE 1=1"
            params: List[Any] = []
            if status:
                query += " AND status=%s"
                params.append(status)
            if country:
                query += " AND country=%s"
                params.append(country)
            if service_key:
                query += " AND service_key=%s"
                params.append(service_key)
            query += " ORDER BY discovered_at DESC LIMIT %s"
            params.append(limit)
            cur.execute(query, tuple(params))
            return [dict(r) for r in cur.fetchall()]

    def get_lead(self, lead_id: str) -> Optional[Dict[str, Any]]:
        with self._cursor() as cur:
            cur.execute("SELECT * FROM qualified_leads WHERE lead_id=%s", (lead_id,))
            r = cur.fetchone()
            return dict(r) if r else None

    def update_lead_status(self, lead_id: str, status: str) -> bool:
        valid_statuses = ("new", "under_review", "contacted", "excluded")
        if status not in valid_statuses:
            return False
        with self._cursor(commit=True) as cur:
            cur.execute(
                "UPDATE qualified_leads SET status=%s, updated_at=NOW() WHERE lead_id=%s",
                (status, lead_id),
            )
            return cur.rowcount > 0

    # ===================== Pipeline State (resume tokens) =====================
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

    # ===================== Service Health =====================
    def upsert_health(self, service_name: str, status: str,
                      latency_ms: Optional[int] = None,
                      error_message: Optional[str] = None,
                      metadata: Optional[Dict[str, Any]] = None) -> None:
        with self._cursor(commit=True) as cur:
            cur.execute(
                """
                INSERT INTO service_health (service_name, status, last_check,
                                            latency_ms, error_message, metadata)
                VALUES (%s,%s,NOW(),%s,%s,%s)
                ON CONFLICT (service_name) DO UPDATE SET
                    status=EXCLUDED.status,
                    last_check=NOW(),
                    latency_ms=EXCLUDED.latency_ms,
                    error_message=EXCLUDED.error_message,
                    metadata=EXCLUDED.metadata
                """,
                (service_name, status, latency_ms, error_message,
                 Json(metadata or {})),
            )

    def get_health(self) -> List[Dict[str, Any]]:
        with self._cursor() as cur:
            cur.execute("SELECT * FROM service_health ORDER BY service_name")
            return [dict(r) for r in cur.fetchall()]

    # ===================== Stats =====================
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
            cur.execute("SELECT COUNT(*) AS c FROM collected_events WHERE processed=FALSE")
            unprocessed = cur.fetchone()["c"]
            cur.execute("SELECT COUNT(*) AS c FROM qualified_leads")
            leads = cur.fetchone()["c"]
            cur.execute(
                "SELECT status, COUNT(*) AS c FROM qualified_leads GROUP BY status"
            )
            lead_status = {r["status"]: r["c"] for r in cur.fetchall()}
            cur.execute(
                "SELECT service_key, COUNT(*) AS c FROM qualified_leads GROUP BY service_key"
            )
            leads_by_service = {r["service_key"]: r["c"] for r in cur.fetchall()}
        return {
            "origins": origins,
            "instances": instances,
            "branches": branches,
            "endpoints": endpoints,
            "collected_events": events,
            "unprocessed_events": unprocessed,
            "qualified_leads": leads,
            "leads_by_status": lead_status,
            "leads_by_service": leads_by_service,
        }
