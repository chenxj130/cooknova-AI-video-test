"""M7-C: Capacitor 移动端配置测试。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path("/sandbox/workspace/ai-platform")


def test_capacitor_config_exists():
    """§1 capacitor.config.json 必须存在。"""
    p = REPO / "client" / "capacitor.config.json"
    assert p.exists(), "capacitor.config.json 不存在"


def test_capacitor_config_valid_json():
    """§2 capacitor.config.json 是合法 JSON。"""
    p = REPO / "client" / "capacitor.config.json"
    data = json.loads(p.read_text(encoding="utf-8"))
    assert "appId" in data
    assert "appName" in data
    assert "webDir" in data


def test_app_id_format():
    """§3 appId 必须反向域名格式（iOS/Android 要求）。"""
    p = REPO / "client" / "capacitor.config.json"
    data = json.loads(p.read_text(encoding="utf-8"))
    app_id = data["appId"]
    parts = app_id.split(".")
    assert len(parts) >= 2, f"appId 格式异常：{app_id}"
    for part in parts:
        assert part.isalnum() or "_" in part or part == "" or part.isalpha(), \
            f"appId 段非法：{part}"


def test_web_dir_targets_dist():
    """§4 webDir 必须指向 vite build 输出。"""
    p = REPO / "client" / "capacitor.config.json"
    data = json.loads(p.read_text(encoding="utf-8"))
    assert data["webDir"] == "dist", f"webDir 应为 dist，实际 {data['webDir']}"


def test_no_mixed_content():
    """§5 移动端必须禁止 mixed content（HTTPS only）。"""
    p = REPO / "client" / "capacitor.config.json"
    data = json.loads(p.read_text(encoding="utf-8"))
    assert data.get("android", {}).get("allowMixedContent") is False, \
        "移动端必须禁止 mixed content"


def test_mobile_doc_exists():
    """§6 mobile.md 文档必须存在。"""
    p = REPO / "docs" / "mobile.md"
    assert p.exists(), "docs/mobile.md 不存在"


def test_mobile_doc_covers_required_topics():
    """§7 mobile.md 必须覆盖关键决策/能力/合规。"""
    p = REPO / "docs" / "mobile.md"
    content = p.read_text(encoding="utf-8")
    for topic in ["Capacitor", "iOS", "Android", "Plugin", "🔴", "HTTPS"]:
        assert topic in content, f"mobile.md 缺少章节：{topic}"


def test_mobile_disables_debug_in_release():
    """§8 Release 包必须关闭调试。"""
    p = REPO / "client" / "capacitor.config.json"
    data = json.loads(p.read_text(encoding="utf-8"))
    assert data.get("android", {}).get("webContentsDebuggingEnabled") is False, \
        "Release 包必须关闭 WebContents 调试"