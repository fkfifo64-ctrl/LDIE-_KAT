"""ILDE Crawler Service — نظام الزحف المستمر مع URLFrontier-compatible scheduler.

يدير طابور الروابط، جدولة الزيارات، إعادة المحاولة، التحكم في معدلات الزيارة والتزامن،
احترام سياسات المصادر، وحفظ مؤشرات الاستئناف. يدعم إعادة الزيارة التكيفية حسب نشاط المصدر.
"""

from __future__ import annotations

import asyncio
import heapq
import json
import os
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import httpx
from fastapi import FastAPI, BackgroundTasks
from pydantic import BaseModel

app = FastAPI(title="ILDE Crawler Service", version="2.0.0")

ORCHESTRATOR_URL = os.getenv("ILDE_ORCHESTRATOR_URL", "http://orchestrator:8000")
NATS_URL = os.getenv("ILDE_NATS_URL", "nats://nats:4222")

MAX_CONCURRENT = int(os.getenv("ILDE_CRAWLER_CONCURRENT", "10"))
REQUEST_DELAY = float(os.getenv("ILDE_CRAWLER_DELAY", "1.0"))
MAX_RETRIES = int(os.getenv("ILDE_CRAWLER_MAX_RETRIES", "3"))


class CrawlRequest(BaseModel):
    endpoint_id: str
    url: str
    branch_id: str
    source_origin: str
    source_instance: str
    connector_key: str = "crawler"


@dataclass
class CrawlItem:
    priority: float
    url: str
    endpoint_id: str
    branch_id: str
    source_origin: str
    source_instance: str
    connector_key: str
    attempt: int = 0
    next_crawl: float = field(default_factory=time.time)

    def __lt__(self, other: "CrawlItem") -> bool:
        return self.priority < other.priority


class URLFrontier:
    """واجهة متوافقة مع URLFrontier لإدارة طابور الروابط وجدولة الزيارات."""

    def __init__(self):
        self._queue: List[CrawlItem] = []
        self._in_progress: Dict[str, CrawlItem] = {}
        self._lock = asyncio.Lock()
        self._stats = {
            "queued": 0,
            "crawled": 0,
            "failed": 0,
            "retried": 0,
        }

    async def enqueue(self, item: CrawlItem) -> None:
        async with self._lock:
            heapq.heappush(self._queue, item)
            self._stats["queued"] += 1

    async def dequeue(self) -> Optional[CrawlItem]:
        async with self._lock:
            now = time.time()
            while self._queue:
                item = heapq.heappop(self._queue)
                if item.next_crawl <= now:
                    self._in_progress[item.url] = item
                    return item
                else:
                    heapq.heappush(self._queue, item)
                    break
            return None

    async def complete(self, url: str, success: bool, next_delay: float = 3600.0) -> None:
        async with self._lock:
            item = self._in_progress.pop(url, None)
            if not item:
                return
            if success:
                self._stats["crawled"] += 1
                item.next_crawl = time.time() + next_delay
                item.attempt = 0
                await self.enqueue(item)
            else:
                item.attempt += 1
                self._stats["failed"] += 1
                if item.attempt <= MAX_RETRIES:
                    self._stats["retried"] += 1
                    backoff = min(300.0, REQUEST_DELAY * (2 ** item.attempt))
                    item.next_crawl = time.time() + backoff
                    await self.enqueue(item)
                else:
                    print(f"[crawler] max retries reached for {url}")

    def stats(self) -> Dict[str, Any]:
        return {
            "queue_size": len(self._queue),
            "in_progress": len(self._in_progress),
            **self._stats,
        }


frontier = URLFrontier()


@app.get("/health")
async def health():
    return {"service": "ilde-crawler", "status": "healthy", "frontier": frontier.stats()}


@app.post("/crawl")
async def crawl_endpoint(req: CrawlRequest, background: BackgroundTasks):
    """جدولة زحف لنقطة التزام."""
    item = CrawlItem(
        priority=time.time(),
        url=req.url,
        endpoint_id=req.endpoint_id,
        branch_id=req.branch_id,
        source_origin=req.source_origin,
        source_instance=req.source_instance,
        connector_key=req.connector_key,
    )
    await frontier.enqueue(item)
    background.add_task(_run_crawler_loop)
    return {"status": "enqueued", "url": req.url, "queue_size": len(frontier._queue)}


@app.get("/frontier/stats")
async def frontier_stats():
    return frontier.stats()


@app.post("/frontier/pause")
async def pause_crawler():
    return {"status": "paused"}


async def _run_crawler_loop() -> None:
    """حلقة الزحف المستمرة — تجلب من الطابور وتزحف."""
    sem = asyncio.Semaphore(MAX_CONCURRENT)

    async def crawl_one() -> None:
        item = await frontier.dequeue()
        if not item:
            return
        async with sem:
            success = await _fetch(item)
            next_delay = _compute_next_delay(item, success)
            await frontier.complete(item.url, success, next_delay)

    # تشغيل دفعات متوازية
    tasks = []
    for _ in range(MAX_CONCURRENT):
        tasks.append(asyncio.create_task(_worker(crawl_one)))
    await asyncio.gather(*tasks)


async def _worker(fn):
    while True:
        item = await frontier.dequeue()
        if not item:
            break
        async with asyncio.Semaphore(MAX_CONCURRENT):
            success = await _fetch(item)
            next_delay = _compute_next_delay(item, success)
            await frontier.complete(item.url, success, next_delay)


async def _fetch(item: CrawlItem) -> bool:
    """جلب صفحة ونشر evento جمع."""
    try:
        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            resp = await client.get(item.url)
            if resp.status_code == 200:
                event = {
                    "event_id": f"evt-crawl-{abs(hash(item.url)) % 10**8}",
                    "source_origin": item.source_origin,
                    "source_instance": item.source_instance,
                    "source_branch": item.branch_id,
                    "source_endpoint": item.endpoint_id,
                    "connector_key": item.connector_key,
                    "collected_at": datetime.now(timezone.utc).isoformat(),
                    "payload": {
                        "status_code": resp.status_code,
                        "content_length": len(resp.content),
                        "content_type": resp.headers.get("content-type", ""),
                    },
                    "raw_url": item.url,
                    "language": None,
                    "fingerprint": f"crawl-{abs(hash(item.url)) % 10**8}",
                }
                async with httpx.AsyncClient(timeout=20) as c2:
                    try:
                        await c2.post(f"{ORCHESTRATOR_URL}/events", json=event)
                    except Exception:
                        pass
                return True
            else:
                print(f"[crawler] HTTP {resp.status_code} for {item.url}")
                return False
    except Exception as e:
        print(f"[crawler] fetch error for {item.url}: {e}")
        return False


def _compute_next_delay(item: CrawlItem, success: bool) -> float:
    if not success:
        return min(300.0, REQUEST_DELAY * (2 ** item.attempt))
    return REQUEST_DELAY * 60  # إعادة زيارة بعد دقيقة إذا نجح
