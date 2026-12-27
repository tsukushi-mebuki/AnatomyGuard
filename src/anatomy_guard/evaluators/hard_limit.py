"""Single-axis hard-limit and comfort-limit evaluator (DOF & structural bounds)."""

from __future__ import annotations

from anatomy_guard.evaluators.base import BOUNDARY_EPS, clamp, round_inward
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


def evaluate_hard_limits(
    pose: Pose,
    ruleset: RuleSet,
    *,
    warn_unknown: bool = True,
) -> list[Violation]:
    """Check every provided joint axis against hard and comfort bounds."""
    violations: list[Violation] = []
    expanded_joints = _resolve_joint_axes(ruleset)
    check_unknown = warn_unknown and bool(expanded_joints)

    for joint_name, pose_axes in pose.joints.items():
        axis_defs = expanded_joints.get(joint_name)
        if axis_defs is None:
            if check_unknown:
                for axis_name, actual in pose_axes.items():
                    violations.append(
                        Violation(
                            rule_id=f"unknown_joint:{joint_name}",
                            rule_type="unknown_joint",
                            severity="warning",
                            joint=joint_name,
                            axis=axis_name,
                            actual=actual,
                            allowed_range=(actual, actual),
                            suggested_value=actual,
                            message=(
                                f"Joint '{joint_name}' is not defined in ruleset '{ruleset.id}' "
                                f"and was skipped (possible typo)."
                            ),
                            rationale=None,
                        )
                    )
            continue

        for axis_name, actual in pose_axes.items():
            limit = axis_defs.get(axis_name)
            if limit is None:
                if check_unknown:
                    violations.append(
                        Violation(
                            rule_id=f"unknown_axis:{joint_name}.{axis_name}",
                            rule_type="unknown_axis",
                            severity="warning",
                            joint=joint_name,
                            axis=axis_name,
                            actual=actual,
                            allowed_range=(actual, actual),
                            suggested_value=actual,
                            message=(
                                f"Axis '{axis_name}' on joint '{joint_name}' is not defined in "
                                f"ruleset '{ruleset.id}' and was skipped (possible typo)."
                            ),
                            rationale=None,
                        )
                    )
                continue

            if actual < limit.hard_min - BOUNDARY_EPS or actual > limit.hard_max + BOUNDARY_EPS:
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
                        suggested_value=round_inward(suggested, limit.hard_min, limit.hard_max),
                        message=(
                            f"{joint_name}.{axis_name} = {actual:.2f} deg is outside "
                            f"hard limit [{limit.hard_min:.2f}, {limit.hard_max:.2f}]. {reason}"
                        ),
                        rationale=limit.description,
                    )
                )
                continue

            if limit.comfort_min is not None and limit.comfort_max is not None and (
                actual < limit.comfort_min - BOUNDARY_EPS
                or actual > limit.comfort_max + BOUNDARY_EPS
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
                        suggested_value=round_inward(
                            suggested, limit.comfort_min, limit.comfort_max
                        ),
                        message=(
                            f"{joint_name}.{axis_name} = {actual:.2f} deg exceeds "
                            f"comfort range [{limit.comfort_min:.2f}, {limit.comfort_max:.2f}] "
                            f"(within hard limit)."
                        ),
                        rationale=limit.description,
                    )
                )

    return violations
