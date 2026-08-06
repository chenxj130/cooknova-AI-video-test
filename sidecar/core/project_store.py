"""
项目域数据模型（M1）。
V0.2 §2.2.6：Project 1─n Episode 1─n StepArtifact；BookBible 为项目级全局设定。
Sidecar SQLite 扩展，与 task / audit_log 同库。
"""
from __future__ import annotations

import asyncio
import json
import logging
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import aiosqlite

log = logging.getLogger("project_store")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id() -> str:
    return str(uuid.uuid4())


@dataclass
class Project:
    id: str
    title: str
    content_scheme: str = "AI短剧"     # 截图中的"内容方案"
    target_episodes: int = 200         # 目标集数
    aspect_ratio: str = "竖屏 9:16"
    language: str = "简体中文"
    style: str = "仿真人剧"
    text_model: str = "deepseek-v4-flash"
    image_model: str = "本地模型(不消耗云端算力)"
    image_resolution: str = "3840x2160"
    video_model: str = "本地模型(不消耗云端算力)"
    video_resolution: str = "480p"
    created_at: str = ""
    updated_at: str = ""

    def to_row(self) -> dict:
        return asdict(self)


@dataclass
class BookBible:
    project_id: str
    content: dict[str, Any] = field(default_factory=dict)
    updated_at: str = ""


