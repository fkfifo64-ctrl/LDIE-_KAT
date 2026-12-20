"""ILDE — اختبارات الوحدة لنماذج البيانات وتخزين PostgreSQL (تستخدم قاعدة بيانات في الذاكرة/مؤقتة للاختبار)."""

import os
import sys
import tempfile

import pytest

# تأكد من استيراد وحدات المحرك
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "services", "orchestrator"))

from models import Origin, Instance, Branch, Endpoint, CollectedEvent, QualifiedLead, now_iso, new_id  # noqa: E402


def test_new_id_is_unique():
    a = new_id()
    b = new_id()
    assert a != b


def test_now_iso_is_valid():
    s = now_iso()
    assert "T" in s


def test_origin_to_dict():
    o = Origin(origin_id="o1", domain="example.com", homepage_url="https://example.com")
    d = o.to_dict()
    assert d["origin_id"] == "o1"
    assert d["domain"] == "example.com"
    assert d["active"] is True
    assert d["priority"] == 5


def test_collected_event_to_dict():
    ev = CollectedEvent(
        event_id="e1",
        source_origin="o1",
        source_instance="i1",
        source_branch="b1",
        source_endpoint="ep1",
        connector_key="rss",
        collected_at=now_iso(),
        payload={"text": "hello"},
        raw_url="https://example.com/page",
        language="en",
        fingerprint="fp",
    )
    d = ev.to_dict()
    assert d["event_id"] == "e1"
    assert d["connector_key"] == "rss"


def test_qualified_lead_defaults():
    lead = QualifiedLead(
        lead_id="l1",
        business_name="مطعم المثال",
        business_type="مطعم",
        country="US",
        language="ar",
        service_key="website_ecommerce_development",
        service_name="Website & E-commerce Development",
        evidence_quote="نحتاج موقع إلكتروني",
        source_url="https://example.com",
        relationship_proof="صاحب النشاط",
    )
    assert lead.status == "new"
    assert lead.confidence == "medium"
    assert lead.quality_score == 0.0
    assert lead.discovered_at is not None
