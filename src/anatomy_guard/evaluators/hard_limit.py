"""Single-axis hard-limit and comfort-limit evaluator (DOF & structural bounds)."""

from __future__ import annotations

from anatomy_guard.evaluators.base import clamp
from anatomy_guard.models import AxisLimit, Pose, RuleSet, Violation


def _resolve_joint_axes(ruleset: RuleSet) -> dict[str, dict[str, AxisLimit]]:
    expanded: dict[str, dict[str, AxisLimit]] = {}
    for joint_name, definition in ruleset.joints.items():
        if definition.bilateral:
            expanded[f"left_{joint_name}"] = definition.axes
            expanded[f"right_{joint_name}"] = definition.axes
        else:
            expanded[joint_name] = definition.axes
    return expanded


def evaluate_hard_limits(pose: Pose, ruleset: RuleSet) -> list[Violation]:
    """Check every provided joint axis against hard and comfort bounds."""
    violations: list[Violation] = []
    expanded_joints = _resolve_joint_axes(ruleset)

    for joint_name, pose_axes in pose.joints.items():
        axis_defs = expanded_joints.get(joint_name)
        if axis_defs is None:
            continue

        for axis_name, actual in pose_axes.items():
            limit = axis_defs.get(axis_name)
            if limit is None:
                continue

            if actual < limit.hard_min or actual > limit.hard_max:
                suggested = clamp(actual, limit.hard_min, limit.hard_max)
                reason = (
                    "Locked structural axis cannot deviate from allowed bounds."
                    if limit.locked
                    else "Exceeds anatomical hard range-of-motion limit."
                )
                violations.append(
                    Violation(
                        rule_id=f"hard_limit:{joint_name}.{axis_name}",
                        rule_type="hard_limit",
                        severity="error",
                        joint=joint_name,
                        axis=axis_name,
                        actual=actual,
                        allowed_range=(limit.hard_min, limit.hard_max),
                        suggested_value=round(suggested, 4),
                        message=(
                            f"{joint_name}.{axis_name} = {actual:.2f} deg is outside "
                            f"hard limit [{limit.hard_min:.2f}, {limit.hard_max:.2f}]. {reason}"
                        ),
                        rationale=limit.description,
                    )
                )
                continue

            if limit.comfort_min is not None and limit.comfort_max is not None and (
                actual < limit.comfort_min or actual > limit.comfort_max
            ):
                suggested = clamp(actual, limit.comfort_min, limit.comfort_max)
                violations.append(
                    Violation(
                        rule_id=f"comfort_limit:{joint_name}.{axis_name}",
                        rule_type="comfort_limit",
                        severity="warning",
                        joint=joint_name,
                        axis=axis_name,
                        actual=actual,
                        allowed_range=(limit.comfort_min, limit.comfort_max),
                        suggested_value=round(suggested, 4),
                        message=(
                            f"{joint_name}.{axis_name} = {actual:.2f} deg exceeds "
                            f"comfort range [{limit.comfort_min:.2f}, {limit.comfort_max:.2f}] "
                            f"(within hard limit)."
                        ),
                        rationale=limit.description,
                    )
                )

    return violations
