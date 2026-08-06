"""
Feedback 聚合器（B-1 M8 需求沉淀工具）。

⚠️ Sandbox 限制：当前 sandbox 内无真实 α/β 反馈，所以本脚本默认 dry-run 输出"等待反馈"。
触发场景：本地有 ≥ 30 条 feedback/{alpha,beta}-*.md 后启用。

使用：
  python3 scripts/feedback_aggregator.py --source feedback/ [--dry-run]
"""
import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path


CATEGORIES = {
    "feature_request": "3.1 功能新增",
    "performance": "3.2 性能问题",
    "bug": "3.3 缺陷",
    "ui_ux": "3.4 UI/UX",
    "compliance": "3.5 合规与安全",
}


def scan_feedback_files(source_dir: Path) -> dict:
    """扫描 feedback/ 目录，按文件名前缀（alpha-/beta-）分类。"""
    if not source_dir.exists():
        return {"alpha": [], "beta": [], "total": 0}
    alpha, beta = [], []
    for f in source_dir.glob("*.md"):
        name = f.name.lower()
        if name.startswith("alpha-"):
            alpha.append(f)
        elif name.startswith("beta-"):
            beta.append(f)
    return {"alpha": alpha, "beta": beta, "total": len(alpha) + len(beta)}


def main():
    parser = argparse.ArgumentParser(description="聚合 α/β 反馈到 M8_REQUIREMENTS.md")
    parser.add_argument("--source", default="feedback/", help="feedback 文件目录")
    parser.add_argument("--dry-run", action="store_true", help="只统计不写文件")
    parser.add_argument("--output", default="docs/m8-requirements/M8_REQUIREMENTS.md")
    args = parser.parse_args()

    files = scan_feedback_files(Path(args.source))
    print(f"扫描 {args.source}: α={len(files['alpha'])} β={len(files['beta'])} 共 {files['total']} 条")

    MIN_THRESHOLD = 30
    if files["total"] < MIN_THRESHOLD:
        print(f"\n⚠ 当前仅 {files['total']} 条反馈，未达 M8 立项门槛 {MIN_THRESHOLD} 条。")
        print("  维持 docs/m8-requirements/M8_REQUIREMENTS.md 为骨架状态。")
        print("  建议：等待 α/B 真实运行结束后再启用此脚本。")
        if args.dry_run:
            print("\n[dry-run] 不会写入任何文件。")
            return 0
        # 即使条数不足也允许强制写入，但会标 "不充分"
        print("\n（非 dry-run 模式：如需强制生成立即确认 --force）")
        return 0

    # 实际聚合逻辑待真实反馈结构稳定后实现（需先看到 5-10 条真实样例）
    print("\n⚠ 聚合逻辑尚未实现——需要先看到真实 feedback 文件结构样例。")
    print("  当前 sandbox 限制：实现留到 α 团队真实反馈沉淀后。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
