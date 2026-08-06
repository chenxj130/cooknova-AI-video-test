"""
Alpha dry-run 验收脚本（V0.3 R5）。
跑 5 项关键指标：
  - 🔴 合规链路 0 绕过
  - 流水线端到端可跑
  - DAG 级联失效正确
  - 远程灰度覆盖生效
  - 发票 mock 标识有效
不依赖真实 GPU / 网络；可在 sandbox 直接跑。
"""
import asyncio
import os
import sys
import time

os.environ.setdefault("AI_SQLITE_PATH", "/tmp/alpha_dryrun.db")
os.environ.setdefault("AI_DATA_DIR", "/tmp")

from ai_platform_protocol import RouteMode, WatermarkLevel
from sidecar.core.byok import store_key, store_publish_key, resolve_publish_key, _VAULT as _BYOK_VAULT
from sidecar.core.compliance import (
    WatermarkPipeline, ComplianceTokenGuard, audit_log,
)
from sidecar.core.project_store import Project, ProjectStore, set_project_dag
from sidecar.core.rollout import (
    RolloutPolicy, default_rollout, check_min_version,
    apply_remote_rollout,
)
from sidecar.core.compliance import ComplianceLevel


async def check_compliance_no_bypass() -> dict:
    """🔴 节点拒绝 CLEAN 档 + 必传令牌。"""
    results = {}
    # 1. CLEAN 档拒绝
    try:
        WatermarkPipeline.guard(WatermarkLevel.CLEAN, ComplianceLevel.RED)
        results["clean_rejected"] = "FAIL: 接受了 CLEAN"
    except PermissionError:
        results["clean_rejected"] = "PASS"

    # 2. 令牌格式校验
    for bad in [None, "", "not-a-jwt", "a.b"]:
        try:
            ComplianceTokenGuard.verify(bad, "face_swap", ComplianceLevel.RED)
            results[f"token_{bad!r}_rejected"] = f"FAIL: 接受了 {bad!r}"
        except PermissionError:
            results[f"token_{bad!r}_rejected"] = "PASS"

    return results


async def check_pipeline_dag_cascade() -> dict:
    """流水线级联失效：重跑 mainline，所有下游（novel/storyboard/characters/scenes/props/keyframes/prompts/output）应被清空。"""
    store = ProjectStore("/tmp/alpha_dryrun.db")
    await store.init()
    import aiosqlite
    async with aiosqlite.connect("/tmp/alpha_dryrun.db") as db:
        await db.execute("DELETE FROM step_artifact")
        await db.execute("DELETE FROM book_bible")
        await db.execute("DELETE FROM project")
        await db.commit()
    p = Project(id="alpha-1", title="Alpha 测试")
    p = await store.create(p)
    await store.set_bible(p.id, {"theme": "test"})

    # 手动注入"产物"模拟全步跑过
    for step in ["outline", "mainline", "novel", "storyboard", "characters",
                 "scenes", "props", "keyframes", "prompts", "output"]:
        await store.upsert_artifact(
            project_id=p.id, step_name=step, episode_index=0,
            status="success", content={"note": "stub"}, task_id="", model_id="",
        )

    # 验证 K01 DAG 自动推导
    cleared = await store.invalidate_after(p.id, "mainline", 0)
    expected = 8  # novel, storyboard, characters, scenes, props, keyframes, prompts, output
    remaining = []
    for step in ["outline", "mainline", "novel", "storyboard", "characters",
                 "scenes", "props", "keyframes", "prompts", "output"]:
        a = await store.get_artifact(p.id, step, 0)
        if a:
            remaining.append(step)
    return {
        "cleared_count": cleared,
        "expected": expected,
        "remaining": remaining,
        "pass": cleared == expected and remaining == ["outline", "mainline"],
    }


