"""Kinematic coupling evaluator: ratio rhythms and weighted-sum multi-joint constraints."""

from __future__ import annotations

import math
from typing import Any

from anatomy_guard.evaluators.base import (
    BOUNDARY_EPS,
    clamp,
    get_joint_axis_value,
    round_inward,
)
from anatomy_guard.models import ConstraintSpec, Pose, RuleSet, Violation


class KinematicCouplingEvaluator:
    """Evaluates multi-joint kinematic chains (`ratio` and `weighted_sum` modes)."""

    constraint_type = "kinematic_coupling"

    def evaluate(
        self,
        pose: Pose,
        constraint: ConstraintSpec,
        side_prefix: str,
        ruleset: RuleSet,
    ) -> list[Violation]:
        params = constraint.extra_params()
        mode = params["mode"]
        if mode == "ratio":
            return self._evaluate_ratio(pose, constraint, side_prefix, params, ruleset)
        if mode == "weighted_sum":
            return self._evaluate_weighted_sum(pose, constraint, side_prefix, params)
        raise ValueError(f"Unsupported kinematic_coupling mode: '{mode}'")

    def _evaluate_ratio(
        self,
        pose: Pose,
        constraint: ConstraintSpec,
        side_prefix: str,
        params: dict[str, Any],
        ruleset: RuleSet,
    ) -> list[Violation]:
        driver_ref: dict[str, str] = params["driver"]
        follower_ref: dict[str, str] = params["follower"]

        driver_val = get_joint_axis_value(
            pose, side_prefix, driver_ref["joint"], driver_ref["axis"]
        )
        follower_val = get_joint_axis_value(
            pose, side_prefix, follower_ref["joint"], follower_ref["axis"]
        )
        if driver_val is None or follower_val is None:
            return []

        active_above = params.get("active_above")
        if active_above is not None and driver_val <= float(active_above):
            return []

        offset = float(params.get("offset", 0.0))
        ratio = float(params["ratio"])
        tolerance = float(params["tolerance"])

        expected = (driver_val - offset) * ratio
        enforce: str = str(params.get("enforce", "both"))
        low = -math.inf if enforce == "max_only" else expected - tolerance
        high = math.inf if enforce == "min_only" else expected + tolerance
        if low - BOUNDARY_EPS <= follower_val <= high + BOUNDARY_EPS:
            return []

        follower_joint = (
            f"{side_prefix}{follower_ref['joint']}" if side_prefix else follower_ref["joint"]
        )
        driver_joint = f"{side_prefix}{driver_ref['joint']}" if side_prefix else driver_ref["joint"]
        # Express finite allowed_range clamped to follower hard limits when available
        base_name = follower_ref["joint"]
        f_lim = ruleset.joints.get(base_name, None)
        ax_lim = f_lim.axes.get(follower_ref["axis"]) if f_lim is not None else None
        disp_low = (
            ax_lim.hard_min if (math.isinf(low) and ax_lim is not None) else low
        )
        disp_high = (
            ax_lim.hard_max if (math.isinf(high) and ax_lim is not None) else high
        )
        if math.isinf(disp_low):
            disp_low = expected - tolerance
        if math.isinf(disp_high):
            disp_high = expected + tolerance
        suggested = clamp(follower_val, disp_low, disp_high)

        return [
            Violation(
                rule_id=constraint.id,
                rule_type=f"{self.constraint_type}:ratio",
                severity=constraint.severity,
                joint=follower_joint,
                axis=follower_ref["axis"],
                actual=follower_val,
                allowed_range=(round(disp_low, 4), round(disp_high, 4)),
                suggested_value=round_inward(suggested, disp_low, disp_high),
                message=(
                    f"{follower_joint}.{follower_ref['axis']} = {follower_val:.2f} deg breaks "
                    f"kinematic ratio with {driver_joint}.{driver_ref['axis']} = "
                    f"{driver_val:.2f} deg (expected {expected:.2f} +/- {tolerance:.2f} deg)."
                ),
                rationale=constraint.rationale or constraint.description,
            )
        ]

    def _evaluate_weighted_sum(
        self,
        pose: Pose,
        constraint: ConstraintSpec,
        side_prefix: str,
        params: dict[str, Any],
    ) -> list[Violation]:
        for cond in params.get("conditions", []) or []:
            cond_val = get_joint_axis_value(pose, side_prefix, cond["joint"], cond["axis"])
            if cond_val is None:
                return []
            if "min" in cond and cond_val < float(cond["min"]):
                return []
            if "max" in cond and cond_val > float(cond["max"]):
                return []

        terms: list[dict[str, Any]] = params["terms"]
        resolved_terms: list[tuple[dict[str, Any], float]] = []
        total = 0.0
        for term in terms:
            val = get_joint_axis_value(pose, side_prefix, term["joint"], term["axis"])
            if val is None:
                return []
            weight = float(term["weight"])
            total += val * weight
            resolved_terms.append((term, val))

        low = float(params["min"])
        high = float(params["max"])
        if low - BOUNDARY_EPS <= total <= high + BOUNDARY_EPS:
            return []

        clamped_total = clamp(total, low, high)
        target_ref: dict[str, str] = params.get("clamp_target") or {
            "joint": terms[-1]["joint"],
            "axis": terms[-1]["axis"],
        }
        target_joint = f"{side_prefix}{target_ref['joint']}" if side_prefix else target_ref["joint"]
        target_axis = target_ref["axis"]

        target_actual = 0.0
        target_weight = 1.0
        for term, val in resolved_terms:
            if term["joint"] == target_ref["joint"] and term["axis"] == target_axis:
                target_actual = val
                target_weight = float(term["weight"])
                break

        suggested = (
            target_actual + (clamped_total - total) / target_weight
            if target_weight != 0.0
            else target_actual
        )

        # Express allowed range in terms of the target axis holding other terms fixed
        if target_weight > 0:
            axis_low = target_actual + (low - total) / target_weight
            axis_high = target_actual + (high - total) / target_weight
        elif target_weight < 0:
            axis_low = target_actual + (high - total) / target_weight
            axis_high = target_actual + (low - total) / target_weight
        else:
            axis_low, axis_high = low, high

        suggested_value = (
            round_inward(suggested, axis_low, axis_high)
            if target_weight != 0.0
            else round(target_actual, 4)
        )

        return [
            Violation(
                rule_id=constraint.id,
                rule_type=f"{self.constraint_type}:weighted_sum",
                severity=constraint.severity,
                joint=target_joint,
                axis=target_axis,
                actual=target_actual,
                allowed_range=(round(axis_low, 4), round(axis_high, 4)),
                suggested_value=suggested_value,
                message=(
                    f"Combined kinematic sum = {total:.2f} deg exceeds allowed range "
                    f"[{low:.2f}, {high:.2f}]. Adjust {target_joint}.{target_axis} "
                    f"from {target_actual:.2f} deg toward {suggested:.2f} deg."
                ),
                rationale=constraint.rationale or constraint.description,
            )
        ]
