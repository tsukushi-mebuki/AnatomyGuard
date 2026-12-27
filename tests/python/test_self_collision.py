"""Unit tests for pure-math FK and capsule self-collision evaluator."""

from __future__ import annotations

import math
from pathlib import Path

from anatomy_guard import load_ruleset, validate
from anatomy_guard.evaluators.self_collision import (
    compute_upper_limb_fk,
    segment_to_segment_distance,
)


def test_segment_distance_parallel_and_crossing() -> None:
    # Parallel horizontal segments 2m apart along Y
    d_parallel = segment_to_segment_distance(
        (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 2.0, 0.0), (1.0, 2.0, 0.0)
    )
    assert math.isclose(d_parallel, 2.0, abs_tol=1e-9)

    # Crossing segments in XY plane
    d_cross = segment_to_segment_distance(
        (-1.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, -1.0, 0.0), (0.0, 1.0, 0.0)
    )
    assert math.isclose(d_cross, 0.0, abs_tol=1e-9)


def test_left_and_right_fk_are_exact_z_mirrors() -> None:
    kwargs = dict(
        shoulder_origin=(0.0, 0.42, 0.19),
        upper_len=0.30,
        forearm_len=0.26,
        shoulder_flexion=30.0,
        shoulder_abduction=75.0,
        shoulder_horizontal_adduction=15.0,
        shoulder_axial_rotation=-25.0,
        elbow_flexion=80.0,
    )
    r_sh, r_el, r_wr = compute_upper_limb_fk(side_sign=1.0, **kwargs)
    l_sh, l_el, l_wr = compute_upper_limb_fk(side_sign=-1.0, **kwargs)

    for rp, lp in [(r_sh, l_sh), (r_el, l_el), (r_wr, l_wr)]:
        assert math.isclose(rp[0], lp[0], abs_tol=1e-9)
        assert math.isclose(rp[1], lp[1], abs_tol=1e-9)
        assert math.isclose(rp[2], -lp[2], abs_tol=1e-9)


def test_left_arm_self_collision_matches_right_arm() -> None:
    ruleset = load_ruleset("human_standard")
    right_report = validate(
        {
            "schema_version": "0.1.0",
            "joints": {
                "right_shoulder": {"flexion": 0.0, "abduction": -35.0},
                "right_elbow": {"flexion": 0.0},
            },
        },
        ruleset,
    )
    left_report = validate(
        {
            "schema_version": "0.1.0",
            "joints": {
                "left_shoulder": {"flexion": 0.0, "abduction": -35.0},
                "left_elbow": {"flexion": 0.0},
            },
        },
        ruleset,
    )

    assert right_report.passed is False
    assert left_report.passed is False
    assert right_report.violations[0].suggested_value == left_report.violations[0].suggested_value


def test_custom_chibi_head_override_changes_collision_boundary(tmp_path: Path) -> None:
    # A pose that clears a realistic adult head (radius=0.088m) collides with a giant chibi head
    pose = {
        "schema_version": "0.1.0",
        "joints": {
            "right_scapula": {"upward_rotation": 50.0, "posterior_tilt": 15.0},
            "right_shoulder": {"flexion": 0.0, "abduction": 150.0, "axial_rotation": 70.0},
            "right_elbow": {"flexion": 65.0},
        },
    }

    standard = load_ruleset("human_standard")
    assert validate(pose, standard).passed is True

    chibi_yaml = tmp_path / "chibi_proportions.yaml"
    chibi_yaml.write_text(
        'schema_version: "0.1.0"\n'
        'id: "chibi_proportions"\n'
        'extends: "human_standard"\n'
        "overrides:\n"
        "  constraints:\n"
        "    upper_limb_self_collision:\n"
        "      obstacles:\n"
        '        - { name: "torso", p0: [0.0, 0.0, 0.0],  p1: [0.0, 0.40, 0.0], radius: 0.115 }\n'
        '        - { name: "head",  p0: [0.0, 0.56, 0.0], p1: [0.0, 0.72, 0.0], radius: 0.24 }\n',
        encoding="utf-8",
    )

    chibi = load_ruleset(chibi_yaml)
    chibi_report = validate(pose, chibi)
    assert chibi_report.passed is False
    assert chibi_report.violations[0].rule_id == "upper_limb_self_collision"
    assert "head" in chibi_report.violations[0].message
