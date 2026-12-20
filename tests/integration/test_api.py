"""ILDE — اختبارات التكامل لواجهة API الخلفية (مع متجر وهمي)."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "services", "orchestrator"))

from models import Origin, QualifiedLead  # noqa: E402


def test_health(client):
    test_client, _ = client
    r = test_client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "healthy"


def test_policies(client):
    test_client, _ = client
    r = test_client.get("/policies/services")
    assert r.status_code == 200
    svc = r.json()
    keys = [s["key"] for s in svc["enabled"]]
    assert "ai_agents_intelligent_assistants" in keys
    assert "business_automation_systems" in keys
    assert "website_ecommerce_development" in keys
    assert len(svc["enabled"]) == 3


def test_create_and_list_origin(client):
    test_client, fake = client
    o = Origin(origin_id="o-test", domain="example.com", homepage_url="https://example.com", language="en", market="US")
    fake.upsert_origin(o)
    r = test_client.get("/origins")
    assert r.status_code == 200
    assert any(x["domain"] == "example.com" for x in r.json())


def test_create_lead_and_status(client):
    test_client, fake = client
    lead = QualifiedLead(
        lead_id="l-test",
        business_name="مطعم تجريبي",
        business_type="مطعم",
        country="US",
        language="ar",
        service_key="website_ecommerce_development",
        service_name="Website & E-commerce Development",
        evidence_quote="نحتاج تصميم موقع للمطعم",
        source_url="https://example.com/contact",
        relationship_proof="صاحب النشاط",
        status="new",
    )
    fake.upsert_lead(lead)
    r = test_client.get("/leads?status=new")
    assert r.status_code == 200
    leads = r.json()
    assert any(l["business_name"] == "مطعم تجريبي" for l in leads)

    # تحديث الحالة
    r2 = test_client.patch("/leads/l-test/status", json={"status": "contacted"})
    assert r2.status_code == 200
    r3 = test_client.get("/leads?status=contacted")
    assert any(l["lead_id"] == "l-test" for l in r3.json())


def test_stats(client):
    test_client, fake = client
    r = test_client.get("/stats")
    assert r.status_code == 200
    stats = r.json()
    assert "qualified_leads" in stats
    assert "collected_events" in stats
