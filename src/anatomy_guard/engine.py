"""Pure-function core validation engine."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from anatomy_guard.evaluators import EvaluatorRegistry, default_registry, evaluate_hard_limits
from anatomy_guard.evaluators.base import clamp, round_inward
from anatomy_guard.models import Pose, RuleSet, Status, ValidationReport, Violation

_NON_CLAMP_TYPES = frozenset({"unknown_joint", "unknown_axis"})
_ESCAPE_TYPES = frozenset({"self_collision", "polygon_envelope"})


def _lookup_axis_hard_bounds(
    ruleset: RuleSet, joint_name: str, axis_name: str, strict: bool
) -> tuple[float, float] | None:
    candidates = [joint_name]
    if joint_name.startswith("left_"):
        candidates.append(joint_name[5:])
    elif joint_name.startswith("right_"):
        candidates.append(joint_name[6:])
    for cand in candidates:
        jdef = ruleset.joints.get(cand)
        if jdef is not None and axis_name in jdef.axes:
            lim = jdef.axes[axis_name]
            if strict and lim.comfort_min is not None and lim.comfort_max is not None:
                return (lim.comfort_min, lim.comfort_max)
            return (lim.hard_min, lim.hard_max)
    return None


def validate(
    pose: Pose | dict[str, Any],
    ruleset: RuleSet,
    *,
    registry: EvaluatorRegistry | None = None,
    strict: bool = False,
) -> ValidationReport:
    """Validate a Pose against a RuleSet deterministically with zero side effects.

    Args:
        pose: Pose instance or raw dict conforming to `pose.schema.json`.
        ruleset: Resolved RuleSet instance.
        registry: Optional custom EvaluatorRegistry (defaults to built-in evaluators).
        strict: If True, warnings also cause `passed=False` and `status='fail'`.

    Returns:
        ValidationReport containing status, violations, and a clamped `suggested_pose`.
    """
    pose_obj = pose if isinstance(pose, Pose) else Pose.model_validate(pose)
    active_registry = registry if registry is not None else default_registry()

    violations: list[Violation] = []
    violations.extend(evaluate_hard_limits(pose_obj, ruleset))

    for constraint in ruleset.constraints:
        if not constraint.enabled:
            continue
        evaluator = active_registry.get(constraint.type)
        if evaluator is None:
            raise ValueError(
                f"No evaluator registered for constraint type '{constraint.type}' "
                f"(rule '{constraint.id}'). Available: {active_registry.types()}"
            )
        side_prefixes = ("left_", "right_") if constraint.bilateral else ("",)
        for prefix in side_prefixes:
            violations.extend(evaluator.evaluate(pose_obj, constraint, prefix, ruleset))

    # Build suggested_pose by intersecting intervals for the same (joint, axis) instead of
    # blindly overwriting with last-write-wins, keeping values within hard/comfort bounds.
    suggested_pose: dict[str, dict[str, float]] = deepcopy(pose_obj.joints)
    active_by_target: dict[tuple[str, str], list[Violation]] = {}
    for v in violations:
        if v.rule_type in _NON_CLAMP_TYPES:
            continue
        if v.severity == "error" or strict:
            active_by_target.setdefault((v.joint, v.axis), []).append(v)

    for (joint_name, axis_name), target_violations in active_by_target.items():
        # Apply geometric escape / polygon suggestions directly when present
        escape_vs = [v for v in target_violations if v.rule_type in _ESCAPE_TYPES]
        interval_vs = [v for v in target_violations if v.rule_type not in _ESCAPE_TYPES]

        axis_bounds = _lookup_axis_hard_bounds(ruleset, joint_name, axis_name, strict)
        actual = pose_obj.joints.get(joint_name, {}).get(axis_name, target_violations[0].actual)

        if interval_vs:
            lo = max(v.allowed_range[0] for v in interval_vs)
            hi = min(v.allowed_range[1] for v in interval_vs)
            if axis_bounds is not None:
                lo = max(lo, axis_bounds[0])
                hi = min(hi, axis_bounds[1])
            if lo <= hi:
                chosen = round_inward(clamp(actual, lo, hi), lo, hi)
            else:
                # Irreconcilable constraints: keep last suggestion clamped to axis bounds
                fallback = interval_vs[-1].suggested_value
                if axis_bounds is not None:
                    chosen = round_inward(
                        clamp(fallback, axis_bounds[0], axis_bounds[1]),
                        axis_bounds[0],
                        axis_bounds[1],
                    )
                else:
                    chosen = fallback
            if escape_vs:
                esc_val = escape_vs[-1].suggested_value
                if lo <= hi:
                    chosen = round_inward(clamp(esc_val, lo, hi), lo, hi)
            suggested_pose.setdefault(joint_name, {})[axis_name] = chosen
        elif escape_vs:
            esc_val = escape_vs[-1].suggested_value
            if axis_bounds is not None:
                esc_val = round_inward(
                    clamp(esc_val, axis_bounds[0], axis_bounds[1]),
                    axis_bounds[0],
                    axis_bounds[1],
                )
            suggested_pose.setdefault(joint_name, {})[axis_name] = esc_val

    has_error = any(v.severity == "error" for v in violations)
    has_warning = any(v.severity == "warning" for v in violations)

    status: Status
    if has_error or (strict and has_warning):
        status = "fail"
        passed = False
    elif has_warning:
        status = "warn"
        passed = True
    else:
        status = "pass"
        passed = True

    return ValidationReport(
        schema_version=ruleset.schema_version,
        ruleset_id=ruleset.id,
        pose_id=pose_obj.pose_id,
        status=status,
        passed=passed,
        violations=tuple(violations),
        suggested_pose=suggested_pose,
    )