class ProjectStore:
    """项目域持久化。初始化时建表 + 兼容老库。"""

    def __init__(self, db_path: Path):
        self._path = db_path
        self._initialized = False
        self._lock = asyncio.Lock()

    async def init(self) -> None:
        if self._initialized:
            return
        async with self._lock, aiosqlite.connect(self._path) as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS project (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    content_scheme TEXT NOT NULL,
                    target_episodes INTEGER NOT NULL,
                    aspect_ratio TEXT NOT NULL,
                    language TEXT NOT NULL,
                    style TEXT NOT NULL,
                    text_model TEXT NOT NULL,
                    image_model TEXT NOT NULL,
                    image_resolution TEXT NOT NULL,
                    video_model TEXT NOT NULL,
                    video_resolution TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS book_bible (
                    project_id TEXT PRIMARY KEY,
                    content TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(project_id) REFERENCES project(id) ON DELETE CASCADE
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS step_artifact (
                    id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    episode_index INTEGER NOT NULL DEFAULT 0,
                    step_name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    content TEXT NOT NULL,
                    task_id TEXT,
                    model_id TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(project_id) REFERENCES project(id) ON DELETE CASCADE
                )
            """)
            await db.execute("CREATE INDEX IF NOT EXISTS idx_artifact_project ON step_artifact(project_id, step_name)")
            await db.execute("CREATE INDEX IF NOT EXISTS idx_artifact_episode ON step_artifact(project_id, episode_index, step_name)")
            await db.commit()
        self._initialized = True

    # ---------------- Project CRUD ----------------
    async def create(self, p: Project) -> Project:
        await self.init()
        if not p.id:
            p.id = _new_id()
        if not p.created_at:
            p.created_at = p.updated_at = _now()
        async with aiosqlite.connect(self._path) as db:
            await db.execute(
                """INSERT INTO project (id,title,content_scheme,target_episodes,aspect_ratio,
                                        language,style,text_model,image_model,image_resolution,
                                        video_model,video_resolution,created_at,updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (p.id, p.title, p.content_scheme, p.target_episodes, p.aspect_ratio,
                 p.language, p.style, p.text_model, p.image_model, p.image_resolution,
                 p.video_model, p.video_resolution, p.created_at, p.updated_at),
            )
            await db.commit()
        return p

    async def get(self, pid: str) -> Optional[Project]:
        await self.init()
        async with aiosqlite.connect(self._path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM project WHERE id=?", (pid,)) as cur:
                row = await cur.fetchone()
        if not row:
            return None
        return Project(**dict(row))

    async def list(self, limit: int = 50) -> list[Project]:
        await self.init()
        async with aiosqlite.connect(self._path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM project ORDER BY updated_at DESC LIMIT ?", (limit,)) as cur:
                rows = await cur.fetchall()
        return [Project(**dict(r)) for r in rows]

    async def update(self, pid: str, **fields) -> Optional[Project]:
        await self.init()
        p = await self.get(pid)
        if not p:
            return None
        for k, v in fields.items():
            if hasattr(p, k):
                setattr(p, k, v)
        p.updated_at = _now()
        async with aiosqlite.connect(self._path) as db:
            await db.execute(
                """UPDATE project SET title=?, content_scheme=?, target_episodes=?, aspect_ratio=?,
                       language=?, style=?, text_model=?, image_model=?, image_resolution=?,
                       video_model=?, video_resolution=?, updated_at=?
                   WHERE id=?""",
                (p.title, p.content_scheme, p.target_episodes, p.aspect_ratio, p.language, p.style,
                 p.text_model, p.image_model, p.image_resolution, p.video_model,
                 p.video_resolution, p.updated_at, p.id),
            )
            await db.commit()
        return p

    async def delete(self, pid: str) -> bool:
        await self.init()
        async with aiosqlite.connect(self._path) as db:
            cur = await db.execute("DELETE FROM project WHERE id=?", (pid,))
            await db.commit()
            return (cur.rowcount or 0) > 0

    # ---------------- Book Bible ----------------
    async def get_bible(self, pid: str) -> BookBible:
        await self.init()
        async with aiosqlite.connect(self._path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM book_bible WHERE project_id=?", (pid,)) as cur:
                row = await cur.fetchone()
        if not row:
            return BookBible(project_id=pid, content={}, updated_at=_now())
        return BookBible(project_id=pid, content=json.loads(row["content"]), updated_at=row["updated_at"])

    async def set_bible(self, pid: str, content: dict) -> BookBible:
        await self.init()
        now = _now()
        async with aiosqlite.connect(self._path) as db:
            await db.execute(
                """INSERT INTO book_bible (project_id, content, updated_at) VALUES (?,?,?)
                   ON CONFLICT(project_id) DO UPDATE SET content=excluded.content, updated_at=excluded.updated_at""",
                (pid, json.dumps(content, ensure_ascii=False), now),
            )
            await db.commit()
        return BookBible(project_id=pid, content=content, updated_at=now)

    # ---------------- Step Artifacts ----------------
    async def get_artifact(self, pid: str, step: str, episode_index: int = 0) -> Optional[dict]:
        await self.init()
        async with aiosqlite.connect(self._path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                """SELECT * FROM step_artifact
                   WHERE project_id=? AND step_name=? AND episode_index=?
                   ORDER BY updated_at DESC LIMIT 1""",
                (pid, step, episode_index),
            ) as cur:
                row = await cur.fetchone()
        if not row:
            return None
        d = dict(row)
        d["content"] = json.loads(d["content"])
        return d

    async def list_artifacts(self, pid: str) -> list[dict]:
        await self.init()
        async with aiosqlite.connect(self._path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                """SELECT * FROM step_artifact WHERE project_id=? ORDER BY updated_at DESC""",
                (pid,),
            ) as cur:
                rows = await cur.fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["content"] = json.loads(d["content"])
            out.append(d)
        return out

    async def upsert_artifact(self, *, project_id: str, step_name: str, episode_index: int,
                              status: str, content: dict, task_id: str = "", model_id: str = "") -> dict:
        await self.init()
        now = _now()
        existing = await self.get_artifact(project_id, step_name, episode_index)
        if existing:
            aid = existing["id"]
            async with aiosqlite.connect(self._path) as db:
                await db.execute(
                    """UPDATE step_artifact SET status=?, content=?, task_id=?, model_id=?, updated_at=?
                       WHERE id=?""",
                    (status, json.dumps(content, ensure_ascii=False), task_id, model_id, now, aid),
                )
                await db.commit()
        else:
            aid = _new_id()
            async with aiosqlite.connect(self._path) as db:
                await db.execute(
                    """INSERT INTO step_artifact (id, project_id, episode_index, step_name, status,
                                                  content, task_id, model_id, created_at, updated_at)
                       VALUES (?,?,?,?,?,?,?,?,?,?)""",
                    (aid, project_id, episode_index, step_name, status,
                     json.dumps(content, ensure_ascii=False), task_id, model_id, now, now),
                )
                await db.commit()
        return {
            "id": aid, "project_id": project_id, "step_name": step_name,
            "episode_index": episode_index, "status": status, "content": content,
            "task_id": task_id, "model_id": model_id,
            "created_at": existing["created_at"] if existing else now, "updated_at": now,
        }

    async def invalidate_after(self, pid: str, step_name: str, episode_index: int = 0) -> int:
        """
        K01 修复（M5.5）：级联失效改为 DAG 自动推导。
        不再硬编码 step 顺序，而是从传入的 DAG（step 列表 + depends_on）推导下游。
        """
        await self.init()
        # 调用方在 ProjectStore 初始化时传入 dag（模块级变量，可被外部覆盖）
        dag = getattr(self, "_dag", None)
        if dag is None:
            # 兼容：fallback 到默认顺序（与原行为一致）
            dag = DEFAULT_STEP_DAG

        # BFS 找 step_name 的所有下游
        downstream: set[str] = set()
        queue = [step_name]
        while queue:
            current = queue.pop()
            for step in dag:
                if step["name"] in downstream:
                    continue
                if current in step.get("depends_on", []):
                    downstream.add(step["name"])
                    queue.append(step["name"])

        if not downstream:
            return 0
        placeholders = ",".join("?" * len(downstream))
        import aiosqlite
        async with aiosqlite.connect(self._path) as db:
            cur = await db.execute(
                f"""DELETE FROM step_artifact
                    WHERE project_id=? AND episode_index=? AND step_name IN ({placeholders})""",
                [pid, episode_index, *downstream],
            )
            await db.commit()
            return cur.rowcount or 0


# 默认 step DAG（与 orchestrator.PIPELINE_YAML 同步）
DEFAULT_STEP_DAG = [
    {"name": "outline", "depends_on": []},
    {"name": "mainline", "depends_on": ["outline"]},
    {"name": "novel", "depends_on": ["mainline"]},
    {"name": "storyboard", "depends_on": ["novel"]},
    {"name": "characters", "depends_on": ["mainline"]},
    {"name": "scenes", "depends_on": ["mainline"]},
    {"name": "props", "depends_on": ["mainline"]},
    {"name": "keyframes", "depends_on": ["storyboard", "characters", "scenes"]},
    {"name": "prompts", "depends_on": ["keyframes"]},
    {"name": "output", "depends_on": ["keyframes", "prompts"]},
    {"name": "keyframe_images", "depends_on": ["keyframes"]},  # M3 executor 产物
    {"name": "video_clips", "depends_on": ["prompts"]},        # M3 executor 产物
]


def set_project_dag(dag: list[dict]) -> None:
    """全局设置 ProjectStore 使用的 DAG（编排器启动时调用）。"""
    global DEFAULT_STEP_DAG
    DEFAULT_STEP_DAG = dag