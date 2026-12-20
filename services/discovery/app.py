"""ILDE Discovery Service — محرك اكتشاف الأصول الفعال.

يستخدم SearXNG (البحث الحي)، cdx_toolkit (فهارس CDX)، وCommon Crawl (الاكتشاف التاريخي)
لاكتشاف أصول النشر nueva دون الاعتماد على قائمة مواقع ثابتة.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import time
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import httpx
from fastapi import FastAPI, BackgroundTasks
from pydantic import BaseModel

app = FastAPI(title="ILDE Discovery Service", version="2.0.0")

SEARXNG_URL = os.getenv("ILDE_SEARXNG_URL", "http://searxng:8080")
DATABASE_URL = os.getenv("ILDE_DATABASE_URL", "postgresql://ilde:ilde@postgres:5432/ilde")
ORCHESTRATOR_URL = os.getenv("ILDE_ORCHESTRATOR_URL", "http://orchestrator:8000")


class DiscoveryRequest(BaseModel):
    query: str
    market: str = "US"
    language: str = "en"
    sources: List[str] = ["searxng", "commoncrawl", "cdx"]
    limit: int = 50


class DiscoveredAsset(BaseModel):
    domain: str
    url: str
    source: str
    discovery_path: Optional[str] = None
    language: Optional[str] = None
    market: Optional[str] = None


def extract_domain(url: str) -> Optional[str]:
    try:
        parsed = urlparse(url)
        if not parsed.netloc:
            return None
        return parsed.netloc.lower()
    except Exception:
        return None


def is_excluded_domain(domain: str, excluded_platforms: List[str]) -> bool:
    domain_l = domain.lower()
    for p in excluded_platforms:
        if p and p in domain_l:
            return True
    return False


@app.get("/health")
async def health():
    return {"service": "ilde-discovery", "status": "healthy"}


@app.post("/discover")
async def discover_assets(req: DiscoveryRequest, background: BackgroundTasks):
    discovered: List[DiscoveredAsset] = []
    excluded = _get_excluded_platforms()

    if "searxng" in req.sources:
        try:
            results = await _searxng_search(req.query, req.language, req.limit)
            for r in results:
                domain = extract_domain(r.get("url", ""))
                if domain and not is_excluded_domain(domain, excluded):
                    discovered.append(DiscoveredAsset(
                        domain=domain,
                        url=r.get("url", ""),
                        source="searxng",
                        discovery_path=f"searxng:{req.query}",
                        language=req.language,
                        market=req.market,
                    ))
        except Exception as e:
            print(f"[discovery] searxng error: {e}")

    if "commoncrawl" in req.sources:
        try:
            results = await _common_crawl_query(req.query, req.limit)
            for r in results:
                domain = extract_domain(r.get("url", ""))
                if domain and not is_excluded_domain(domain, excluded):
                    discovered.append(DiscoveredAsset(
                        domain=domain,
                        url=r.get("url", ""),
                        source="commoncrawl",
                        discovery_path=f"commoncrawl:{req.query}",
                        language=req.language,
                        market=req.market,
                    ))
        except Exception as e:
            print(f"[discovery] commoncrawl error: {e}")

    if "cdx" in req.sources:
        try:
            results = await _cdx_query(req.query, req.limit)
            for r in results:
                domain = extract_domain(r.get("url", ""))
                if domain and not is_excluded_domain(domain, excluded):
                    discovered.append(DiscoveredAsset(
                        domain=domain,
                        url=r.get("url", ""),
                        source="cdx",
                        discovery_path=f"cdx:{req.query}",
                        language=req.language,
                        market=req.market,
                    ))
        except Exception as e:
            print(f"[discovery] cdx error: {e}")

    seen = set()
    unique: List[DiscoveredAsset] = []
    for a in discovered:
        if a.domain not in seen:
            seen.add(a.domain)
            unique.append(a)

    background.add_task(_register_assets, unique)

    return {
        "query": req.query,
        "discovered_count": len(unique),
        "assets": [a.model_dump() for a in unique],
        "sources_used": req.sources,
    }


async def _searxng_search(query: str, language: str, limit: int) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.get(
                f"{SEARXNG_URL}/search",
                params={"q": query, "language": language, "format": "json"},
            )
            if resp.status_code == 200:
                data = resp.json()
                for item in data.get("results", [])[:limit]:
                    results.append({
                        "url": item.get("url", ""),
                        "title": item.get("title", ""),
                        "content": item.get("content", ""),
                        "engine": item.get("engine", ""),
                    })
    except Exception:
        pass
    return results


async def _common_crawl_query(query: str, limit: int) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            idx_resp = await client.get("https://index.commoncrawl.org/collinfo.json")
            if idx_resp.status_code != 200:
                return results
            indexes = idx_resp.json()
            latest = indexes[0] if indexes else None
            if not latest:
                return results
            cdx_url = latest["cdx-api"]
            resp = await client.get(
                cdx_url,
                params={
                    "url": f"*.{query}/*",
                    "output": "json",
                    "filter": "status:200",
                    "limit": limit,
                },
            )
            if resp.status_code == 200:
                for line in resp.text.strip().splitlines()[:limit]:
                    try:
                        entry = json.loads(line)
                        results.append({
                            "url": entry.get("url", ""),
                            "domain": entry.get("domain", ""),
                            "mime": entry.get("mime", ""),
                            "status": entry.get("status", ""),
                        })
                    except Exception:
                        pass
    except Exception:
        pass
    return results


async def _cdx_query(query: str, limit: int) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(
                "https://web.archive.org/cdx/search/cdx",
                params={
                    "url": f"*.{query}/*",
                    "output": "json",
                    "filter": "statuscode:200",
                    "limit": limit,
                    "collapse": "domain",
                },
            )
            if resp.status_code == 200:
                data = resp.json()
                for row in data[1:] if len(data) > 1 else []:
                    if len(row) >= 3:
                        results.append({
                            "url": row[2],
                            "domain": row[0] if len(row) > 0 else "",
                            "timestamp": row[1] if len(row) > 1 else "",
                        })
    except Exception:
        pass
    return results


def _get_excluded_platforms() -> List[str]:
    try:
        import yaml
        path = os.path.join(os.path.dirname(__file__), "..", "..", "policies", "exclusions.yaml")
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        return data.get("platforms", [])
    except Exception:
        return ["upwork.com", "fiverr.com", "freelancer.com"]


async def _register_assets(assets: List[DiscoveredAsset]) -> None:
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            for a in assets:
                try:
                    resp = await client.get(
                        f"{ORCHESTRATOR_URL}/origins",
                        params={"active_only": "true"},
                    )
                    existing = [o for o in resp.json() if o.get("domain") == a.domain] if resp.status_code == 200 else []
                except Exception:
                    existing = []

                if existing:
                    continue

                await client.post(
                    f"{ORCHESTRATOR_URL}/origins",
                    json={
                        "domain": a.domain,
                        "homepage_url": a.url,
                        "language": a.language,
                        "market": a.market,
                        "priority": 5,
                    },
                )
    except Exception as e:
        print(f"[discovery] register assets error: {e}")
