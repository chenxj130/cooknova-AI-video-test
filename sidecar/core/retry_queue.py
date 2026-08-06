"""
Publish 重试队列（M6 K08）。
策略：失败任务入队，指数退避重试，最多 3 次，最终失败转人工。
"""
from __future__ import annotations

import asyncio
import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Optional

log = logging.getLogger("retry_queue")


@dataclass
class RetryItem:
    """重试队列条目（K08）。"""
    retry_id: str
    node_id: str
    payload: dict
    route_mode: str
    watermark_level: str = "standard"
    byok_key_ref: Optional[str] = None
    compliance_token: Optional[str] = None
    attempts: int = 0
    max_attempts: int = 3
    last_error: str = ""
    next_retry_at: float = 0.0
    status: str = "pending"   # pending / retrying / succeeded / failed_permanent
    created_at: float = field(default_factory=time.time)

    def schedule_next(self) -> None:
        """指数退避：1s → 4s → 16s。"""
        self.attempts += 1
        if self.attempts >= self.max_attempts:
            self.status = "failed_permanent"
            return
        backoff = 4 ** (self.attempts - 1)  # 1, 4, 16
        self.next_retry_at = time.time() + backoff
        self.status = "pending"


class RetryQueue:
    """进程内重试队列（M6 简化；生产用 Celery/RQ）。"""

    def __init__(self):
        self._items: dict[str, RetryItem] = {}
        self._lock = asyncio.Lock()
        self._task: Optional[asyncio.Task] = None
        self._running = False

    async def enqueue(self, *, node_id: str, payload: dict, route_mode: str,
                      watermark_level: str = "standard",
                      byok_key_ref: Optional[str] = None,
                      compliance_token: Optional[str] = None,
                      last_error: str = "") -> str:
        async with self._lock:
            item = RetryItem(
                retry_id=str(uuid.uuid4()),
                node_id=node_id, payload=payload, route_mode=route_mode,
                watermark_level=watermark_level,
                byok_key_ref=byok_key_ref, compliance_token=compliance_token,
                last_error=last_error,
                next_retry_at=time.time() + 1,
            )
            self._items[item.retry_id] = item
        log.info("retry enqueued: %s node=%s err=%r", item.retry_id, node_id, last_error[:50])
        return item.retry_id

    async def process_one(self, item: RetryItem) -> bool:
        """单次执行重试；返回 True 表示成功。"""
        from .task_queue import task_queue, TaskEnvelope
        item.status = "retrying"
        env = TaskEnvelope(
            task_id=f"retry-{item.retry_id}-{item.attempts}",
            node_id=item.node_id,
            params=item.payload, route_mode=item.route_mode,
            watermark_level=item.watermark_level,  # type: ignore
            byok_key_ref=item.byok_key_ref, compliance_token=item.compliance_token,
        )
        await task_queue.submit(env)
        # 同步等待（短超时）
        for _ in range(40):
            await asyncio.sleep(0.5)
            t = task_queue.get(env.task_id)
            if t and t.status in {"success", "failed", "canceled"}:
                if t.status == "success":
                    item.status = "succeeded"
                    return True
                item.last_error = t.error or "task failed"
                item.schedule_next()
                return False
        item.last_error = "polling timeout"
        item.schedule_next()
        return False

    async def loop(self) -> None:
        """后台循环：每 2s 扫描就绪项。"""
        self._running = True
        while self._running:
            now = time.time()
            ready = [it for it in self._items.values()
                     if it.status == "pending" and it.next_retry_at <= now]
            for item in ready:
                try:
                    await self.process_one(item)
                except Exception as e:
                    log.exception("retry %s failed: %s", item.retry_id, e)
                    item.last_error = str(e)
                    item.schedule_next()
            await asyncio.sleep(2)

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self.loop())
            log.info("retry queue started")

    def stop(self) -> None:
        self._running = False
        if self._task and not self._task.done():
            self._task.cancel()

    def stats(self) -> dict:
        total = len(self._items)
        succeeded = sum(1 for i in self._items.values() if i.status == "succeeded")
        failed_permanent = sum(1 for i in self._items.values() if i.status == "failed_permanent")
        pending = sum(1 for i in self._items.values() if i.status == "pending")
        return {"total": total, "succeeded": succeeded,
                "failed_permanent": failed_permanent, "pending": pending}

    def list_items(self) -> list[dict]:
        return [
            {"retry_id": i.retry_id, "node_id": i.node_id,
             "attempts": i.attempts, "status": i.status, "last_error": i.last_error}
            for i in self._items.values()
        ]


retry_queue = RetryQueue()