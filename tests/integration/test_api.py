"""ILDE — اختبارات التكامل لواجهة API مع متجر وهمي."""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "services", "orchestrator"))

import pytest
from fastapi.testclient import TestClient

try:
    from app import app
except ImportError:
    from services.orchestrator.app import app

from contracts import Origin, Instance, Branch, Endpoint, CollectedEvent, QualifiedLead


class FakeStore:
    def __init__(self):
        self.origins = {}
        self.instances = {}
        self.branches = {}
        self.endpoints = {}
        self.events = []
        self.leads = {}
        self.health = {}

    def upsert_origin(self, o):
        self.origins[o.origin_id] = o.to_dict()

    def get_origins(self, active_only=True):
        return list(self.origins.values())

    def get_origin(self, origin_id):
        return self.origins.get(origin_id)

    def get_origin_by_domain(self, domain):
        for o in self.origins.values():
            if o["domain"] == domain:
                return o
        return None

    def upsert_instance(self, inst):
        self.instances[inst.instance_id] = inst.to_dict()

    def get_instances(self, origin_id=None):
        items = list(self.instances.values())
        if origin_id:
            items = [i for i in items if i["origin_id"] == origin_id]
        return items

    def upsert_branch(self, b):
        self.branches[b.branch_id] = b.to_dict()

    def get_branches(self, instance_id=None):
        items = list(self.branches.values())
        if instance_id:
            items = [b for b in items if b["instance_id"] == instance_id]
        return items

    def upsert_endpoint(self, e):
        self.endpoints[e.endpoint_id] = e.to_dict()

    def get_endpoints(self, branch_id=None, due_only=False):
        items = list(self.endpoints.values())
        if branch_id:
            items = [e for e in items if e["branch_id"] == branch_id]
        return items

    def get_due_endpoints(self, limit=100):
        return list(self.endpoints.values())[:limit]

    def insert_event(self, ev):
        self.events.append(ev.to_dict())
        return True

    def get_recent_events(self, limit=50):
        return list(self.events)[-limit:]

    def get_unprocessed_events(self, limit=100):
        return [e for e in self.events if not e["processed"]][:limit]

    def mark_event_processed(self, event_id):
        pass

    def upsert_lead(self, lead):
        errors = lead.validate()
        if errors:
            raise ValueError(errors)
        self.leads[lead.lead_id] = lead.to_dict()
        return lead.to_dict()

    def get_leads(self, status=None, limit=100, country=None, service_key=None):
        items = list(self.leads.values())
        if status:
            items = [l for l in items if l["status"] == status]
        if country:
            items = [l for l in items if l["country"] == country]
        if service_key:
            items = [l for l in items if l["service_key"] == service_key]
        return items[:limit]

    def get_lead(self, lead_id):
        return self.leads.get(lead_id)

    def update_lead_status(self, lead_id, status):
        if lead_id in self.leads:
            self.leads[lead_id]["status"] = status
            return True
        return False

    def set_state(self, key, value):
        pass

    def get_state(self, key):
        return None

    def upsert_health(self, service_name, status, latency_ms=None, error_message=None, metadata=None):
        self.health[service_name] = {"service_name": service_name, "status": status}

    def get_health(self):
        return list(self.health.values())

    def stats(self):
        return {
            "origins": len(self.origins),
            "instances": len(self.instances),
            "branches": len(self.branches),
            "endpoints": len(self.endpoints),
            "collected_events": len(self.events),
            "qualified_leads": len(self.leads),
            "leads_by_status": {},
            "leads_by_service": {},
        }


@pytest.fixture
def client(monkeypatch):
    import app as app_module
    fake = FakeStore()
    app_module.store = fake
    app_module._store_ready = True
    return TestClient(app_module.app), fake


def test_health(client):
    test_client, _ = client
    r = test_client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] in ("healthy", "degraded")


def test_policies(client):
    test_client, _ = client
    r = test_client.get("/policies/services")
    assert r.status_code == 200
    keys = [s["key"] for s in r.json()]
    assert len(keys) == 3


def test_create_origin(client):
    test_client, fake = client
    r = test_client.post("/origins", json={
        "domain": "example.com",
        "homepage_url": "https://example.com",
        "language": "en",
        "market": "US",
    })
    assert r.status_code == 200
    assert r.json()["domain"] == "example.com"

    # تكرار النطاق يُرفض
    r2 = test_client.post("/origins", json={
        "domain": "example.com",
        "homepage_url": "https://example.com",
    })
    assert r2.status_code == 409

    # قائمة الأصول
    r3 = test_client.get("/origins")
    assert any(o["domain"] == "example.com" for o in r3.json())


def test_create_lead_and_status(client):
    test_client, fake = client
    lead = QualifiedLead(
        business_name="مطعم تجريبي",
        country="US",
        language="ar",
        service_key="website_ecommerce_development",
        service_name="Website & E-commerce Development",
        evidence_quote="نحتاج تصميم موقع",
        source_url="https://example.com/contact",
        relationship_proof="صاحب النشاط",
        contact_channels=[{"type": "email", "value": "info@example.com", "source": "contact page"}],
    )
    fake.upsert_lead(lead)
    r = test_client.get("/leads?status=new")
    assert r.status_code == 200
    assert any(l["business_name"] == "مطعم تجريبي" for l in r.json())

    # تحديث الحالة
    r2 = test_client.patch("/leads/any-id/status", json={"status": "contacted"})
    # lead id won't match, expect 404
    assert r2.status_code == 404


def test_stats(client):
    test_client, _ = client
    r = test_client.get("/stats")
    assert r.status_code == 200
    s = r.json()
    assert "qualified_leads" in s
    assert "collected_events" in s


def test_create_and_list_events(client):
    test_client, fake = client
    ev = CollectedEvent(
        source_origin="o1",
        source_instance="i1",
        source_branch="b1",
        source_endpoint="ep1",
        connector_key="rss",
        raw_url="https://example.com/page",
        payload={"text": "test"},
        language="en",
        fingerprint="fp",
    )
    fake.insert_event(ev)
    r = test_client.get("/events")
    assert r.status_code == 200
    assert len(r.json()) >= 1
