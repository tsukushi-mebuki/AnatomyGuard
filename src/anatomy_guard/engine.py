"""Pure-function core validation engine."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from anatomy_guard.evaluators import EvaluatorRegistry, default_registry, evaluate_hard_limits
from anatomy_guard.models import Pose, RuleSet, Status, ValidationReport, Violation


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

    suggested_pose: dict[str, dict[str, float]] = deepcopy(pose_obj.joints)
    for v in violations:
        if v.severity == "error" or strict:
            suggested_pose.setdefault(v.joint, {})[v.axis] = v.suggested_value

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
