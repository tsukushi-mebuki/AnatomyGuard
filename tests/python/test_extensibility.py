"""Tests verifying OSS extensibility points: overrides, custom evaluators, and purity."""

from __future__ import annotations

import pytest

from anatomy_guard import (
    ConstraintSpec,
    Pose,
    RuleSet,
    Violation,
    default_registry,
    load_ruleset,
    validate,
)
from anatomy_guard.loader import find_spec_dir

REPO_ROOT = find_spec_dir().parent


class MaxAsymmetryEvaluator:
    """Example third-party evaluator enforcing left/right shoulder abduction symmetry."""

    constraint_type = "bilateral_symmetry"

    def evaluate(
        self,
        pose: Pose,
        constraint: ConstraintSpec,
        side_prefix: str,
        ruleset: RuleSet,
    ) -> list[Violation]:
        params = constraint.extra_params()
        joint = params["joint"]
        axis = params["axis"]
        max_diff = float(params["max_diff"])

        left = pose.joints.get(f"left_{joint}", {}).get(axis)
        right = pose.joints.get(f"right_{joint}", {}).get(axis)
        if left is None or right is None:
            return []

        diff = abs(left - right)
        if diff <= max_diff:
            return []

        return [
            Violation(
                rule_id=constraint.id,
                rule_type=self.constraint_type,
                severity=constraint.severity,
                joint=f"right_{joint}",
                axis=axis,
                actual=right,
                allowed_range=(left - max_diff, left + max_diff),
                suggested_value=left,
                message=(
                    f"Left/right {joint}.{axis} asymmetry ({diff:.1f} deg) "
                    f"exceeds {max_diff:.1f} deg."
                ),
                rationale=constraint.rationale,
            )
        ]


def test_custom_ruleset_extends_and_overrides() -> None:
    custom_path = REPO_ROOT / "examples" / "custom_ruleset_override.yaml"
    standard = load_ruleset("human_standard")
    stylized = load_ruleset(custom_path)

    pose = {
        "schema_version": "0.1.0",
        "joints": {
            "right_elbow": {"flexion": -18.0},
            "right_scapula": {"upward_rotation": 0.0},
            "right_shoulder": {"abduction": 140.0, "axial_rotation": 20.0},
        },
    }

    std_report = validate(pose, standard)
    sty_report = validate(pose, stylized)

    assert std_report.passed is False
    assert sty_report.passed is True


def test_custom_evaluator_plugin_does_not_mutate_default_registry() -> None:
    base_reg = default_registry()
    custom_reg = base_reg.with_evaluator(MaxAsymmetryEvaluator())

    assert "bilateral_symmetry" not in base_reg.types()
    assert "bilateral_symmetry" in custom_reg.types()

    ruleset = RuleSet(
        id="symmetry_demo",
        joints={},
        constraints=(
            ConstraintSpec(
                id="shoulder_abduction_symmetry",
                type="bilateral_symmetry",
                bilateral=False,
                severity="error",
                joint="shoulder",
                axis="abduction",
                max_diff=20.0,
            ),
        ),
    )
    pose = {
        "schema_version": "0.1.0",
        "joints": {
            "left_shoulder": {"abduction": 20.0},
            "right_shoulder": {"abduction": 80.0},
        },
    }

    report = validate(pose, ruleset, registry=custom_reg)
    assert report.passed is False
    assert [v.rule_id for v in report.violations] == ["shoulder_abduction_symmetry"]


def test_strict_mode_fails_on_comfort_warnings() -> None:
    ruleset = load_ruleset("human_standard")
    pose = {
        "schema_version": "0.1.0",
        "joints": {"right_elbow": {"flexion": 140.0}},
    }

    normal = validate(pose, ruleset, strict=False)
    strict = validate(pose, ruleset, strict=True)

    assert normal.status == "warn"
    assert normal.passed is True
    assert strict.status == "fail"
    assert strict.passed is False


def test_validate_is_pure_and_deterministic() -> None:
    ruleset = load_ruleset("human_standard")
    raw_pose = {
        "schema_version": "0.1.0",
        "joints": {
            "right_elbow": {"flexion": -35.0},
        },
    }
    first = validate(raw_pose, ruleset)
    second = validate(raw_pose, ruleset)

    assert first == second
    assert raw_pose["joints"]["right_elbow"]["flexion"] == -35.0


def test_unknown_constraint_type_raises_clear_error() -> None:
    ruleset = RuleSet(
        id="broken",
        constraints=(ConstraintSpec(id="bad_rule", type="nonexistent_type"),),
    )
    with pytest.raises(ValueError, match="No evaluator registered"):
        validate({"schema_version": "0.1.0", "joints": {"right_elbow": {"flexion": 10.0}}}, ruleset)
