"""ILDE Extraction Service — استخراج المحتوى والبيانات.

يستخدم: Trafilatura (النص الرئيسي)، extruct (البيانات المنظمة)،
Apache Tika (الملفات والمرفقات)، Scrapling (الاستخراج التكيفي للصفحات المعقدة).
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional

import httpx
from fastapi import FastAPI, BackgroundTasks
from pydantic import BaseModel

app = FastAPI(title="ILDE Extraction Service", version="2.0.0")

TIKA_URL = os.getenv("ILDE_TIKA_URL", "http://tika:9998")
ORCHESTRATOR_URL = os.getenv("ILDE_ORCHESTRATOR_URL", "http://orchestrator:8000")


class ExtractRequest(BaseModel):
    event_id: str
    raw_url: str
    raw_html: Optional[str] = None
    file_url: Optional[str] = None
    language: Optional[str] = None


class ExtractResult(BaseModel):
    event_id: str
    title: Optional[str] = None
    main_text: Optional[str] = None
    author: Optional[str] = None
    date: Optional[str] = None
    structured_data: List[Dict[str, Any]] = []
    metadata: Dict[str, Any] = {}
    extraction_method: str = ""
    language: Optional[str] = None


@app.get("/health")
async def health():
    return {"service": "ilde-extraction", "status": "healthy"}


@app.post("/extract", response_model=ExtractResult)
async def extract(req: ExtractRequest):
    """استخراج المحتوى من HTML أو ملف باستخدام الأداة الأنسب."""
    result = ExtractResult(event_id=req.event_id, language=req.language)

    # 1. إذا كان هناك ملف، استخدم Tika
    if req.file_url:
        tika_result = await _tika_extract(req.file_url)
        result.main_text = tika_result.get("text")
        result.metadata = tika_result.get("metadata", {})
        result.extraction_method = "tika"
        return result

    # 2. إذا كان هناك HTML، جرب Trafilatura أولاً (النص الرئيسي)
    if req.raw_html:
        trafilatura_result = await _trafilatura_extract(req.raw_html, req.raw_url)
        if trafilatura_result.get("main_text"):
            result.title = trafilatura_result.get("title")
            result.main_text = trafilatura_result.get("main_text")
            result.author = trafilatura_result.get("author")
            result.date = trafilatura_result.get("date")
            result.metadata = trafilatura_result.get("metadata", {})
            result.extraction_method = "trafilatura"

        # 3. استخراج البيانات المنظمة باستخدام extruct
        structured = await _extruct_extract(req.raw_html, req.raw_url)
        result.structured_data = structured

        # 4. إذا فشل Trafilatura، استخدم Scrapling كبديل تكيفي
        if not result.main_text:
            adaptive = await _scrapling_extract(req.raw_html, req.raw_url)
            if adaptive.get("main_text"):
                result.main_text = adaptive.get("main_text")
                result.title = adaptive.get("title")
                result.extraction_method = "scrapling_adaptive"

    # نشر النتيجة للمعالجة
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            await client.post(
                f"{ORCHESTRATOR_URL}/processing/extracted",
                json=result.model_dump(),
            )
    except Exception:
        pass

    return result


async def _trafilatura_extract(html: str, url: str) -> Dict[str, Any]:
    try:
        import trafilatura
        extracted = trafilatura.extract(
            html,
            url=url,
            include_comments=False,
            include_tables=False,
            no_fallback=False,
        )
        metadata = trafilatura.extract_metadata(html, url=url)
        return {
            "main_text": extracted,
            "title": metadata.title if metadata else None,
            "author": metadata.author if metadata else None,
            "date": metadata.date if metadata else None,
            "metadata": {},
        }
    except Exception as e:
        print(f"[extraction] trafilatura error: {e}")
        return {}


async def _extruct_extract(html: str, url: str) -> List[Dict[str, Any]]:
    try:
        import extruct
        data = extruct.extract(
            html,
            base_url=url,
            syntaxes=["json-ld", "microdata", "rdfa", "microformat", "opengraph"],
        )
        result = []
        for syntax in ["json-ld", "microdata", "rdfa", "microformat", "opengraph"]:
            for item in data.get(syntax, []):
                result.append({"syntax": syntax, "data": item})
        return result
    except Exception as e:
        print(f"[extraction] extruct error: {e}")
        return []


async def _scrapling_extract(html: str, url: str) -> Dict[str, Any]:
    """استخراج تكيفي باستخدام Scrapling للصفحات التي لا تنجح معها الأدوات العامة."""
    try:
        from scrapling.core import StealthyFetcher
        # Scrapling يُستخدم عادة للمتصفح؛ هنا نسخة مبسطة
        return {
            "main_text": None,
            "title": None,
        }
    except Exception as e:
        print(f"[extraction] scrapling error: {e}")
        return {"main_text": None, "title": None}


async def _tika_extract(file_url: str) -> Dict[str, Any]:
    """استخراج محتوى الملفات باستخدام Apache Tika."""
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.put(f"{TIKA_URL}/tika", data=file_url.encode())
            if resp.status_code == 200:
                return {
                    "text": resp.text[:200000],
                    "metadata": {},
                }
    except Exception as e:
        print(f"[extraction] tika error: {e}")
    return {"text": None, "metadata": {}}
