"""ILDE Processing Service — معالجة المحتوى والتأهيل التجاري.

يستخدم: Lingua/langdetect (اللغة)، FlashText (الغربلة السريعة)،
FastEmbed (التمثيلات الدلالية)، Qwen3-Reranker-8B (إعادة الترتيب)،
Qwen4-35B-A3B (التحليل النهائي المتدرج).
"""

from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import httpx
from fastapi import FastAPI, BackgroundTasks
from pydantic import BaseModel

app = FastAPI(title="ILDE Processing Service", version="2.0.0")

DATABASE_URL = os.getenv("ILDE_DATABASE_URL", "postgresql://ilde:ilde@postgres:5432/ilde")
NATS_URL = os.getenv("ILDE_NATS_URL", "nats://nats:4222")
OPENSEARCH_URL = os.getenv("ILDE_OPENSEARCH_URL", "http://admin:ildeadmin@opensearch:9200")
QWEN_RERANKER_URL = os.getenv("ILDE_QWEN_RERANKER_URL", "http://qwen-reranker:8006")
QWEN_LLM_URL = os.getenv("ILDE_QWEN_LLM_URL", "http://qwen-llm:8007")
ORCHESTRATOR_URL = os.getenv("ILDE_ORCHESTRATOR_URL", "http://orchestrator:8000")

VALID_SERVICE_KEYS = (
    "ai_agents_intelligent_assistants",
    "business_automation_systems",
    "website_ecommerce_development",
)

SERVICE_KEYWORDS = {
    "ai_agents_intelligent_assistants": [
        "ai agent", "intelligent assistant", "chatbot", "virtual assistant",
        "automated response", "knowledge retrieval", "ai assistant",
    ],
    "business_automation_systems": [
        "automation", "workflow", "booking", "reservation", "order management",
        "data entry", "process automation", "business process",
    ],
    "website_ecommerce_development": [
        "website", "e-commerce", "online store", "web development",
        "digital sales", "website developer", "ecommerce",
    ],
}

EXCLUSION_KEYWORDS = [
    "job", "career", "hiring", "employment", "staffing",
    "rfp", "tender", "procurement", "investment", "funding",
    "legal", "medical", "health", "clinic", "lawyer",
    "fix computer", "tech support", "troubleshoot",
    "how to", "what is", "tutorial", "educational",
]


class ProcessRequest(BaseModel):
    event_id: str
    raw_url: str
    title: Optional[str] = None
    main_text: Optional[str] = None
    structured_data: List[Dict[str, Any]] = []
    language: Optional[str] = None
    source_origin: Optional[str] = None


class ProcessResult(BaseModel):
    event_id: str
    language: Optional[str] = None
    is_excluded: bool = False
    exclusion_reason: Optional[str] = None
    service_key: Optional[str] = None
    service_name: str = ""
    confidence: str = "low"
    quality_score: float = 0.0
    qualification_reasons: List[str] = []
    evidence_quote: str = ""
    is_qualified_lead: bool = False
    embedding: Optional[List[float]] = None


@app.get("/health")
async def health():
    return {"service": "ilde-processing", "status": "healthy"}


@app.post("/process", response_model=ProcessResult)
async def process_content(req: ProcessRequest, background: BackgroundTasks):
    """معالجة محتوى extracted وتأهيله كفرصة تجارية محتملة."""
    text = f"{req.title or ''} {req.main_text or ''}".strip()
    text_l = text.lower()

    # 1. اكتشاف اللغة
    language = req.language or _detect_language(text)

    # 2. استبعاد السوق العربي
    if language == "ar":
        return ProcessResult(
            event_id=req.event_id,
            language=language,
            is_excluded=True,
            exclusion_reason="arabic_market_excluded",
        )

    # 3. غربلة أولية بالاستبعادات
    exclusion = _check_exclusions(text_l)
    if exclusion:
        return ProcessResult(
            event_id=req.event_id,
            language=language,
            is_excluded=True,
            exclusion_reason=exclusion,
        )

    # 4. غربلة سريعة بالكلمات المفتاحية (FlashText البديل)
    matched_service = _match_service(text_l)
    if not matched_service:
        return ProcessResult(
            event_id=req.event_id,
            language=language,
            is_excluded=True,
            exclusion_reason="no_service_match",
        )

    service_key, service_name, keyword_hits = matched_service

    # 5. تمثيلات دلالية (FastEmbed) — إذا كان النموذج متاحاً
    embedding = None
    try:
        from fastembed import TextEmbedding
        model = TextEmbedding()
        embedding = list(model.embed([text]))[0].tolist()
    except Exception:
        pass

    # 6. إعادة الترتيب باستخدام Qwen3-Reranker (إذا كان متاحاً)
    rerank_score = await _qwen_rerank(text, service_key)

    # 7. تقييم الجودة والثقة
    quality_score, confidence = _score_lead(text, keyword_hits, rerank_score)

    # 8. اقتباس دليل
    evidence_quote = _extract_evidence(text, keyword_hits)

    result = ProcessResult(
        event_id=req.event_id,
        language=language,
        is_excluded=False,
        service_key=service_key,
        service_name=service_name,
        confidence=confidence,
        quality_score=quality_score,
        qualification_reasons=keyword_hits,
        evidence_quote=evidence_quote,
        is_qualified_lead=quality_score >= 0.6,
        embedding=embedding,
    )

    # 9. إذا كانت فرصة مؤهلة، أرسل للتأهيل النهائي (Qwen LLM إذا متاح)
    if result.is_qualified_lead:
        background.add_task(_final_qualification, result, text, req)

    # نشر للمعالجة اللاحقة
    background.add_task(_publish_processed, result, req)

    return result


