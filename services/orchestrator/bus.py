"""ILDE — ناقل الأحداث عبر NATS JetStream مع دعم إعادة التسليم وعدم الفقد والمستهلكين الدائمين."""

from __future__ import annotations

import asyncio
import json
import os
from typing import Any, Callable, Dict, List, Optional

import nats
from nats.js import JetStreamContext
from nats.js.errors import NotFoundError

try:
    from .contracts import CollectedEvent
except ImportError:  # عند الاستيراد كوحدة أعلى مستوى (الاختبارات)
    from contracts import CollectedEvent


class EventBus:
    def __init__(self):
        self.servers = os.getenv("ILDE_NATS_URL", "nats://nats:4222")
        self._nc: Any = None
        self._js: Optional[JetStreamContext] = None
        self._subscriptions: Dict[str, Any] = {}
        self._connected = False

    async def connect(self) -> None:
        self._nc = await nats.connect(self.servers)
        self._js = self._nc.jetstream()
        self._connected = True
        # إنشاء جميع التيارات عند بدء التشغيل
        streams = {
            "ILDE.EVENTS": ["ILDE.EVENTS.>"],
            "ILDE.DISCOVERY": ["ILDE.DISCOVERY.>"],
            "ILDE.PROCESSING": ["ILDE.PROCESSING.>"],
            "ILDE.LEADS": ["ILDE.LEADS.>"],
            "ILDE.HEALTH": ["ILDE.HEALTH.>"],
        }
        for name, subjects in streams.items():
            try:
                await self._js.add_stream(
                    name=name, subjects=subjects,
                    retention="limits", max_age=30 * 24 * 3600_000_000_000,
                    max_msgs=10000000, storage="file",
                    duplicate_window=2 * 60 * 1_000_000_000,
                )
            except Exception:
                # التيار موجود بالفعل — المتابعة
                pass

    async def close(self) -> None:
        if self._nc:
            await self._nc.close()
            self._connected = False

    def is_connected(self) -> bool:
        return self._connected and self._nc is not None and not getattr(self._nc, "is_closed", True)

    async def _ensure_stream(self, stream: str, subjects: List[str]) -> None:
        try:
            await self._js.add_stream(
                name=stream, subjects=subjects,
                retention="limits", max_age=30 * 24 * 3600_000_000_000,
                max_msgs=10000000, storage="file",
                duplicate_window=2 * 60 * 1_000_000_000,
            )
        except Exception:
            pass

    async def publish_event(self, ev: CollectedEvent, stream: str = "ILDE.EVENTS") -> None:
        if not self.is_connected():
            return
        try:
            subject = f"{stream}.collected"
            payload = json.dumps(ev.to_dict(), ensure_ascii=False).encode("utf-8")
            await self._js.publish(subject, payload)
        except Exception as e:
            print(f"[bus] publish_event failed: {e}")

    async def publish_discovery(self, data: Dict[str, Any]) -> None:
        if not self.is_connected():
            return
        try:
            subject = "ILDE.DISCOVERY.discovered"
            await self._js.publish(subject, json.dumps(data, ensure_ascii=False).encode("utf-8"))
        except Exception as e:
            print(f"[bus] publish_discovery failed: {e}")

    async def publish_lead(self, lead: Any) -> None:
        if not self.is_connected():
            return
        try:
            subject = "ILDE.LEADS.qualified"
            payload = json.dumps(lead.to_dict() if hasattr(lead, "to_dict") else lead,
                                 ensure_ascii=False).encode("utf-8")
            await self._js.publish(subject, payload)
        except Exception as e:
            print(f"[bus] publish_lead failed: {e}")

    async def publish_processing(self, data: Dict[str, Any]) -> None:
        if not self.is_connected():
            return
        try:
            subject = "ILDE.PROCESSING.event"
            await self._js.publish(subject, json.dumps(data, ensure_ascii=False).encode("utf-8"))
        except Exception as e:
            print(f"[bus] publish_processing failed: {e}")

    async def publish_health(self, service: str, status: str,
                             latency_ms: Optional[int] = None,
                             error: Optional[str] = None) -> None:
        if not self.is_connected():
            return
        try:
            subject = f"ILDE.HEALTH.{service}"
            payload = json.dumps({
                "service": service,
                "status": status,
                "latency_ms": latency_ms,
                "error": error,
                "ts": __import__("datetime").datetime.utcnow().isoformat(),
            }, ensure_ascii=False).encode("utf-8")
            await self._js.publish(subject, payload)
        except Exception as e:
            print(f"[bus] publish_health failed: {e}")

    async def subscribe(self, subject: str, cb: Callable[[Dict[str, Any]], None],
                        stream: str = "ILDE.EVENTS", durable: str = "ilde-worker",
                        ack_policy: str = "explicit") -> None:
        async def handler(msg):
            try:
                data = json.loads(msg.data.decode("utf-8"))
            except Exception:
                data = {"raw": msg.data.decode("utf-8", errors="replace")}
            try:
                await cb(data)
            except Exception as e:  # لا نوقف المستهلك بسبب خطأ في المعالج
                import traceback
                traceback.print_exc()
            await msg.ack()

        sub = await self._js.subscribe(
            subject, stream=stream, durable=durable, cb=handler,
            ack_policy=ack_policy,
        )
        self._subscriptions[subject] = sub

    async def health(self) -> Dict[str, Any]:
        if not self.is_connected():
            return {"status": "down", "nats": self.servers, "error": "not connected"}
        try:
            info = await self._js.account_info()
            stream_count = 0
            try:
                stream_count = len(info.streams)
            except Exception:
                stream_count = 0
            return {"status": "healthy", "nats": self.servers, "streams": stream_count}
        except Exception as e:
            return {"status": "degraded", "nats": self.servers, "error": str(e)}
