"""
任务中心（V0.2 §2.2.2）：
  - 双通道队列：BYOK / RELAY 在内存里分别调度
  - 状态机：pending → running → success/failed/canceled
  - 进度上报：每个 task 有 SSE / 轮询接口
  - 断点续跑：M0 阶段为内存重启重置（重启后会从 SQLite 拉未完成项重排队）
"""
from __future__ import annotations

import asyncio
import json
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import aiosqlite

from ai_platform_protocol import (
    ComplianceLevel,
    RouteMode,
    Task,
    TaskStatus,
    WatermarkLevel,
)
from .config import settings

log = logging.getLogger("task_queue")


class TaskEnvelope:
    """队列内部使用，携带路由/水印/合规令牌等提交时上下文"""

    def __init__(self, task_id: str, node_id: str, params: dict,
                 route_mode: RouteMode, watermark_level: WatermarkLevel,
                 byok_key_ref: Optional[str] = None,
                 compliance_token: Optional[str] = None,
                 operator: str = "local-user",
                 priority: int = 5,
                 timeout_seconds: int = 600):
        self.task_id = task_id
        self.node_id = node_id
        self.params = params
        self.route_mode = route_mode
        self.watermark_level = watermark_level
        self.byok_key_ref = byok_key_ref
        self.compliance_token = compliance_token
        self.operator = operator
        self.priority = priority
        self.timeout_seconds = timeout_seconds

    def to_row(self) -> dict:
        return {
            "id": self.task_id, "node_id": self.node_id,
            "params": json.dumps(self.params, ensure_ascii=False),
            "route_mode": self.route_mode.value,
            "watermark_level": self.watermark_level.value,
            "byok_key_ref": self.byok_key_ref,
            "compliance_token": self.compliance_token,
            "operator": self.operator,
            "priority": self.priority,
            "timeout_seconds": self.timeout_seconds,
        }