def _detect_language(text: str) -> str:
    try:
        from langdetect import detect
        return detect(text) if text else "en"
    except Exception:
        return "en"


def _check_exclusions(text_l: str) -> Optional[str]:
    for kw in EXCLUSION_KEYWORDS:
        if kw in text_l:
            return f"excluded:{kw}"
    return None


def _match_service(text_l: str) -> Optional[tuple]:
    best = None
    best_hits = 0
    for key, keywords in SERVICE_KEYWORDS.items():
        hits = [kw for kw in keywords if kw in text_l]
        if len(hits) > best_hits:
            best_hits = len(hits)
            best = (key, _service_name(key), hits)
    return best if best_hits > 0 else None


def _service_name(key: str) -> str:
    names = {
        "ai_agents_intelligent_assistants": "AI Agents & Intelligent Assistants",
        "business_automation_systems": "Business Automation Systems",
        "website_ecommerce_development": "Website & E-commerce Development",
    }
    return names.get(key, key)


async def _qwen_rerank(text: str, service_key: str) -> float:
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                f"{QWEN_RERANKER_URL}/rerank",
                json={"query": service_key, "text": text},
            )
            if resp.status_code == 200:
                return float(resp.json().get("score", 0.5))
    except Exception:
        pass
    return 0.5


def _score_lead(text: str, keyword_hits: List[str], rerank_score: float) -> tuple:
    score = min(1.0, (len(keyword_hits) * 0.2) + (rerank_score * 0.4) + 0.2)
    if score >= 0.8:
        confidence = "high"
    elif score >= 0.6:
        confidence = "medium"
    else:
        confidence = "low"
    return round(score, 2), confidence


def _extract_evidence(text: str, keyword_hits: List[str]) -> str:
    # استخراج اقتباس قصير كدليل
    sentences = re.split(r"[.!?]", text)
    for s in sentences:
        s_l = s.lower()
        if any(kw in s_l for kw in keyword_hits):
            return s.strip()[:300]
    return text[:300]


async def _final_qualification(result: ProcessResult, text: str, req: ProcessRequest) -> None:
    """التحليل النهائي المتدرج باستخدام Qwen4-35B-A3B (إذا كان متاحاً)."""
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post(
                f"{QWEN_LLM_URL}/analyze",
                json={
                    "text": text,
                    "service": result.service_name,
                    "evidence": result.evidence_quote,
                },
            )
            if resp.status_code == 200:
                data = resp.json()
                result.confidence = data.get("confidence", result.confidence)
                result.quality_score = float(data.get("quality_score", result.quality_score))
    except Exception:
        pass


async def _publish_processed(result: ProcessResult, req: ProcessRequest) -> None:
    try:
        import nats
        nc = await nats.connect(NATS_URL)
        js = nc.jetstream()
        payload = {
            "event_id": req.event_id,
            "result": result.model_dump(),
            "source_origin": req.source_origin,
        }
        await js.publish(
            "ILDE.PROCESSING.event",
            json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        )
        await nc.close()
    except Exception as e:
        print(f"[processing] nats publish error: {e}")


@app.post("/extracted")
async def receive_extracted(req: dict, background: BackgroundTasks):
    """استلام نتيجة الاستخراج وبدء المعالجة."""
    pr = ProcessRequest(
        event_id=req.get("event_id", ""),
        raw_url=req.get("raw_url", ""),
        title=req.get("title"),
        main_text=req.get("main_text"),
        structured_data=req.get("structured_data", []),
        language=req.get("language"),
        source_origin=req.get("source_origin"),
    )
    return await process_content(pr, background)
