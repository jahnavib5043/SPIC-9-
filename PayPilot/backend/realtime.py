import asyncio
import json
import logging
from datetime import datetime
from typing import Any

from fastapi import WebSocket

from config import get_settings

logger = logging.getLogger("paypilot.realtime")


class RealtimeEventBus:
    """Per-user WebSocket pub/sub bus with optional Redis backend for multi-worker setups."""

    def __init__(self) -> None:
        self._connections: dict[int, set[WebSocket]] = {}
        self._loop: asyncio.AbstractEventLoop | None = None
        self._redis = None
        self._redis_task: asyncio.Task | None = None

    def set_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    async def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        settings = get_settings()
        redis_url = (settings.REDIS_URL or "").strip()
        if not redis_url:
            return
        try:
            import redis.asyncio as aioredis  # type: ignore

            self._redis = aioredis.from_url(redis_url, decode_responses=True)
            self._redis_task = asyncio.create_task(self._listen_redis())
            logger.info("RealtimeEventBus connected to Redis pub/sub.")
        except Exception as exc:
            logger.warning("Redis pub/sub unavailable (%s); falling back to single-worker mode.", exc)
            self._redis = None

    async def stop(self) -> None:
        if self._redis_task:
            self._redis_task.cancel()
            self._redis_task = None
        if self._redis is not None:
            try:
                await self._redis.close()
            except Exception:
                pass
            self._redis = None

    async def _listen_redis(self) -> None:
        assert self._redis is not None
        pubsub = self._redis.pubsub()
        await pubsub.subscribe("paypilot:ws_events")
        try:
            async for msg in pubsub.listen():
                if msg.get("type") != "message":
                    continue
                try:
                    data = json.loads(msg["data"])
                    uid = int(data["user_id"])
                    payload = data["payload"]
                    await self._deliver_local(uid, payload)
                except Exception:
                    continue
        except asyncio.CancelledError:
            await pubsub.unsubscribe("paypilot:ws_events")

    async def connect(self, user_id: int, ws: WebSocket) -> None:
        await ws.accept()
        self._connections.setdefault(user_id, set()).add(ws)

    def disconnect(self, user_id: int, ws: WebSocket) -> None:
        conns = self._connections.get(user_id)
        if not conns:
            return
        conns.discard(ws)
        if not conns:
            self._connections.pop(user_id, None)

    async def _deliver_local(self, user_id: int, payload: dict[str, Any]) -> None:
        conns = list(self._connections.get(user_id, ()))
        if not conns:
            return
        text = json.dumps(payload, default=str)
        dead: list[WebSocket] = []
        for ws in conns:
            try:
                await ws.send_text(text)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(user_id, ws)

    async def publish_async(self, user_id: int, payload: dict[str, Any]) -> None:
        if self._redis is not None:
            try:
                await self._redis.publish(
                    "paypilot:ws_events",
                    json.dumps({"user_id": user_id, "payload": payload}, default=str),
                )
                return
            except Exception as exc:
                logger.warning("Redis publish failed (%s); delivering locally.", exc)
        await self._deliver_local(user_id, payload)

    def publish_from_sync(
        self,
        user_id: int,
        entity: str,
        record_id: int,
        action: str,
        updated_at: datetime | None = None,
    ) -> None:
        """Schedule a WebSocket event from synchronous route handlers."""
        payload = {
            "entity": entity,
            "id": record_id,
            "action": action,
            "updated_at": (updated_at or datetime.utcnow()).isoformat(),
        }
        try:
            running_loop = asyncio.get_running_loop()
            running_loop.create_task(self.publish_async(user_id, payload))
            return
        except RuntimeError:
            pass

        if self._loop and self._loop.is_running():
            asyncio.run_coroutine_threadsafe(
                self.publish_async(user_id, payload), self._loop
            )


event_bus = RealtimeEventBus()