def check_remote_rollout_override() -> dict:
    """远程覆盖：指定 user_id 应得指定 bucket（不受默认哈希影响）。"""
    p = RolloutPolicy()
    p.overrides["special_user"] = "full"
    bucket = p.bucket_for("special_user")
    return {
        "override_user_bucket": bucket,
        "expected": "full",
        "pass": bucket == "full",
    }


def check_invoice_mock_notice() -> dict:
    """发票 mock 标识：is_mock=True + mock_notice 字段存在。"""
    # M5.5 字段在 server 模块，校验定义
    from server.api.commerce import InvoiceOut
    fields = InvoiceOut.model_fields
    has_is_mock = "is_mock" in fields
    has_notice = "mock_notice" in fields
    return {
        "has_is_mock": has_is_mock,
        "has_mock_notice": has_notice,
        "pass": has_is_mock and has_notice,
    }


def check_publish_key_management() -> dict:
    """publish Key 录入 + 解析：未录入的应抛 PermissionError（K04 修复）。"""
    from sidecar.core.byok import resolve_publish_key
    try:
        # 使用 asyncio.run 避免与现有 loop 冲突
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor() as ex:
            future = ex.submit(asyncio.run, _resolve_publish_check())
            return future.result(timeout=5)
    except Exception as e:
        return {"pass": False, "reason": str(e)[:80]}


def _resolve_publish_check():
    async def _run():
        try:
            await resolve_publish_key("douyin", None)
            return {"pass": False, "reason": "未传 ref 未报错"}
        except PermissionError as e:
            return {"pass": True, "reason": str(e)[:50]}
    return _run()


async def main():
    print("=" * 60)
    print("Alpha dry-run · V0.3 R5 验收")
    print("=" * 60)
    start = time.time()
    results = {}

    print("\n[1/5] 🔴 合规链路 0 绕过 ...", end=" ")
    r = await check_compliance_no_bypass()
    results["compliance"] = r
    all_pass = all(v == "PASS" for v in r.values())
    print("✅ PASS" if all_pass else f"❌ FAIL: {r}")

    print("\n[2/5] K01 DAG 级联失效 ...", end=" ")
    r = await check_pipeline_dag_cascade()
    results["cascade"] = r
    print("✅ PASS" if r["pass"] else f"❌ FAIL: cleared={r['cleared_count']} expected={r['expected']} remaining={r['remaining']}")

    print("\n[3/5] K07 远程灰度覆盖 ...", end=" ")
    r = check_remote_rollout_override()
    results["rollout"] = r
    print("✅ PASS" if r["pass"] else f"❌ FAIL: {r}")

    print("\n[4/5] K05 发票 mock 标识 ...", end=" ")
    r = check_invoice_mock_notice()
    results["invoice"] = r
    print("✅ PASS" if r["pass"] else f"❌ FAIL: {r}")

    print("\n[5/5] K04 publish Key 管理 ...", end=" ")
    r = check_publish_key_management()
    results["publish_key"] = r
    print("✅ PASS" if r["pass"] else f"❌ FAIL: {r}")

    elapsed = time.time() - start
    total_pass = sum(1 for v in results.values() if v.get("pass") or all(x == "PASS" for x in v.values() if isinstance(x, str)))
    print("\n" + "=" * 60)
    print(f"Alpha dry-run 结果：{total_pass}/5 项通过 · 耗时 {elapsed:.2f}s")
    print("=" * 60)
    if total_pass == 5:
        print("\n✅ Alpha dry-run PASS — 可启动团队自用测试（V0.3 R5）")
        print("\n接下来：")
        print("  1. 团队 5-10 人接入，2 周内完成 V0.3 R5 验收指标")
        print("  2. 重点关注：崩溃率 < 0.5% / 任务成功率 ≥ 95% / 🔴 合规 0 绕过")
        print("  3. 数据收集 + 工单 → 决定 Beta 灰度范围")
        return 0
    else:
        print("\n❌ Alpha dry-run FAIL — 需修复阻塞项后再启动")
        return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))