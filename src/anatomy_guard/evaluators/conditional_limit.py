"""Conditional limit evaluator: IF driver angle THEN dynamic target [min, max]."""

from __future__ import annotations

from typing import Any

from anatomy_guard.evaluators.base import (
    BOUNDARY_EPS,
    clamp,
    get_joint_axis_value,
    round_inward,
)
from anatomy_guard.models import ConstraintSpec, Pose, RuleSet, Violation


def _interpolate_bounds(
    driver_value: float, breakpoints: list[dict[str, Any]]
) -> tuple[float, float]:
    ordered = sorted(breakpoints, key=lambda bp: float(bp["driver_value"]))
    if driver_value <= float(ordered[0]["driver_value"]):
        return float(ordered[0]["min"]), float(ordered[0]["max"])
    if driver_value >= float(ordered[-1]["driver_value"]):
        return float(ordered[-1]["min"]), float(ordered[-1]["max"])

    for left, right in zip(ordered, ordered[1:], strict=False):
        x0 = float(left["driver_value"])
        x1 = float(right["driver_value"])
        if x0 <= driver_value <= x1:
            if x1 == x0:
                return float(left["min"]), float(left["max"])
            t = (driver_value - x0) / (x1 - x0)
            dyn_min = float(left["min"]) + t * (float(right["min"]) - float(left["min"]))
            dyn_max = float(left["max"]) + t * (float(right["max"]) - float(left["max"]))
            return dyn_min, dyn_max

    return float(ordered[-1]["min"]), float(ordered[-1]["max"])


class ConditionalLimitEvaluator:
    """Evaluates piecewise-linear conditional ROM constraints."""

    constraint_type = "conditional_limit"

    def evaluate(
        self,
        pose: Pose,
        constraint: ConstraintSpec,
        side_prefix: str,
        ruleset: RuleSet,
    ) -> list[Violation]:
        params = constraint.extra_params()
        driver_ref: dict[str, str] = params["driver"]
        target_ref: dict[str, str] = params["target"]
        breakpoints: list[dict[str, Any]] = params["breakpoints"]

        driver_val = get_joint_axis_value(
            pose, side_prefix, driver_ref["joint"], driver_ref["axis"]
        )
        target_val = get_joint_axis_value(
            pose, side_prefix, target_ref["joint"], target_ref["axis"]
        )
        if driver_val is None or target_val is None:
            return []

        when_range = params.get("when_driver_range")
        if when_range is not None and not (
            float(when_range[0]) <= driver_val <= float(when_range[1])
        ):
            return []

        dyn_min, dyn_max = _interpolate_bounds(driver_val, breakpoints)
        if dyn_min - BOUNDARY_EPS <= target_val <= dyn_max + BOUNDARY_EPS:
            return []

        target_joint = f"{side_prefix}{target_ref['joint']}" if side_prefix else target_ref["joint"]
        driver_joint = f"{side_prefix}{driver_ref['joint']}" if side_prefix else driver_ref["joint"]
        suggested = clamp(target_val, dyn_min, dyn_max)

        return [
            Violation(
                rule_id=constraint.id,
                rule_type=self.constraint_type,
                severity=constraint.severity,
                joint=target_joint,
                axis=target_ref["axis"],
                actual=target_val,
                allowed_range=(round(dyn_min, 4), round(dyn_max, 4)),
                suggested_value=round_inward(suggested, dyn_min, dyn_max),
                message=(
                    f"{target_joint}.{target_ref['axis']} = {target_val:.2f} deg is outside "
                    f"conditional limit [{dyn_min:.2f}, {dyn_max:.2f}] when "
                    f"{driver_joint}.{driver_ref['axis']} = {driver_val:.2f} deg."
                ),
                rationale=constraint.rationale or constraint.description,
            )
        ]
