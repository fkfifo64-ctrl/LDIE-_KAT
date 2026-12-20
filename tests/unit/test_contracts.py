"""ILDE — اختبارات unité لعقود البيانات والنماذج."""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "services", "orchestrator"))

from contracts import (
    Origin, Instance, Branch, Endpoint, CollectedEvent, QualifiedLead,
    now_iso, content_hash, VALID_SERVICE_KEYS, VALID_STATUSES,
)


def test_now_iso_format():
    s = now_iso()
    assert "T" in s
    assert "+" in s or s.endswith("Z")


def test_content_hash_deterministic():
    h1 = content_hash("hello world")
    h2 = content_hash("hello world")
    assert h1 == h2
    assert len(h1) == 64


def test_origin_defaults():
    o = Origin(domain="example.com", homepage_url="https://example.com")
    d = o.to_dict()
    assert d["domain"] == "example.com"
    assert d["active"] is True
    assert d["priority"] == 5


def test_instance_defaults():
    i = Instance(origin_id="o1", url="https://sub.example.com")
    assert i.kind == "subdomain"
    assert i.active is True


def test_branch_defaults():
    b = Branch(instance_id="i1", url="https://example.com/contact")
    assert b.kind == "page"
    assert b.active is True


def test_endpoint_defaults():
    e = Endpoint(branch_id="b1", url="https://example.com/page")
    assert e.collect_interval_seconds == 3600
    assert e.active is True


def test_collected_event_to_dict():
    ev = CollectedEvent(
        source_origin="o1",
        source_instance="i1",
        source_branch="b1",
        source_endpoint="ep1",
        connector_key="rss",
        raw_url="https://example.com/page",
        payload={"text": "hello"},
        language="en",
        fingerprint="fp",
    )
    d = ev.to_dict()
    assert d["connector_key"] == "rss"
    assert d["source_origin"] == "o1"
    assert d["processed"] is False


def test_lead_validation_pass():
    lead = QualifiedLead(
        business_name="مطعم المثال",
        country="US",
        language="en",
        service_key="website_ecommerce_development",
        service_name="Website & E-commerce Development",
        evidence_quote="نحتاج موقع إلكتروني",
        source_url="https://example.com/contact",
        relationship_proof="صاحب النشاط",
        contact_channels=[{"type": "email", "value": "info@example.com", "source": "contact page"}],
    )
    errors = lead.validate()
    assert errors == []


def test_lead_validation_fail():
    lead = QualifiedLead(
        business_name="",
        country="US",
        language="en",
        service_key="invalid_service",
        service_name="",
        evidence_quote="",
        source_url="",
        relationship_proof="",
        contact_channels=[],
    )
    errors = lead.validate()
    assert len(errors) > 0


def test_valid_service_keys():
    assert "ai_agents_intelligent_assistants" in VALID_SERVICE_KEYS
    assert "business_automation_systems" in VALID_SERVICE_KEYS
    assert "website_ecommerce_development" in VALID_SERVICE_KEYS
    assert len(VALID_SERVICE_KEYS) == 3


def test_valid_statuses():
    assert "new" in VALID_STATUSES
    assert "under_review" in VALID_STATUSES
    assert "contacted" in VALID_STATUSES
    assert "excluded" in VALID_STATUSES
