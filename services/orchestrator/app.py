"""ILDE — واجهة برمجة التطبيقات الخلفية (FastAPI) وطبقة التكامل."""

from __future__ import annotations

import asyncio
import json
import os
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

try:
    from .models import (
        Origin, Instance, Branch, Endpoint, CollectedEvent, QualifiedLead,
        now_iso, new_id,
    )
    from .store import ILDEStore
    from .bus import EventBus
    from .policy import PolicyManager
except ImportError:  # जब आयात كم'unité أعلى مستوى (الاختبارات)
    from models import (
        Origin, Instance, Branch, Endpoint, CollectedEvent, QualifiedLead,
        now_iso, new_id,
    )
    from store import ILDEStore
    from bus import EventBus
    from policy import PolicyManager

app = FastAPI(title="ILDE — Independent Lead Discovery Engine", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

store = None
try:
    store = ILDEStore()
except Exception:  # قاعدة البيانات غير متاحة في بيئة الاختبار الفورية
    store = None
bus = EventBus()
policy = PolicyManager()

_bus_ready = False


@app.on_event("startup")
async def startup():
    global _bus_ready
    try:
        await bus.connect()
        _bus_ready = True
    except Exception:  # NATS قد لا يكون شغّلاً في بيئة التطوير الفورية
        _bus_ready = False


@app.on_event("shutdown")
async def shutdown():
    await bus.close()


# ---------------------- نماذج الطلب/الرد ----------------------


class OriginIn(BaseModel):
    domain: str
    homepage_url: str
    technologies: List[str] = []
    language: Optional[str] = None
    market: Optional[str] = None
    priority: int = 5


class BranchIn(BaseModel):
    instance_id: str
    url: str
    kind: str = "page"
    capture_method: Optional[str] = None


class EndpointIn(BaseModel):
    branch_id: str
    url: str


class LeadIn(BaseModel):
    owner_name: Optional[str] = None
    business_name: str
    business_type: str
    country: str
    language: str
    service_key: str
    service_name: str
    evidence_quote: str
    source_url: str
    published_at: Optional[str] = None
    relationship_proof: str
    contact_channels: List[Dict[str, str]] = []
    quality_score: float = 0.0
    confidence: str = "medium"
    qualification_reasons: List[str] = []
    producing_sources: List[str] = []


class LeadStatus(BaseModel):
    status: str


# ---------------------- الصحة ----------------------


@app.get("/health")
async def health():
    nats_health = await bus.health()
    return {
        "service": "ilde-orchestrator",
        "status": "healthy",
        "nats": nats_health,
        "store": "postgresql",
    }


# ---------------------- السياسات ----------------------


@app.get("/policies")
async def get_policies():
    return policy.to_public()


@app.get("/policies/services")
async def get_services():
    data = policy.services()
    return data.get("services", data)


# ---------------------- الأصول (Origins) ----------------------


@app.get("/origins")
async def list_origins():
    return store.get_origins()


@app.post("/origins")
async def create_origin(data: OriginIn):
    o = Origin(
        origin_id=new_id(),
        domain=data.domain,
        homepage_url=data.homepage_url,
        technologies=data.technologies,
        language=data.language,
        market=data.market,
        priority=data.priority,
    )
    store.upsert_origin(o)
    return o.to_dict()


@app.get("/origins/{origin_id}")
async def get_origin(origin_id: str):
    o = store.get_origin(origin_id)
    if not o:
        raise HTTPException(status_code=404, detail="origin not found")
    return o


# ---------------------- الفروع (Instances / Branches / Endpoints) ----------------------


@app.get("/instances")
async def list_instances(origin_id: Optional[str] = None):
    return store.get_instances(origin_id)


@app.post("/instances")
async def create_instance(data: BranchIn):
    inst = Instance(
        instance_id=new_id(),
        origin_id=data.instance_id,
        url=data.url,
        kind=data.kind,
    )
    store.upsert_instance(inst)
    return inst.to_dict()


@app.get("/branches")
async def list_branches(instance_id: Optional[str] = None):
    return store.get_branches(instance_id)


@app.post("/branches")
async def create_branch(data: BranchIn):
    b = Branch(
        branch_id=new_id(),
        instance_id=data.instance_id,
        url=data.url,
        kind=data.kind,
        capture_method=data.capture_method,
    )
    store.upsert_branch(b)
    return b.to_dict()


@app.get("/endpoints")
async def list_endpoints(branch_id: Optional[str] = None):
    return store.get_endpoints(branch_id)


@app.post("/endpoints")
async def create_endpoint(data: EndpointIn):
    e = Endpoint(
        endpoint_id=new_id(),
        branch_id=data.branch_id,
        url=data.url,
    )
    store.upsert_endpoint(e)
    return e.to_dict()


# ---------------------- الأحداث المجمّعة ----------------------


@app.get("/events")
async def list_events(limit: int = 50):
    return store.get_recent_events(limit=limit)


@app.post("/events")
async def ingest_event(ev: CollectedEvent):
    inserted = store.insert_event(ev)
    if _bus_ready:
        await bus.publish_event(ev)
    return {"inserted": inserted, "event": ev.to_dict()}


# ---------------------- الفرص المؤهلة ----------------------


@app.get("/leads")
async def list_leads(status: Optional[str] = None, limit: int = 100):
    return store.get_leads(status=status, limit=limit)


@app.post("/leads")
async def create_lead(data: LeadIn):
    lead = QualifiedLead(
        lead_id=new_id(),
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
        discovered_at=now_iso(),
        relationship_proof=data.relationship_proof,
        contact_channels=data.contact_channels,
        quality_score=data.quality_score,
        confidence=data.confidence,
        qualification_reasons=data.qualification_reasons,
        producing_sources=data.producing_sources,
    )
    store.upsert_lead(lead)
    if _bus_ready:
        await bus.publish_lead(lead)
    return lead.to_dict()


@app.get("/leads/{lead_id}")
async def get_lead(lead_id: str):
    lead = store.get_lead(lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="lead not found")
    return lead


@app.patch("/leads/{lead_id}/status")
async def update_lead_status(lead_id: str, data: LeadStatus):
    ok = store.update_lead_status(lead_id, data.status)
    if not ok:
        raise HTTPException(status_code=404, detail="lead not found")
    return {"lead_id": lead_id, "status": data.status}


# ---------------------- الإحصائيات ----------------------


@app.get("/stats")
async def stats():
    return store.stats()


# ---------------------- اكتشاف مُحاكى (للتحقق من التكامل) ----------------------


@app.post("/discovery/simulate")
async def simulate_discovery(background: BackgroundTasks):
    """ينشئ أصلاً وفرعاً ورقم導入 ون evento収集 وفرصة مؤهلة للتحقق من تدفق البيانات."""
    o = Origin(
        origin_id=new_id(),
        domain="example-bakery.com",
        homepage_url="https://example-bakery.com",
        technologies=["WordPress", "PHP"],
        language="en",
        market="US",
    )
    store.upsert_origin(o)

    inst = Instance(instance_id=new_id(), origin_id=o.origin_id,
                    url="https://example-bakery.com", kind="root")
    store.upsert_instance(inst)

    b = Branch(branch_id=new_id(), instance_id=inst.instance_id,
               url="https://example-bakery.com/contact", kind="page",
               capture_method="adaptive_scrape")
    store.upsert_branch(b)

    e = Endpoint(endpoint_id=new_id(), branch_id=b.branch_id,
                 url="https://example-bakery.com/contact")
    store.upsert_endpoint(e)

    ev = CollectedEvent(
        event_id=new_id(),
        source_origin=o.origin_id,
        source_instance=inst.instance_id,
        source_branch=b.branch_id,
        source_endpoint=e.endpoint_id,
        connector_key="fallback_adaptive",
        collected_at=now_iso(),
        payload={"text": "Looking for a website developer for our bakery"},
        raw_url=e.url,
        language="en",
        fingerprint="fp-1",
    )
    store.insert_event(ev)
    if _bus_ready:
        await bus.publish_event(ev)
        await bus.publish_discovery({"domain": o.domain, "origin_id": o.origin_id})

    lead = QualifiedLead(
        lead_id=new_id(),
        owner_name="John Doe",
        business_name="Example Bakery",
        business_type="bakery",
        country="US",
        language="en",
        service_key="website_ecommerce_development",
        service_name="Website & E-commerce Development",
        evidence_quote="Looking for a website developer for our bakery",
        source_url=e.url,
        published_at=now_iso(),
        relationship_proof="Owner listed on contact page",
        contact_channels=[{"type": "email", "value": "info@example-bakery.com", "source": "contact page"}],
        quality_score=0.85,
        confidence="high",
        qualification_reasons=["small business owner", "explicit need for website", "US market"],
        producing_sources=[e.url],
    )
    store.upsert_lead(lead)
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
