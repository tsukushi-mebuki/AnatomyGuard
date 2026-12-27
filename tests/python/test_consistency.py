"""Regression tests locking in cross-layer consistency and self-correction invariants."""

from __future__ import annotations

import random

import pytest
from pydantic import ValidationError

from anatomy_guard import load_ruleset, validate
from anatomy_guard.adapters.lut_exporter import (
    _aligned_grid,
    _axis_bounds,
    _resolve_optimal_scapula,
)
from anatomy_guard.adapters.mcp_server import MCPAnatomyService
from anatomy_guard.loader import validate_ruleset_semantics


def test_builtin_rulesets_and_presets_pass_semantic_validation() -> None:
    for name in ("human_standard", "anime_stylized", "upper_limb", "spine_neck"):
        rs = load_ruleset(name)
        assert validate_ruleset_semantics(rs) == [], f"Semantic errors in {name}"

    # Fragment modules explicitly reference joints defined in sibling modules
    hand_errors = validate_ruleset_semantics(load_ruleset("hand"))
    assert len(hand_errors) == 9
    assert all("wrist" in err for err in hand_errors)

    lower_errors = validate_ruleset_semantics(load_ruleset("lower_limb"))
    assert lower_errors == ["joint 'hip': unknown parent 'pelvis'"]


def test_mcp_list_rulesets_reports_self_contained_flag() -> None:
    svc = MCPAnatomyService()
    entries = {r["id"]: r for r in svc.list_rulesets()["rulesets"]}
    assert entries["human_standard"]["self_contained"] is True
    assert entries["anime_stylized"]["self_contained"] is True
    assert entries["hand"]["self_contained"] is False


def test_pose_rejects_nan_and_infinity() -> None:
    rs = load_ruleset("human_standard")
    svc = MCPAnatomyService()

    for bad in (float("nan"), float("inf"), float("-inf")):
        with pytest.raises(ValidationError):
            validate({"schema_version": "0.1.0", "joints": {"right_elbow": {"flexion": bad}}}, rs)
        with pytest.raises(ValidationError):
            svc.validate_pose(joints={"right_elbow": {"flexion": bad}})


def test_unknown_joint_and_axis_emit_warnings() -> None:
    rs = load_ruleset("human_standard")
    rep_joint = validate(
        {"schema_version": "0.1.0", "joints": {"right_elbw": {"flexion": 999.0}}}, rs
    )
    assert rep_joint.status == "warn"
    assert rep_joint.passed is True
    assert [v.rule_id for v in rep_joint.violations] == ["unknown_joint:right_elbw"]

    rep_axis = validate(
        {"schema_version": "0.1.0", "joints": {"right_elbow": {"bend": 999.0}}}, rs
    )
    assert rep_axis.status == "warn"
    assert rep_axis.passed is True
    assert [v.rule_id for v in rep_axis.violations] == ["unknown_axis:right_elbow.bend"]

    # Strict mode promotes unknown typo warnings into failures
    rep_strict = validate(
        {"schema_version": "0.1.0", "joints": {"right_elbow": {"bend": 999.0}}},
        rs,
        strict=True,
    )
    assert rep_strict.status == "fail"
    assert rep_strict.passed is False


def test_scapulohumeral_rhythm_has_no_empty_slices() -> None:
    rs = load_ruleset("human_standard")
    r_rules = [
        c.extra_params()
        for c in rs.constraints
        if c.enabled
        and c.type == "kinematic_coupling"
        and c.extra_params().get("mode") == "ratio"
        and c.extra_params()["follower"]["joint"] == "scapula"
    ]
    t_rules = [
        c.extra_params()
        for c in rs.constraints
        if c.enabled
        and c.type == "conditional_limit"
        and c.extra_params()["target"]["joint"] == "scapula"
    ]
    up_b = _axis_bounds(rs, "scapula", "upward_rotation", False)
    ti_b = _axis_bounds(rs, "scapula", "posterior_tilt", False)

    for sf in _aligned_grid(-55.0, 180.0, 5.0):
        for sa in _aligned_grid(-45.0, 180.0, 5.0):
            assert _resolve_optimal_scapula(
                s_flex=sf,
                s_abd=sa,
                up_bounds=up_b,
                tilt_bounds=ti_b,
                ratio_rules=r_rules,
                tilt_cond_rules=t_rules,
            ) is not None, f"Empty scapula solution at flex={sf}, abd={sa}"

    # Verify the previously conflicting pose now converges in 1 step
    rep = validate(
        {
            "schema_version": "0.1.0",
            "joints": {
                "right_scapula": {"upward_rotation": 0.0},
                "right_shoulder": {"flexion": 65.0, "abduction": 170.0},
            },
        },
        rs,
    )
    assert rep.passed is False
    recheck = validate({"schema_version": "0.1.0", "joints": rep.suggested_pose}, rs)
    assert recheck.passed is True


def test_anime_stylized_wrist_flexion_consistent_with_dtm() -> None:
    rs_a = load_ruleset("anime_stylized")
    # Extended anime wrist flexion limits are reachable inside the DTM envelope
    for wf, dev in [(-82.0, 0.0), (93.0, -14.0)]:
        rep = validate(
            {
                "schema_version": "0.1.0",
                "joints": {"right_wrist": {"flexion": wf, "radial_deviation": dev}},
            },
            rs_a,
        )
        assert rep.passed is True, (
            f"anime_stylized failed at wrist ({wf}, {dev}): {rep.violations}"
        )

    # y_only strategy must preserve flexion=93.0 rather than falling back to nearest_point
    rep_oob = validate(
        {
            "schema_version": "0.1.0",
            "joints": {"right_wrist": {"flexion": 93.0, "radial_deviation": 0.0}},
        },
        rs_a,
    )
    assert rep_oob.passed is False
    assert rep_oob.suggested_pose["right_wrist"]["flexion"] == 93.0


def test_zero_rounding_non_convergence_across_random_full_body_poses() -> None:
    rs = load_ruleset("human_standard")
    rng = random.Random(42)
    rounding_failures = 0

    for _ in range(300):
        joints: dict[str, dict[str, float]] = {}
        for jn, jd in rs.joints.items():
            prefix = "right_" if jd.bilateral else ""
            axes: dict[str, float] = {}
            for an, ax in jd.axes.items():
                if ax.locked:
                    axes[an] = rng.choice([0.0, 0.0, ax.hard_max + 15.0])
                else:
                    span = ax.hard_max - ax.hard_min
                    axes[an] = round(
                        rng.uniform(ax.hard_min - 0.1 * span, ax.hard_max + 0.1 * span), 1
                    )
            joints[f"{prefix}{jn}"] = axes

        cur = joints
        for _step in range(5):
            rep = validate({"schema_version": "0.1.0", "joints": cur}, rs)
            if rep.passed:
                break
            cur = rep.suggested_pose
        else:
            errs = [
                v
                for v in rep.violations
                if v.severity == "error" and v.rule_type != "self_collision"
            ]
            if errs:
                max_gap = max(
                    max(v.allowed_range[0] - v.actual, v.actual - v.allowed_range[1])
                    for v in errs
                )
                if max_gap < 0.001:
                    rounding_failures += 1

    assert rounding_failures == 0
