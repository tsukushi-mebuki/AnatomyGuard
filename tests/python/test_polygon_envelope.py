"""Unit tests for PolygonEnvelopeEvaluator and academic reference traceability."""

from __future__ import annotations

from anatomy_guard import ConstraintSpec, RuleSet, load_ruleset, validate


def _diamond_ruleset(clamp_strategy: str) -> RuleSet:
    return RuleSet(
        id="diamond_test",
        constraints=(
            ConstraintSpec(
                id="diamond_envelope",
                type="polygon_envelope",
                bilateral=False,
                severity="error",
                x_axis={"joint": "wrist", "axis": "flexion"},
                y_axis={"joint": "wrist", "axis": "radial_deviation"},
                clamp_strategy=clamp_strategy,
                vertices=[[-10.0, 0.0], [0.0, 10.0], [10.0, 0.0], [0.0, -10.0]],
            ),
        ),
    )


def test_polygon_envelope_inside_and_on_boundary_pass() -> None:
    rs = _diamond_ruleset("nearest_point")
    for x, y in [(0.0, 0.0), (5.0, 5.0), (-10.0, 0.0), (0.0, -10.0)]:
        report = validate(
            {"schema_version": "0.1.0", "joints": {"wrist": {"flexion": x, "radial_deviation": y}}},
            rs,
        )
        assert report.passed is True


def test_polygon_envelope_nearest_point_projects_both_axes_and_self_corrects() -> None:
    rs = _diamond_ruleset("nearest_point")
    report = validate(
        {
            "schema_version": "0.1.0",
            "joints": {"wrist": {"flexion": 10.0, "radial_deviation": 10.0}},
        },
        rs,
    )
    assert report.passed is False
    assert len(report.violations) == 2
    assert report.suggested_pose["wrist"]["flexion"] == 5.0
    assert report.suggested_pose["wrist"]["radial_deviation"] == 5.0

    recheck = validate({"schema_version": "0.1.0", "joints": report.suggested_pose}, rs)
    assert recheck.passed is True


def test_polygon_envelope_y_only_preserves_x_axis() -> None:
    rs = _diamond_ruleset("y_only")
    report = validate(
        {"schema_version": "0.1.0", "joints": {"wrist": {"flexion": 6.0, "radial_deviation": 8.0}}},
        rs,
    )
    assert report.passed is False
    assert len(report.violations) == 1
    assert report.violations[0].axis == "radial_deviation"
    assert report.suggested_pose["wrist"]["flexion"] == 6.0
    assert report.suggested_pose["wrist"]["radial_deviation"] == 4.0

    recheck = validate({"schema_version": "0.1.0", "joints": report.suggested_pose}, rs)
    assert recheck.passed is True


def test_polygon_envelope_x_only_preserves_y_axis() -> None:
    rs = _diamond_ruleset("x_only")
    report = validate(
        {"schema_version": "0.1.0", "joints": {"wrist": {"flexion": 8.0, "radial_deviation": 6.0}}},
        rs,
    )
    assert report.passed is False
    assert len(report.violations) == 1
    assert report.violations[0].axis == "flexion"
    assert report.suggested_pose["wrist"]["flexion"] == 4.0
    assert report.suggested_pose["wrist"]["radial_deviation"] == 6.0

    recheck = validate({"schema_version": "0.1.0", "joints": report.suggested_pose}, rs)
    assert recheck.passed is True


def test_human_standard_ruleset_has_traceable_clinical_references() -> None:
    rs = load_ruleset("human_standard")
    assert "JOA-2022" in rs.references
    assert "ISB-2005" in rs.references
    assert "DTM" in rs.references

    for joint_name, jdef in rs.joints.items():
        assert jdef.references, f"Joint '{joint_name}' is missing references"
        for ref_code in jdef.references:
            assert ref_code in rs.references, (
                f"Unknown reference '{ref_code}' on joint '{joint_name}'"
            )

    for constraint in rs.constraints:
        assert constraint.references, f"Constraint '{constraint.id}' is missing references"
        for ref_code in constraint.references:
            assert ref_code in rs.references, (
                f"Unknown reference '{ref_code}' on constraint '{constraint.id}'"
            )
