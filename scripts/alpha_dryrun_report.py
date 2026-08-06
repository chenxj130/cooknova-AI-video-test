"""
Alpha 干跑报告生成（M7）。
基于现有 63 测试结果 + dry-run 5/5，输出"启动就绪"报告。
**注意**：这不是真实 2 周团队运行结果——sandbox 无 GPU/真实 Key/团队。
仅证明"启动路径通畅，所有自动化指标均可采集"。
"""
import asyncio
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

os.environ.setdefault("AI_DATA_DIR", "/tmp")
os.environ.setdefault("AI_SQLITE_PATH", "/tmp/alpha_dryrun.db")


def run_pytest() -> dict:
    """跑全量 Sidecar 测试，统计 pass/fail。"""
    # 预装依赖（sandbox 跨 shell session 状态不一致）
    subprocess.run(
        ["pip", "install", "--quiet",
         "httpx", "pyyaml", "fastapi", "uvicorn[standard]",
         "aiosqlite", "pydantic", "pydantic-settings",
         "pytest", "pytest-asyncio", "packaging",
         "asyncpg", "sqlalchemy", "cryptography",
         "pyjwt[crypto]", "passlib"],
        capture_output=True, timeout=120,
    )
    # cwd 必须是 ai-platform 根（pytest.ini pythonpath=.）
    result = subprocess.run(
        ["python3", "-m", "pytest", "sidecar/tests/", "-q", "--tb=no"],
        cwd="/sandbox/workspace/ai-platform",
        capture_output=True, text=True, timeout=180,
        env={**os.environ,
             "PYTHONPATH": "/sandbox/workspace/ai-platform",
             "AI_DATA_DIR": "/tmp/ai_m6",
             "AI_SQLITE_PATH": "/tmp/ai_m6/sidecar.db"},
    )
    output = result.stdout + result.stderr
    import re
    m = re.search(r"(\d+)\s+passed", output)
    n_passed = int(m.group(1)) if m else 0
    m2 = re.search(r"(\d+)\s+failed", output)
    n_failed = int(m2.group(1)) if m2 else 0
    return {"passed": n_passed, "failed": n_failed,
            "exit_code": result.returncode,
            "stderr_tail": result.stderr[-800:] if result.stderr else "",
            "stdout_tail": result.stdout[-500:] if result.stdout else ""}


def run_dryrun() -> dict:
    """跑 Alpha dry-run，5 项验收。"""
    result = subprocess.run(
        ["python3", "/sandbox/workspace/ai-platform/scripts/alpha_dryrun.py"],
        capture_output=True, text=True, timeout=60,
        env={**os.environ, "PYTHONPATH": "/sandbox/workspace/ai-platform/sidecar:/sandbox/workspace/ai-platform/shared/python:/sandbox/workspace/ai-platform/server:/sandbox/workspace/ai-platform"},
    )
    return {
        "exit_code": result.returncode,
        "output": result.stdout,
        "all_pass": result.returncode == 0,
    }


def build_report() -> dict:
    pytest_res = run_pytest()
    dryrun_res = run_dryrun()
    return {
        "report_type": "alpha_dryrun",
        "issued_at": datetime.now(timezone.utc).isoformat(),
        "scope": "Alpha 启动就绪检查（sandbox 环境，非真实团队 2 周运行）",
        "test_suite": pytest_res,
        "alpha_dryrun": dryrun_res,
        "verdict": {
            "tests_pass": pytest_res["passed"] >= 60 and pytest_res["failed"] == 0,
            "dryrun_pass": dryrun_res["all_pass"],
            "ready_for_alpha_team": (
                pytest_res["passed"] >= 60 and pytest_res["failed"] == 0
                and dryrun_res["all_pass"]
            ),
        },
        "next_steps": [
            "1. 团队 5-10 人启动自用（按 docs/alpha-launch.md）",
            "2. 每日采集指标（python3 scripts/alpha_metrics.py --since <d> --until <d>）",
            "3. 2 周后按 5 项指标验收：崩溃率 < 0.5% / 成功率 ≥ 95% / 成本偏差 < 20% / 🔴 0 绕过 / 对账 0 差错",
            "4. 5 项达标 → 启动 Beta 邀请制",
        ],
        "caveats": [
            "本报告基于 sandbox 自动化测试 + dry-run 演示，非真实团队 2 周运行结果",
            "Alpha 真实指标需团队启动后通过 scripts/alpha_metrics.py 采集",
            "GPU / 真实 Key / 团队用户需在生产环境部署后才有意义",
        ],
    }


def main():
    r = build_report()
    print(json.dumps(r, ensure_ascii=False, indent=2))

    out_path = Path("/tmp/alpha_dryrun_report.json")
    out_path.write_text(json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\n{'=' * 60}")
    print("Alpha 干跑报告")
    print(f"{'=' * 60}")
    v = r["verdict"]
    print(f"  测试通过：{r['test_suite']['passed']} passed / {r['test_suite']['failed']} failed")
    print(f"  Alpha dry-run 5 项：{'✅ PASS' if r['alpha_dryrun']['all_pass'] else '❌ FAIL'}")
    print(f"  综合就绪：{'✅ 启动 Alpha 团队测试' if v['ready_for_alpha_team'] else '❌ 需修复'}")
    print(f"  报告路径：{out_path}")

    return 0 if v["ready_for_alpha_team"] else 1


if __name__ == "__main__":
    sys.exit(main())