"""End-to-end CLI tests for `anatomy-guard`."""

from __future__ import annotations

import json

from anatomy_guard.cli import main
from anatomy_guard.loader import find_spec_dir

REPO_ROOT = find_spec_dir().parent
GOLDEN_PASS = REPO_ROOT / "tests" / "golden" / "upper_limb" / "pass" / "relaxed_wave.json"
GOLDEN_FAIL = (
    REPO_ROOT
    / "tests"
    / "golden"
    / "upper_limb"
    / "fail"
    / "raised_elbow_palm_forward_dislocation.json"
)


def test_cli_check_pass_returns_zero(capsys) -> None:
    code = main(["check", str(GOLDEN_PASS)])
    out = capsys.readouterr().out
    assert code == 0
    assert "[PASS]" in out


def test_cli_check_fail_json_output(capsys) -> None:
    code = main(["check", str(GOLDEN_FAIL), "--json"])
    out = capsys.readouterr().out
    assert code == 1
    payload = json.loads(out)
    assert len(payload) == 1
    assert payload[0]["status"] == "fail"
    assert payload[0]["violations"][0]["rule_id"] == "hard_limit:right_forearm.pronation"


def test_cli_rules_lists_joints_and_constraints(capsys) -> None:
    code = main(["rules", "--ruleset", "human_standard"])
    out = capsys.readouterr().out
    assert code == 0
    assert "shoulder" in out
    assert "scapulohumeral_rhythm_abduction" in out


def test_cli_validate_spec_passes(capsys) -> None:
    code = main(["validate-spec"])
    out = capsys.readouterr().out
    assert code == 0
    assert "[PASS]" in out
