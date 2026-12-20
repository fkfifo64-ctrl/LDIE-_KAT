"""ILDE — عقود البيانات الموحدة بين جميع المكونات.
هذه الوحدة تُستورد من كل خدمة لضمان تكامل العقود بين المكونات."""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import uuid


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id() -> str:
    return str(uuid.uuid4())


def content_hash(text: str) -> str:
    import hashlib
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# ============================================================
# نموذج الأصول الهرمي: Origin ← Instance ← Branch ← Endpoint
# ============================================================

@dataclass
class Origin:
    origin_id: str = field(default_factory=new_id)
    domain: str = ""
    homepage_url: str = ""
    technologies: List[str] = field(default_factory=list)
    language: Optional[str] = None
    market: Optional[str] = None
    first_seen: str = field(default_factory=now_iso)
    last_checked: Optional[str] = None
    last_discovery: Optional[str] = None
    resume_token: Optional[str] = None
    active: bool = True
    priority: int = 5
    discovery_source: Optional[str] = None
    discovery_path: Optional[str] = None
    qualified_leads: int = 0
    total_posts: int = 0
    total_events: int = 0
    health_status: str = "unknown"
    last_health_check: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "Origin":
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})


@dataclass
class Instance:
    instance_id: str = field(default_factory=new_id)
    origin_id: str = ""
    url: str = ""
    kind: str = "subdomain"
    status_code: Optional[int] = None
    technologies: List[str] = field(default_factory=list)
    language: Optional[str] = None
    market: Optional[str] = None
    first_seen: str = field(default_factory=now_iso)
    last_checked: Optional[str] = None
    resume_token: Optional[str] = None
    active: bool = True
    priority: int = 5
    capture_method: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class Branch:
    branch_id: str = field(default_factory=new_id)
    instance_id: str = ""
    url: str = ""
    kind: str = "page"
    capture_method: Optional[str] = None
    etag: Optional[str] = None
    last_modified: Optional[str] = None
    first_seen: str = field(default_factory=now_iso)
    last_checked: Optional[str] = None
    last_collected: Optional[str] = None
    resume_token: Optional[str] = None
    active: bool = True
    priority: int = 5
    events_count: int = 0
    leads_count: int = 0
    health_status: str = "unknown"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class Endpoint:
    endpoint_id: str = field(default_factory=new_id)
    branch_id: str = ""
    url: str = ""
    etag: Optional[str] = None
    last_modified: Optional[str] = None
    last_collected: Optional[str] = None
    next_collect: Optional[str] = None
    collect_interval_seconds: int = 3600
    active: bool = True
    priority: int = 5
    fingerprint: Optional[str] = None
    consecutive_failures: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# ============================================================
# حدث جمع موحد يُنقل عبر NATS JetStream
# ============================================================

@dataclass
class CollectedEvent:
    event_id: str = field(default_factory=new_id)
    source_origin: str = ""
    source_instance: str = ""
    source_branch: str = ""
    source_endpoint: str = ""
    connector_key: str = ""
    collected_at: str = field(default_factory=now_iso)
    payload: Dict[str, Any] = field(default_factory=dict)
    raw_url: str = ""
    language: Optional[str] = None
    fingerprint: Optional[str] = None
    content_hash: Optional[str] = None
    processed: bool = False
    processed_at: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# ============================================================
# فرصة مؤهلة — مخرجات التأهيل النهائية
# ============================================================

VALID_SERVICE_KEYS = (
    "ai_agents_intelligent_assistants",
    "business_automation_systems",
    "website_ecommerce_development",
)

VALID_STATUSES = ("new", "under_review", "contacted", "excluded")
VALID_CONFIDENCE = ("low", "medium", "high")


@dataclass
class QualifiedLead:
    lead_id: str = field(default_factory=new_id)
    owner_name: Optional[str] = None
    business_name: str = ""
    business_type: str = ""
    country: str = ""
    language: str = ""
    service_key: str = ""
    service_name: str = ""
    evidence_quote: str = ""
    source_url: str = ""
    published_at: Optional[str] = None
    discovered_at: str = field(default_factory=now_iso)
    relationship_proof: str = ""
    contact_channels: List[Dict[str, str]] = field(default_factory=list)
    quality_score: float = 0.0
    confidence: str = "medium"
    qualification_reasons: List[str] = field(default_factory=list)
    status: str = "new"
    missing_review: List[str] = field(default_factory=list)
    producing_sources: List[str] = field(default_factory=list)
    source_origin: Optional[str] = None
    created_at: str = field(default_factory=now_iso)
    updated_at: str = field(default_factory=now_iso)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def validate(self) -> List[str]:
        """التحقق من استيفاء دليلين مستقلين للتأهيل."""
        errors: List[str] = []
        if self.service_key not in VALID_SERVICE_KEYS:
            errors.append(f"service_key غير مسموح: {self.service_key}")
        if not self.business_name:
            errors.append("business_name مطلوب")
        if not self.country:
            errors.append("country مطلوب")
        if not self.evidence_quote:
            errors.append("evidence_quote (دليل الاحتياج) مطلوب")
        if not self.source_url:
            errors.append("source_url (رابط المصدر الأصلي) مطلوب")
        if not self.relationship_proof:
            errors.append("relationship_proof (دليل علاقة صاحب بالنشاط) مطلوب")
        if not self.contact_channels:
            errors.append("contact_channels (وسائل التواصل العامة) مطلوبة")
        if self.confidence not in VALID_CONFIDENCE:
            errors.append(f"confidence غير صالح: {self.confidence}")
        if self.status not in VALID_STATUSES:
            errors.append(f"status غير صالح: {self.status}")
        return errors
