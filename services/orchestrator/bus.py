"""ILDE — ناقل الأحداث عبر NATS JetStream مع دعم إعادة التسليم وعدم الفقد."""

from __future__ import annotations

import json
import os
from typing import Any, Callable, Dict, Optional

import nats
from nats.js import JetStreamContext

try:
    from .models import CollectedEvent
except ImportError:  # عند الاستيراد كم'unité أعلى مستوى (الاختبارات)
    from models import CollectedEvent


class EventBus:
    def __init__(self):
        self.servers = os.getenv("ILDE_NATS_URL", "nats://nats:4222")
        self._nc: Any = None
        self._js: Optional[JetStreamContext] = None
        self._subscriptions: Dict[str, Any] = {}

    async def connect(self) -> None:
        self._nc = await nats.connect(self.servers)
        self._js = self._nc.jetstream()
        # ت御ح streams للمواضيع الأساسية
        for stream in ["ILDE.EVENTS", "ILDE.DISCOVERY", "ILDE.PROCESSING", "ILDE.LEADS"]:
            try:
                await self._js.add_stream(name=stream, subjects=[f"{stream}.>"])
            except Exception:
                # يوجد بالفعل
                pass

    async def close(self) -> None:
        if self._nc:
            await self._nc.close()

    async def publish_event(self, ev: CollectedEvent, stream: str = "ILDE.EVENTS") -> None:
        subject = f"{stream}.collected"
        payload = json.dumps(ev.to_dict(), ensure_ascii=False).encode("utf-8")
        await self._js.publish(subject, payload)

    async def publish_discovery(self, data: Dict[str, Any]) -> None:
        subject = "ILDE.DISCOVERY.discovered"
        await self._js.publish(subject, json.dumps(data, ensure_ascii=False).encode("utf-8"))

    async def publish_lead(self, lead: Any) -> None:
        subject = "ILDE.LEADS.qualified"
        payload = json.dumps(lead.to_dict() if hasattr(lead, "to_dict") else lead,
                             ensure_ascii=False).encode("utf-8")
        await self._js.publish(subject, payload)

    async def subscribe(self, subject: str, cb: Callable[[Dict[str, Any]], None],
                        stream: str = "ILDE.EVENTS", durable: str = "ilde-worker") -> None:
        async def handler(msg):
            try:
                data = json.loads(msg.data.decode("utf-8"))
            except Exception:
                data = {"raw": msg.data.decode("utf-8", errors="replace")}
            await cb(data)
            await msg.ack()

        sub = await self._js.subscribe(subject, stream=stream, durable=durable, cb=handler)
        self._subscriptions[subject] = sub

    async def health(self) -> Dict[str, Any]:
        try:
            info = await self._js.account_info()
            return {"status": "healthy", "nats": self.servers, "streams": len(info.streams)}
        except Exception as e:  # pragma: no cover
            return {"status": "unhealthy", "error": str(e)}
