"""ILDE — اختبارات End-to-End مع خدمات Docker الحقيقية.

يتم تخطي هذه الاختبارات إذا لم تكن خدمات Docker متاحة.
"""

import os
import time
import pytest
import httpx

ORCHESTRATOR_URL = os.getenv("ILDE_ORCHESTRATOR_URL", "http://localhost:8000")
DOCKER_AVAILABLE = os.getenv("ILDE_E2E", "0") == "1"


@pytest.mark.skipif(not DOCKER_AVAILABLE, reason="إعداد ILDE_E2E=1 لتشغيل اختبارات E2E مع Docker")
def test_full_discovery_to_lead_flow():
    """اختبار متكامل: اكتشاف أصل → فحص → جمع → استخراج → معالجة → تأهيل → فرصة في اللوحة."""
    import time
    unique_suffix = str(int(time.time()))[-6:]
    domain = f"e2e-bakery-{unique_suffix}.example.com"
    
    # 1. إنشاء أصل
    r = httpx.post(f"{ORCHESTRATOR_URL}/origins", json={
        "domain": domain,
        "homepage_url": f"https://{domain}",
        "language": "en",
        "market": "US",
    }, timeout=10)
    assert r.status_code == 200
    origin = r.json()
    origin_id = origin["origin_id"]

    # 2. إنشاء حالة
    r = httpx.post(f"{ORCHESTRATOR_URL}/instances", json={
        "origin_id": origin_id,
        "url": f"https://{domain}",
        "kind": "root",
    }, timeout=10)
    assert r.status_code == 200
    instance = r.json()

    # 3. إنشاء فرع
    r = httpx.post(f"{ORCHESTRATOR_URL}/branches", json={
        "instance_id": instance["instance_id"],
        "url": f"https://{domain}/contact",
        "kind": "page",
        "capture_method": "adaptive_scrape",
    }, timeout=10)
    assert r.status_code == 200
    branch = r.json()

    # 4. إنشاء نقطة التزام
    r = httpx.post(f"{ORCHESTRATOR_URL}/endpoints", json={
        "branch_id": branch["branch_id"],
        "url": f"https://{domain}/contact",
    }, timeout=10)
    assert r.status_code == 200
    endpoint = r.json()

    # 5. جمع حدث
    r = httpx.post(f"{ORCHESTRATOR_URL}/events", json={
        "source_origin": origin_id,
        "source_instance": instance["instance_id"],
        "source_branch": branch["branch_id"],
        "source_endpoint": endpoint["endpoint_id"],
        "connector_key": "rss_atom",
        "raw_url": f"https://{domain}/contact",
        "payload": {"text": "Looking for a website developer for our bakery"},
        "language": "en",
        "fingerprint": "e2e-fp-1",
    }, timeout=10)
    assert r.status_code == 200
    assert r.json()["inserted"] is True

    # 6. إنشاء فرصة مؤهلة
    r = httpx.post(f"{ORCHESTRATOR_URL}/leads", json={
        "owner_name": "E2E Owner",
        "business_name": "E2E Bakery",
        "business_type": "bakery",
        "country": "US",
        "language": "en",
        "service_key": "website_ecommerce_development",
        "service_name": "Website & E-commerce Development",
        "evidence_quote": "Looking for a website developer for our bakery",
        "source_url": f"https://{domain}/contact",
        "relationship_proof": "Owner listed on contact page",
        "contact_channels": [{"type": "email", "value": f"info@{domain}", "source": "contact page"}],
        "quality_score": 0.9,
        "confidence": "high",
        "qualification_reasons": ["small business owner", "explicit need", "US market"],
        "producing_sources": [f"https://{domain}/contact"],
        "source_origin": origin_id,
    }, timeout=10)
    assert r.status_code == 200
    lead = r.json()
    assert lead["business_name"] == "E2E Bakery"
    assert lead["status"] == "new"

    # 7. التحقق من ظهور الفرصة في اللوحة
    r = httpx.get(f"{ORCHESTRATOR_URL}/leads?status=new", timeout=10)
    assert r.status_code == 200
    leads = r.json()
    assert any(l["lead_id"] == lead["lead_id"] for l in leads)

    # 8. تحديث حالة الفرصة
    r = httpx.patch(f"{ORCHESTRATOR_URL}/leads/{lead['lead_id']}/status", json={
        "status": "contacted",
    }, timeout=10)
    assert r.status_code == 200
    assert r.json()["status"] == "contacted"

    # 9. الإحصائيات
    r = httpx.get(f"{ORCHESTRATOR_URL}/stats", timeout=10)
    assert r.status_code == 200
    stats = r.json()
    assert stats["qualified_leads"] >= 1
    assert stats["collected_events"] >= 1

    # 10. السياسات — ثلاث خدمات فقط
    r = httpx.get(f"{ORCHESTRATOR_URL}/policies/services", timeout=10)
    assert r.status_code == 200
    services = r.json()
    assert len(services) == 3
    keys = [s["key"] for s in services]
    assert "ai_agents_intelligent_assistants" in keys
    assert "business_automation_systems" in keys
    assert "website_ecommerce_development" in keys


@pytest.mark.skipif(not DOCKER_AVAILABLE, reason="إعداد ILDE_E2E=1 لتشغيل اختبارات E2E مع Docker")
def test_idempotency_prevents_duplicate_events():
    """اختبار منع التكرار: نفس الحدث يُدرج مرة واحدة فقط."""
    import time
    fp = f"idempotency-{int(time.time())}"
    r = httpx.post(f"{ORCHESTRATOR_URL}/events", json={
        "source_origin": "o-idem",
        "source_instance": "i-idem",
        "source_branch": "b-idem",
        "source_endpoint": "e-idem",
        "connector_key": "rss",
        "raw_url": "https://idem.example.com/page",
        "payload": {"text": "duplicate test"},
        "language": "en",
        "fingerprint": fp,
    }, timeout=10)
    assert r.status_code == 200
    assert r.json()["inserted"] is True

    # تكرار نفس الحدث
    r2 = httpx.post(f"{ORCHESTRATOR_URL}/events", json={
        "source_origin": "o-idem",
        "source_instance": "i-idem",
        "source_branch": "b-idem",
        "source_endpoint": "e-idem",
        "connector_key": "rss",
        "raw_url": "https://idem.example.com/page",
        "payload": {"text": "duplicate test"},
        "language": "en",
        "fingerprint": fp,
    }, timeout=10)
    assert r2.status_code == 200
    assert r2.json()["inserted"] is False  # مكرر — لا يُدرج
