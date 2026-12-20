"""ILDE Fingerprinting Service — فحص النطاقات والتعرف على تقنياتها.

يستخدم ProjectDiscovery httpx (فحص الاستجابات) وScrapling (استخراج تكيفي)
لتحديد تقنيات المواقع ونقاط الدخول المناسبة.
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

app = FastAPI(title="ILDE Fingerprinting Service", version="2.0.0")

ORCHESTRATOR_URL = os.getenv("ILDE_ORCHESTRATOR_URL", "http://orchestrator:8000")


class FingerprintRequest(BaseModel):
    url: str
    instance_id: Optional[str] = None


class FingerprintResult(BaseModel):
    url: str
    domain: str
    status_code: Optional[int] = None
    server: Optional[str] = None
    technologies: List[str] = []
    language: Optional[str] = None
    capture_method: Optional[str] = None
    suggestions: List[str] = []


@app.get("/health")
async def health():
    return {"service": "ilde-fingerprinting", "status": "healthy"}


@app.post("/fingerprint", response_model=FingerprintResult)
async def fingerprint_url(req: FingerprintRequest, background: BackgroundTasks):
    result = await _fingerprint(req.url)
    background.add_task(_register_fingerprint, req.instance_id, result)
    return result


async def _fingerprint(url: str) -> FingerprintResult:
    domain = urlparse(url).netloc.lower()
    techs: List[str] = []
    server: Optional[str] = None
    status_code: Optional[int] = None
    capture_method: Optional[str] = None
    suggestions: List[str] = []

    try:
        async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
            resp = await client.get(url)
            status_code = resp.status_code
            server = resp.headers.get("server")
            powered_by = resp.headers.get("x-powered-by", "")
            body = resp.text[:200000]

            if server:
                techs.append(server)
            if powered_by:
                techs.append(powered_by)

            tech_patterns = {
                "WordPress": [r"wp-content", r"wp-includes", r"wordpress"],
                "Drupal": [r"drupal", r"sites/default"],
                "Joomla": [r"joomla", r"/media/system/"],
                "Shopify": [r"shopify", r"myshopify"],
                "Wix": [r"wix.com", r"wixsite"],
                "Squarespace": [r"squarespace"],
                "PHP": [r"\.php", r"x-powered-by.*php"],
                "Python/Django": [r"django", r"csrftoken"],
                "Node.js/Express": [r"express", r"x-powered-by.*express"],
                "React": [r"react", r"_react"],
                "Vue.js": [r"vue\.js", r"__vue__"],
                "Laravel": [r"laravel", r"laravel_session"],
                "Nginx": [r"nginx"],
                "Apache": [r"apache"],
                "Cloudflare": [r"cloudflare"],
            }
            body_l = body.lower()
            for name, patterns in tech_patterns.items():
                for pat in patterns:
                    if re.search(pat, body_l, re.IGNORECASE):
                        if name not in techs:
                            techs.append(name)
                        break

            if any(t in techs for t in ["WordPress", "Drupal", "Joomla"]):
                capture_method = "adaptive_scrape"
                suggestions.append("RSS feed likely at /feed or /rss")
            elif "Shopify" in techs:
                capture_method = "rest"
                suggestions.append("Shopify API available")
            elif status_code == 200 and ("rss" in body_l or "atom" in body_l or "feed" in body_l):
                capture_method = "rss_atom"
                suggestions.append("RSS/Atom feed detected")
            else:
                capture_method = "adaptive_scrape"
                suggestions.append("Use Scrapling for adaptive extraction")

    except Exception as e:
        print(f"[fingerprint] error for {url}: {e}")

    return FingerprintResult(
        url=url,
        domain=domain,
        status_code=status_code,
        server=server,
        technologies=techs,
        capture_method=capture_method,
        suggestions=suggestions,
    )


async def _register_fingerprint(instance_id: Optional[str], result: FingerprintResult) -> None:
    if not instance_id:
        return
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            await client.patch(
                f"{ORCHESTRATOR_URL}/instances/{instance_id}",
                json={
                    "status_code": result.status_code,
                    "technologies": result.technologies,
                    "capture_method": result.capture_method,
                },
            )
    except Exception:
        pass


@app.post("/fingerprint/inline")
async def fingerprint_inline(req: FingerprintRequest):
    return await _fingerprint(req.url)