class TaskQueue:
    def __init__(self):
        self._queues: dict[RouteMode, asyncio.PriorityQueue] = {
            RouteMode.BYOK: asyncio.PriorityQueue(),
            RouteMode.RELAY: asyncio.PriorityQueue(),
        }
        self._tasks: dict[str, Task] = {}
        self._subscribers: dict[str, list[asyncio.Queue]] = {}  # SSE 订阅
        self._db_path: Path = settings.sqlite_path
        self._lock = asyncio.Lock()
        self._initialized = False

    async def init(self) -> None:
        if self._initialized:
            return
        async with aiosqlite.connect(self._db_path) as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS task (
                    id TEXT PRIMARY KEY,
                    node_id TEXT NOT NULL,
                    params TEXT NOT NULL,
                    route_mode TEXT NOT NULL,
                    watermark_level TEXT NOT NULL,
                    byok_key_ref TEXT,
                    status TEXT NOT NULL,
                    progress INTEGER NOT NULL DEFAULT 0,
                    result TEXT,
                    error TEXT,
                    compliance_token TEXT,
                    operator TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            async with db.execute("PRAGMA table_info(task)") as cur:
                cols = {row[1] for row in await cur.fetchall()}
            if "byok_key_ref" not in cols:
                await db.execute("ALTER TABLE task ADD COLUMN byok_key_ref TEXT")
            if "operator" not in cols:
                await db.execute("ALTER TABLE task ADD COLUMN operator TEXT")
            await db.execute("CREATE INDEX IF NOT EXISTS idx_task_status ON task(status)")
            await db.commit()
        self._initialized = True

    # ---------------- 提交 ----------------
    async def submit(self, env: TaskEnvelope) -> Task:
        await self.init()
        now = datetime.now(timezone.utc).isoformat()
        task = Task(
            id=env.task_id, node_id=env.node_id, params=env.params,
            route_mode=env.route_mode, watermark_level=env.watermark_level,
            status=TaskStatus.PENDING, progress=0,
            compliance_token=env.compliance_token,
            created_at=now, updated_at=now,
        )
        async with self._lock:
            self._tasks[task.id] = task
            async with aiosqlite.connect(self._db_path) as db:
                await db.execute(
                    """INSERT INTO task (id, node_id, params, route_mode, watermark_level,
                                        byok_key_ref, status, progress, compliance_token,
                                        operator, created_at, updated_at)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (task.id, task.node_id, json.dumps(task.params, ensure_ascii=False),
                     task.route_mode.value, task.watermark_level.value,
                     env.byok_key_ref,
                     task.status.value, task.progress, task.compliance_token,
                     env.operator,
                     task.created_at, task.updated_at),
                )
                await db.commit()
            # 优先级取反使数字小者先跑
            await self._queues[env.route_mode].put((-env.priority, env.task_id))
        log.info("task submitted: %s node=%s route=%s", task.id, task.node_id, env.route_mode.value)
        return task

    # ---------------- 调度 ----------------
    async def _worker_loop(self, route: RouteMode) -> None:
        from .capability import execute_envelope
        from .byok import resolve_byok_key
        while True:
            try:
                _, task_id = await self._queues[route].get()
            except RuntimeError:
                # event loop 已关闭，安静退出
                return
            task = self._tasks.get(task_id)
            if task is None or task.status in {TaskStatus.CANCELED, TaskStatus.SUCCESS}:
                continue
            try:
                await self._update_status(task_id, TaskStatus.RUNNING, 5)
                env = await self._reconstruct_envelope(task_id)
                if env is None:
                    continue
                log.info("worker pickup task=%s route=%s env.byok_key_ref=%r",
                         task_id, env.route_mode.value, env.byok_key_ref)
                api_key = await resolve_byok_key(env.byok_key_ref) if env.route_mode == RouteMode.BYOK else settings.relay_auth_token
                result = await asyncio.wait_for(
                    execute_envelope(env, api_key), timeout=env.timeout_seconds,
                )
                await self._finish(task_id, TaskStatus.SUCCESS, result)
            except asyncio.TimeoutError:
                await self._finish(task_id, TaskStatus.FAILED, None, "timeout")
            except PermissionError as e:
                await self._finish(task_id, TaskStatus.FAILED, None, f"compliance: {e}")
            except Exception as e:
                log.exception("task failed: %s", task_id)
                await self._finish(task_id, TaskStatus.FAILED, None, str(e))
            finally:
                self._queues[route].task_done()

    async def start(self, workers_byok: int = 2, workers_relay: int = 1) -> None:
        await self.init()
        for _ in range(workers_byok):
            asyncio.create_task(self._worker_loop(RouteMode.BYOK))
        for _ in range(workers_relay):
            asyncio.create_task(self._worker_loop(RouteMode.RELAY))
        log.info("task queue started: byok=%d relay=%d", workers_byok, workers_relay)

    # ---------------- 持久化辅助 ----------------
    async def _reconstruct_envelope(self, task_id: str) -> Optional[TaskEnvelope]:
        async with aiosqlite.connect(self._db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM task WHERE id=?", (task_id,)) as cur:
                row = await cur.fetchone()
        if not row:
            return None
        d = dict(row)
        return TaskEnvelope(
            task_id=d["id"], node_id=d["node_id"],
            params=json.loads(d["params"]),
            route_mode=RouteMode(d["route_mode"]),
            watermark_level=WatermarkLevel(d["watermark_level"]),
            byok_key_ref=d.get("byok_key_ref"),
            compliance_token=d.get("compliance_token"),
            operator=d.get("operator", "local-user"),
        )

    async def _update_status(self, task_id: str, status: TaskStatus, progress: int) -> None:
        now = datetime.now(timezone.utc).isoformat()
        async with self._lock:
            t = self._tasks.get(task_id)
            if t:
                t.status = status; t.progress = progress; t.updated_at = now
            async with aiosqlite.connect(self._db_path) as db:
                await db.execute(
                    "UPDATE task SET status=?, progress=?, updated_at=? WHERE id=?",
                    (status.value, progress, now, task_id),
                )
                await db.commit()
        await self._notify(task_id)

    async def _finish(self, task_id: str, status: TaskStatus,
                      result: Optional[dict], error: Optional[str] = None) -> None:
        now = datetime.now(timezone.utc).isoformat()
        async with self._lock:
            t = self._tasks.get(task_id)
            if t:
                t.status = status; t.progress = 100 if status == TaskStatus.SUCCESS else t.progress
                t.result = result; t.error = error; t.updated_at = now
            async with aiosqlite.connect(self._db_path) as db:
                await db.execute(
                    "UPDATE task SET status=?, progress=?, result=?, error=?, updated_at=? WHERE id=?",
                    (status.value, t.progress if t else 100,
                     json.dumps(result, ensure_ascii=False) if result else None,
                     error, now, task_id),
                )
                await db.commit()
        await self._notify(task_id)

    # ---------------- 查询 / 订阅 ----------------
    def get(self, task_id: str) -> Optional[Task]:
        return self._tasks.get(task_id)

    def list(self, limit: int = 50, status: Optional[TaskStatus] = None) -> list[Task]:
        items = list(self._tasks.values())
        if status:
            items = [t for t in items if t.status == status]
        items.sort(key=lambda t: t.created_at, reverse=True)
        return items[:limit]

    async def subscribe(self, task_id: str) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=64)
        self._subscribers.setdefault(task_id, []).append(q)
        return q

    async def _notify(self, task_id: str) -> None:
        for q in self._subscribers.get(task_id, []):
            try:
                t = self._tasks.get(task_id)
                if t:
                    await q.put(t)
            except asyncio.QueueFull:
                pass

    async def cancel(self, task_id: str) -> bool:
        t = self._tasks.get(task_id)
        if not t or t.status in {TaskStatus.SUCCESS, TaskStatus.FAILED, TaskStatus.CANCELED}:
            return False
        await self._finish(task_id, TaskStatus.CANCELED, None, "user canceled")
        return True


task_queue = TaskQueue()