"""Unit, integration, and security tests for the local AnatomyGuard MCP server."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from anatomy_guard.adapters.mcp_server import MCPAnatomyService, create_mcp_server


def test_mcp_service_lists_builtin_rulesets_only_by_default() -> None:
    service = MCPAnatomyService()
    result = service.list_rulesets()

    assert result["custom_rules_enabled"] is False
    ids = {entry["id"] for entry in result["rulesets"]}
    assert "human_standard" in ids
    assert "upper_limb" in ids
    assert all(entry["source"] == "builtin" for entry in result["rulesets"])


def test_mcp_service_describes_ruleset() -> None:
    service = MCPAnatomyService()
    info = service.describe_ruleset("human_standard")

    assert info["id"] == "human_standard"
    assert info["units"] == "deg"
    assert "shoulder" in info["joints"]
    assert info["joints"]["shoulder"]["pose_keys"] == ["left_shoulder", "right_shoulder"]
    assert info["joints"]["forearm"]["axes"]["pronation"]["positive"] == "pronation"
    assert any(c["id"] == "scapulohumeral_rhythm_abduction" for c in info["constraints"])


def test_mcp_service_validate_and_self_correction_loop() -> None:
    service = MCPAnatomyService()
    broken = service.validate_pose(
        joints={
            "right_scapula": {"upward_rotation": 30.0},
            "right_shoulder": {"abduction": 90.0, "axial_rotation": -70.0},
            "right_elbow": {"flexion": 90.0},
            "right_forearm": {"pronation": -180.0},
        },
        pose_id="agent_attempt_1",
    )

    assert broken["status"] == "fail"
    assert broken["passed"] is False
    assert broken["pose_id"] == "agent_attempt_1"
    assert broken["violations"][0]["rule_id"] == "hard_limit:right_forearm.pronation"

    # LLM feeds suggested_pose back into validate_pose (-90 deg is valid hard limit, comfort warn)
    fixed = service.validate_pose(joints=broken["suggested_pose"], pose_id="agent_attempt_2")
    assert fixed["status"] == "warn"
    assert fixed["passed"] is True


@pytest.mark.parametrize(
    "malicious_id",
    [
        "../spec/rules/human_standard.yaml",
        "..\\..\\Windows\\win.ini",
        "/etc/passwd",
        "C:\\Users\\secret.yaml",
        "human_standard.yaml",
        "../human_standard",
        "",
    ],
)
def test_mcp_security_blocks_path_traversal_in_ruleset_id(malicious_id: str) -> None:
    service = MCPAnatomyService()
    with pytest.raises(ValueError, match="Invalid ruleset identifier"):
        service.validate_pose(
            joints={"right_elbow": {"flexion": 30.0}},
            ruleset=malicious_id,
        )


def test_mcp_security_blocks_extends_escape_outside_sandbox(tmp_path: Path) -> None:
    outside_dir = tmp_path / "outside"
    sandbox_dir = tmp_path / "sandbox"
    outside_dir.mkdir()
    sandbox_dir.mkdir()

    secret_file = outside_dir / "escape_target.yaml"
    secret_file.write_text(
        'schema_version: "0.1.0"\nid: "secret"\njoints: {}\n',
        encoding="utf-8",
    )

    evil_rule = sandbox_dir / "evil_custom.yaml"
    evil_rule.write_text(
        'schema_version: "0.1.0"\n'
        'id: "evil_custom"\n'
        'extends: "../outside/escape_target.yaml"\n',
        encoding="utf-8",
    )

    service = MCPAnatomyService(rules_dir=sandbox_dir)
    with pytest.raises(PermissionError, match="outside allowed rule directories"):
        service.validate_pose(
            joints={"right_elbow": {"flexion": 30.0}},
            ruleset="evil_custom",
        )


def test_mcp_allows_safe_custom_rules_dir(tmp_path: Path) -> None:
    custom_rule = tmp_path / "stylized_demo.yaml"
    custom_rule.write_text(
        'schema_version: "0.1.0"\n'
        'id: "stylized_demo"\n'
        'extends: "human_standard"\n'
        "overrides:\n"
        "  joints:\n"
        "    elbow:\n"
        "      axes:\n"
        "        flexion:\n"
        "          hard_min: -25.0\n",
        encoding="utf-8",
    )

    service = MCPAnatomyService(rules_dir=tmp_path)
    listed = service.list_rulesets()
    assert listed["custom_rules_enabled"] is True
    assert any(r["id"] == "stylized_demo" and r["source"] == "custom" for r in listed["rulesets"])

    report = service.validate_pose(
        joints={"right_elbow": {"flexion": -20.0}},
        ruleset="stylized_demo",
    )
    assert report["passed"] is True


def test_mcp_security_rejects_oversized_joint_payload() -> None:
    service = MCPAnatomyService()
    huge_joints = {f"joint_{i}": {"x": 0.0} for i in range(129)}
    with pytest.raises(ValueError, match="Too many joints"):
        service.validate_pose(joints=huge_joints)


def test_fastmcp_server_registers_and_executes_tools() -> None:
    server = create_mcp_server()

    async def _exercise() -> tuple[list[str], dict]:
        tools = await server.list_tools()
        tool_names = sorted(t.name for t in tools)
        call_result = await server.call_tool(
            "validate_pose",
            {
                "joints": {"right_elbow": {"flexion": -35.0}},
                "ruleset": "human_standard",
            },
        )
        # FastMCP returns (content_list, structured_dict) or content_list by version
        if isinstance(call_result, tuple):
            content_blocks, structured = call_result
            if isinstance(structured, dict):
                return tool_names, structured
            payload = json.loads(content_blocks[0].text)
            return tool_names, payload
        payload = json.loads(call_result[0].text)
        return tool_names, payload

    tool_names, report = asyncio.run(_exercise())
    assert tool_names == ["describe_ruleset", "list_rulesets", "validate_pose"]
    assert report["status"] == "fail"
    assert report["passed"] is False
    assert report["violations"][0]["rule_id"] == "hard_limit:right_elbow.flexion"
