"""ILDE — عقود البيانات (Data Contracts) الموحدة بين المكونات."""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import uuid


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id() -> str:
    return str(uuid.uuid4())


@dataclass
class Origin:
    """أصل النشر الأعلى (Domain/Site)."""
    origin_id: str
    domain: str
    homepage_url: str
    technologies: List[str] = field(default_factory=list)
    language: Optional[str] = None
    market: Optional[str] = None
    first_seen: str = field(default_factory=now_iso)
    last_checked: Optional[str] = None
    resume_token: Optional[str] = None
    active: bool = True
    priority: int = 5  # 1=highest, 10=lowest
    qualified_leads: int = 0
    total_posts: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class Instance:
    """instance تحت origin (مثل fr.example.com أو /fr/)."""
    instance_id: str
    origin_id: str
    url: str
    kind: str = "subdomain"  # subdomain, path, mirror
    active: bool = True
    first_seen: str = field(default_factory=now_iso)
    last_checked: Optional[str] = None
    resume_token: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class Branch:
    """فرع داخلي (قسم، منتدى، خلاصة، واجهة بيانات)."""
    branch_id: str
    instance_id: str
    url: str
    kind: str = "page"  # page, section, forum, feed, api, sitemap
    capture_method: Optional[str] = None  # rss, websub, jetstream, rest, adaptive_scrape
    active: bool = True
    first_seen: str = field(default_factory=now_iso)
    last_checked: Optional[str] = None
    resume_token: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class Endpoint:
    """نقطة الالتقاط النهائية (URL محدد للمحتوى)."""
    endpoint_id: str
    branch_id: str
    url: str
    etag: Optional[str] = None
    last_modified: Optional[str] = None
    last_collected: Optional[str] = None
    active: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class CollectedEvent:
    """حدث جمع موحد يُنقل عبر NATS JetStream."""
    event_id: str
    source_origin: str
    source_instance: str
    source_branch: str
    source_endpoint: str
    connector_key: str
    collected_at: str
    payload: Dict[str, Any]
    raw_url: str
    language: Optional[str] = None
    fingerprint: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class QualifiedLead:
    """فرصة مؤهلة مخرجتها النهائية."""
    lead_id: str = field(default_factory=new_id)
    owner_name: Optional[str] = None
    business_name: str = ""
    business_type: str = ""
    country: str = ""
    language: str = ""
    service_key: str = ""  # أحد المفاتيح الثلاثة
    service_name: str = ""
    evidence_quote: str = ""
    source_url: str = ""
    published_at: Optional[str] = None
    discovered_at: str = field(default_factory=now_iso)
    relationship_proof: str = ""
    contact_channels: List[Dict[str, str]] = field(default_factory=list)
    quality_score: float = 0.0
    confidence: str = "medium"  # low, medium, high
    qualification_reasons: List[str] = field(default_factory=list)
    status: str = "new"  # new, under_review, contacted, excluded
    missing_review: List[str] = field(default_factory=list)
    producing_sources: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
