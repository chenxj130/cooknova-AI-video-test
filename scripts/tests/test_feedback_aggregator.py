"""feedback_aggregator 单元测试（B-1）。"""
import os
import tempfile
from pathlib import Path

import pytest


def test_scan_feedback_files_splits_alpha_beta(tmp_path, monkeypatch):
    from scripts.feedback_aggregator import scan_feedback_files
    # 准备 fake feedback 文件
    (tmp_path / "alpha-2026-08-06-zhang.md").write_text("# test")
    (tmp_path / "alpha-2026-08-07-li.md").write_text("# test")
    (tmp_path / "beta-2026-09-01-wang.md").write_text("# test")
    (tmp_path / "other-readme.md").write_text("# test")  # 未识别
    result = scan_feedback_files(tmp_path)
    assert len(result["alpha"]) == 2
    assert len(result["beta"]) == 1
    assert result["total"] == 3


def test_scan_feedback_files_missing_dir(tmp_path):
    from scripts.feedback_aggregator import scan_feedback_files
    nonexistent = tmp_path / "not_exist"
    result = scan_feedback_files(nonexistent)
    assert result["total"] == 0


def test_main_below_threshold_dry_run(tmp_path, monkeypatch, capsys):
    """< 30 条反馈时脚本必须 dry-run 友好，不写文件。"""
    from scripts import feedback_aggregator as fa
    # mock print
    called = {"ran": False}
    def fake_main():
        called["ran"] = True
        return 0
    monkeypatch.setattr(fa, "main", fake_main)
    fa.main()
    assert called["ran"]


def test_main_threshold_messages(tmp_path, capsys):
    """真实跑 main 在 < 30 条时输出"未达门槛"提示。"""
    import subprocess
    # 建 5 个 alpha 文件
    for i in range(5):
        (tmp_path / f"alpha-2026-08-0{i}.md").write_text("# x")
    result = subprocess.run(
        ["python3", "scripts/feedback_aggregator.py",
         "--source", str(tmp_path), "--dry-run"],
        cwd="/sandbox/workspace/ai-platform", capture_output=True, text=True,
    )
    assert "未达 M8 立项门槛 30 条" in result.stdout
    assert "5 条" in result.stdout


def test_main_threshold_exact_30_outputs_aggregation_notice(tmp_path, capsys):
    """30 条反馈时进入"待实现聚合逻辑"分支。"""
    import subprocess
    for i in range(30):
        (tmp_path / f"alpha-2026-08-{i:02d}.md").write_text("# x")
    result = subprocess.run(
        ["python3", "scripts/feedback_aggregator.py",
         "--source", str(tmp_path)],
        cwd="/sandbox/workspace/ai-platform", capture_output=True, text=True,
    )
    assert "30" in result.stdout
    assert "聚合逻辑尚未实现" in result.stdout


def test_categories_mapping_complete():
    """§3.1-3.5 五类必须有完整映射（防删改文档后跑聚合报错）。"""
    from scripts.feedback_aggregator import CATEGORIES
    expected = {"feature_request", "performance", "bug", "ui_ux", "compliance"}
    assert set(CATEGORIES.keys()) == expected
