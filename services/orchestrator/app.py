"""ILDE — واجهة برمجة التطبيقات الخلفية (FastAPI) وطبقة التكامل المركزية."""

from __future__ import annotations

import asyncio
import json
import os
import time
from typing import Any, Dict, List, Optional

import httpx
from fastapi import FastAPI, HTTPException, BackgroundTasks, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

try:
    from .contracts import (
        Origin, Instance, Branch, Endpoint, CollectedEvent, QualifiedLead,
        now_iso, content_hash, VALID_SERVICE_KEYS,
    )
    from .store import ILDEStore
    from .bus import EventBus
    from .policy import PolicyManager
except ImportError:  # عند الاستيراد كوحدة أعلى مستوى (الاختبارات)
    from contracts import (
        Origin, Instance, Branch, Endpoint, CollectedEvent, QualifiedLead,
        now_iso, content_hash, VALID_SERVICE_KEYS,
    )
    from store import ILDEStore
    from bus import EventBus
    from policy import PolicyManager

app = FastAPI(title="ILDE — Independent Lead Discovery Engine", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

store: Optional[ILDEStore] = None
bus = EventBus()
policy = PolicyManager()

_bus_ready = False
_store_ready = False


@app.on_event("startup")
async def startup():
    global _bus_ready, _store_ready, store
    try:
        store = ILDEStore()
        _store_ready = True
    except Exception as e:
        print(f"[WARN] PostgreSQL unavailable: {e}")
        store = None
        _store_ready = False
    try:
        await bus.connect()
        _bus_ready = True
    except Exception as e:
        print(f"[WARN] NATS unavailable: {e}")
        _bus_ready = False


@app.on_event("shutdown")
async def shutdown():
    await bus.close()


# ---------------------- نماذج الطلب/الرد ----------------------


class OriginIn(BaseModel):
    domain: str = Field(..., min_length=1)
    homepage_url: str = Field(..., min_length=1)
    technologies: List[str] = []
    language: Optional[str] = None
    market: Optional[str] = None
    priority: int = 5


class InstanceIn(BaseModel):
    origin_id: str
    url: str
    kind: str = "subdomain"
    capture_method: Optional[str] = None


class BranchIn(BaseModel):
    instance_id: str
    url: str
    kind: str = "page"
    capture_method: Optional[str] = None


class EndpointIn(BaseModel):
    branch_id: str
    url: str
    collect_interval_seconds: int = 3600


class EventIn(BaseModel):
    source_origin: str
    source_instance: str
    source_branch: str
    source_endpoint: str
    connector_key: str
    payload: Dict[str, Any] = {}
    raw_url: str
    language: Optional[str] = None
    fingerprint: Optional[str] = None


class LeadIn(BaseModel):
    owner_name: Optional[str] = None
    business_name: str = Field(..., min_length=1)
    business_type: str = ""
    country: str = Field(..., min_length=1)
    language: str = Field(..., min_length=1)
    service_key: str = Field(..., min_length=1)
    service_name: str = Field(..., min_length=1)
    evidence_quote: str = Field(..., min_length=1)
    source_url: str = Field(..., min_length=1)
    published_at: Optional[str] = None
    relationship_proof: str = Field(..., min_length=1)
    contact_channels: List[Dict[str, str]] = []
    quality_score: float = 0.0
    confidence: str = "medium"
    qualification_reasons: List[str] = []
    producing_sources: List[str] = []
    source_origin: Optional[str] = None


class LeadStatus(BaseModel):
    status: str


class HealthCheckIn(BaseModel):
    service_name: str
    status: str
    latency_ms: Optional[int] = None
    error_message: Optional[str] = None
    metadata: Dict[str, Any] = {}


# ---------------------- Dependencies ----------------------


def require_store():
    if not _store_ready or store is None:
        raise HTTPException(status_code=503, detail="PostgreSQL store unavailable")
    return store


# ---------------------- الصحة ----------------------


@app.get("/health")
async def health():
    results: Dict[str, Any] = {
        "service": "ilde-orchestrator",
        "status": "healthy",
        "store": "postgresql",
        "nats": await bus.health(),
        "components": {},
    }
    overall = "healthy"
    if store:
        try:
            s = store.stats()
            results["components"]["postgres"] = "healthy"
            results["stats"] = s
        except Exception as e:
            results["components"]["postgres"] = f"degraded: {e}"
            overall = "degraded"
    else:
        results["components"]["postgres"] = "down"
        overall = "degraded"
    if not _bus_ready:
        results["components"]["nats"] = "down"
        overall = "degraded"
    results["status"] = overall
    return results


# ---------------------- السياسات ----------------------


@app.get("/policies")
async def get_policies():
    return policy.to_public()


@app.get("/policies/services")
async def get_services():
    data = policy.services()
    return data.get("services", {}).get("enabled", [])


@app.post("/policies/reload")
async def reload_policies():
    policy.reload()
    return {"status": "reloaded"}


# ---------------------- الأصول (Origins) ----------------------


@app.get("/origins")
async def list_origins(active_only: bool = True):
    st = require_store()
    return st.get_origins(active_only=active_only)


@app.post("/origins")
async def create_origin(data: OriginIn):
    st = require_store()
    # التحقق من الاستبعادات
    if policy.is_platform_excluded(data.domain):
        raise HTTPException(status_code=400, detail="domain excluded by policy")
    if data.market and policy.is_market_excluded(data.market):
        raise HTTPException(status_code=400, detail="market excluded by policy")
    if data.language and policy.is_language_excluded(data.language):
        raise HTTPException(status_code=400, detail="language excluded by policy")
    existing = st.get_origin_by_domain(data.domain)
    if existing:
        raise HTTPException(status_code=409, detail="origin already exists")
    o = Origin(
        domain=data.domain,
        homepage_url=data.homepage_url,
        technologies=data.technologies,
        language=data.language,
        market=data.market,
        priority=data.priority,
    )
    st.upsert_origin(o)
    return o.to_dict()


@app.get("/origins/{origin_id}")
async def get_origin(origin_id: str):
    st = require_store()
    o = st.get_origin(origin_id)
    if not o:
        raise HTTPException(status_code=404, detail="origin not found")
    return o


# ---------------------- الفروع (Instances / Branches / Endpoints) ----------------------


@app.get("/instances")
async def list_instances(origin_id: Optional[str] = None):
    st = require_store()
    return st.get_instances(origin_id=origin_id)


@app.post("/instances")
async def create_instance(data: InstanceIn):
    st = require_store()
    inst = Instance(
        origin_id=data.origin_id,
        url=data.url,
        kind=data.kind,
        capture_method=data.capture_method,
    )
    st.upsert_instance(inst)
    return inst.to_dict()


@app.get("/branches")
async def list_branches(instance_id: Optional[str] = None):
    st = require_store()
    return st.get_branches(instance_id=instance_id)


@app.post("/branches")
async def create_branch(data: BranchIn):
    st = require_store()
    b = Branch(
        instance_id=data.instance_id,
        url=data.url,
        kind=data.kind,
        capture_method=data.capture_method,
    )
    st.upsert_branch(b)
    return b.to_dict()


@app.get("/endpoints")
async def list_endpoints(branch_id: Optional[str] = None,
                         due_only: bool = False):
    st = require_store()
    return st.get_endpoints(branch_id=branch_id, due_only=due_only)


@app.get("/endpoints/due")
async def list_due_endpoints(limit: int = 100):
    st = require_store()
    return st.get_due_endpoints(limit=limit)


@app.post("/endpoints")
async def create_endpoint(data: EndpointIn):
    st = require_store()
    e = Endpoint(
        branch_id=data.branch_id,
        url=data.url,
        collect_interval_seconds=data.collect_interval_seconds,
    )
    st.upsert_endpoint(e)
    return e.to_dict()


# ---------------------- الأحداث المجمعة ----------------------


@app.get("/events")
async def list_events(limit: int = 50):
    st = require_store()
    return st.get_recent_events(limit=limit)


@app.get("/events/unprocessed")
async def list_unprocessed_events(limit: int = 100):
    st = require_store()
    return st.get_unprocessed_events(limit=limit)


@app.post("/events")
async def ingest_event(ev: EventIn):
    st = require_store()
    event = CollectedEvent(
        source_origin=ev.source_origin,
        source_instance=ev.source_instance,
        source_branch=ev.source_branch,
        source_endpoint=ev.source_endpoint,
        connector_key=ev.connector_key,
        payload=ev.payload,
        raw_url=ev.raw_url,
        language=ev.language,
        fingerprint=ev.fingerprint or content_hash(ev.raw_url),
    )
    inserted = st.insert_event(event)
    if inserted and _bus_ready:
        await bus.publish_event(event)
    return {"inserted": inserted, "event": event.to_dict()}


@app.patch("/events/{event_id}/processed")
async def mark_event_processed(event_id: str):
    st = require_store()
    st.mark_event_processed(event_id)
    if _bus_ready:
        await bus.publish_processing({"event_id": event_id, "status": "processed"})
    return {"event_id": event_id, "processed": True}


# ---------------------- الفرص المؤهلة ----------------------


@app.get("/leads")
async def list_leads(status: Optional[str] = None, limit: int = 100,
                     country: Optional[str] = None,
                     service_key: Optional[str] = None):
    st = require_store()
    return st.get_leads(status=status, limit=limit, country=country, service_key=service_key)


@app.post("/leads")
async def create_lead(data: LeadIn):
    st = require_store()
    lead = QualifiedLead(
        owner_name=data.owner_name,
        business_name=data.business_name,
        business_type=data.business_type,
        country=data.country,
        language=data.language,
        service_key=data.service_key,
        service_name=data.service_name,
        evidence_quote=data.evidence_quote,
        source_url=data.source_url,
        published_at=data.published_at,
        relationship_proof=data.relationship_proof,
        contact_channels=data.contact_channels,
        quality_score=data.quality_score,
        confidence=data.confidence,
        qualification_reasons=data.qualification_reasons,
        producing_sources=data.producing_sources,
        source_origin=data.source_origin,
    )
    result = st.upsert_lead(lead)
    if _bus_ready:
        await bus.publish_lead(lead)
    return result


@app.get("/leads/{lead_id}")
async def get_lead(lead_id: str):
    st = require_store()
    lead = st.get_lead(lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="lead not found")
    return lead


@app.patch("/leads/{lead_id}/status")
async def update_lead_status(lead_id: str, data: LeadStatus):
    st = require_store()
    ok = st.update_lead_status(lead_id, data.status)
    if not ok:
        raise HTTPException(status_code=404, detail="lead not found")
    return {"lead_id": lead_id, "status": data.status}


# ---------------------- الإحصائيات ----------------------


@app.get("/stats")
async def stats():
    st = require_store()
    return st.stats()


# ---------------------- مراقبة الصحة ----------------------


@app.post("/health/service")
async def upsert_service_health(data: HealthCheckIn):
    st = require_store()
    st.upsert_health(
        data.service_name, data.status, data.latency_ms,
        data.error_message, data.metadata,
    )
    if _bus_ready:
        await bus.publish_health(data.service_name, data.status, data.latency_ms, data.error_message)
    return {"service": data.service_name, "status": data.status}


@app.get("/health/services")
async def list_service_health():
    st = require_store()
    return st.get_health()


# ---------------------- اكتشاف مُحاكى (للتحقق من التكامل فقط) ----------------------


@app.post("/discovery/simulate")
async def simulate_discovery():
    """ينشئ أصلاً وفرعاً ونقطة التزام وفرصة مؤهلة للتحقق من تدفق البيانات (للاختبار فقط)."""
    st = require_store()
    o = Origin(
        domain="example-bakery.com",
        homepage_url="https://example-bakery.com",
        technologies=["WordPress", "PHP"],
        language="en",
        market="US",
    )
    st.upsert_origin(o)

    inst = Instance(origin_id=o.origin_id, url="https://example-bakery.com",
                    kind="root", capture_method="adaptive")
    st.upsert_instance(inst)

    b = Branch(instance_id=inst.instance_id, url="https://example-bakery.com/contact",
               kind="page", capture_method="adaptive_scrape")
    st.upsert_branch(b)

    e = Endpoint(branch_id=b.branch_id, url="https://example-bakery.com/contact")
    st.upsert_endpoint(e)

    ev = CollectedEvent(
        source_origin=o.origin_id,
        source_instance=inst.instance_id,
        source_branch=b.branch_id,
        source_endpoint=e.endpoint_id,
        connector_key="fallback_adaptive",
        payload={"text": "Looking for a website developer for our bakery"},
        raw_url=e.url,
        language="en",
        fingerprint="fp-sim-1",
    )
    st.insert_event(ev)
    if _bus_ready:
        await bus.publish_event(ev)
        await bus.publish_discovery({"domain": o.domain, "origin_id": o.origin_id})

    lead = QualifiedLead(
        owner_name="John Doe",
        business_name="Example Bakery",
        business_type="bakery",
        country="US",
        language="en",
        service_key="website_ecommerce_development",
        service_name="Website & E-commerce Development",
        evidence_quote="Looking for a website developer for our bakery",
        source_url=e.url,
        relationship_proof="Owner listed on contact page",
        contact_channels=[{"type": "email", "value": "info@example-bakery.com",
                           "source": "contact page"}],
        quality_score=0.85,
        confidence="high",
        qualification_reasons=["small business owner", "explicit need for website", "US market"],
        producing_sources=[e.url],
        source_origin=o.origin_id,
    )
    st.upsert_lead(lead)
    if _bus_ready:
        await bus.publish_lead(lead)

    return {
        "origin": o.to_dict(),
        "instance": inst.to_dict(),
        "branch": b.to_dict(),
        "endpoint": e.to_dict(),
        "event": ev.to_dict(),
        "lead": lead.to_dict(),
    }
