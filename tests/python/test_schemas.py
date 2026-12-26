"""Schema conformance tests for Layer 1 rulesets, golden pose inputs, and engine reports."""

from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import pytest
import yaml

from anatomy_guard import load_ruleset, validate
from anatomy_guard.loader import find_spec_dir

SPEC_DIR = find_spec_dir()
REPO_ROOT = SPEC_DIR.parent
GOLDEN_DIR = REPO_ROOT / "tests" / "golden"


def _load_schema(name: str) -> dict:
    with (SPEC_DIR / "schemas" / name).open("r", encoding="utf-8") as fh:
        return json.load(fh)


RULESET_VALIDATOR = jsonschema.Draft202012Validator(_load_schema("ruleset.schema.json"))
POSE_VALIDATOR = jsonschema.Draft202012Validator(_load_schema("pose.schema.json"))
REPORT_VALIDATOR = jsonschema.Draft202012Validator(_load_schema("report.schema.json"))


def _all_rule_yaml_files() -> list[Path]:
    files = sorted((SPEC_DIR / "rules").rglob("*.yaml"))
    example_yaml = REPO_ROOT / "examples" / "custom_ruleset_override.yaml"
    if example_yaml.is_file():
        files.append(example_yaml)
    return files


def _all_golden_files() -> list[Path]:
    return sorted(GOLDEN_DIR.rglob("*.json"))


@pytest.mark.parametrize("rule_file", _all_rule_yaml_files(), ids=lambda p: p.name)
def test_ruleset_yaml_matches_json_schema(rule_file: Path) -> None:
    with rule_file.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    errors = list(RULESET_VALIDATOR.iter_errors(data))
    assert not errors, f"Schema errors in {rule_file}: {[e.message for e in errors]}"


@pytest.mark.parametrize("golden_file", _all_golden_files(), ids=lambda p: p.stem)
def test_golden_pose_and_report_match_json_schema(golden_file: Path) -> None:
    with golden_file.open("r", encoding="utf-8") as fh:
        case = json.load(fh)

    pose_errors = list(POSE_VALIDATOR.iter_errors(case["pose"]))
    assert not pose_errors, (
        f"Pose schema errors in {golden_file}: {[e.message for e in pose_errors]}"
    )

    ruleset = load_ruleset(case["ruleset"])
    report = validate(case["pose"], ruleset)
    report_errors = list(REPORT_VALIDATOR.iter_errors(report.to_schema_dict()))
    assert not report_errors, (
        f"Report schema errors for {golden_file}: {[e.message for e in report_errors]}"
    )
