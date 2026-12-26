"""Data-driven Golden Tests automatically discovered from tests/golden/."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from anatomy_guard import load_ruleset, validate
from anatomy_guard.loader import find_spec_dir

GOLDEN_DIR = find_spec_dir().parent / "tests" / "golden"
GOLDEN_FILES = sorted(GOLDEN_DIR.rglob("*.json"))


@pytest.mark.parametrize("golden_file", GOLDEN_FILES, ids=lambda p: f"{p.parent.name}/{p.stem}")
def test_golden_case(golden_file: Path) -> None:
    with golden_file.open("r", encoding="utf-8") as fh:
        case = json.load(fh)

    ruleset = load_ruleset(case["ruleset"])
    report = validate(case["pose"], ruleset)
    expected = case["expected"]

    assert report.status == expected["status"]
    assert report.passed is expected["passed"]

    actual_rule_ids = [v.rule_id for v in report.violations]
    assert sorted(actual_rule_ids) == sorted(expected["expected_rule_ids"])

    # Verify self-correction loop: applying suggested_pose must pass validation
    if not report.passed:
        corrected_pose = dict(case["pose"])
        corrected_pose["joints"] = report.suggested_pose
        recheck = validate(corrected_pose, ruleset)
        assert recheck.passed is True, (
            f"Applying suggested_pose for {golden_file.name} still failed: {recheck.violations}"
        )
