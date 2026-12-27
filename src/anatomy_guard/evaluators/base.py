"""Base protocol and immutable registry for pluggable constraint evaluators."""

from __future__ import annotations

import math
from collections.abc import Iterable
from typing import Protocol, runtime_checkable

from anatomy_guard.models import ConstraintSpec, Pose, RuleSet, Violation

BOUNDARY_EPS = 1e-4


def round_inward(value: float, low: float, high: float, ndigits: int = 4) -> float:
    """Round `value` to `ndigits` without stepping outside [low, high]."""
    scale = 10**ndigits
    rounded = round(value, ndigits)
    if low - 1e-12 <= rounded <= high + 1e-12:
        return rounded
    lo_ceil = math.ceil((low - 1e-12) * scale) / scale
    hi_floor = math.floor((high + 1e-12) * scale) / scale
    if lo_ceil <= hi_floor:
        return max(lo_ceil, min(hi_floor, rounded))
    return (low + high) * 0.5


@runtime_checkable
class ConstraintEvaluator(Protocol):
    """Extension interface for implementing new constraint types.

    To add a custom constraint type (e.g., self-collision, center-of-mass balance):
    1. Implement a stateless class matching this protocol.
    2. Register it via `default_registry().with_evaluator(MyEvaluator())`.
    3. Pass the registry to `validate(pose, ruleset, registry=custom_registry)`.
    """

    constraint_type: str

    def evaluate(
        self,
        pose: Pose,
        constraint: ConstraintSpec,
        side_prefix: str,
        ruleset: RuleSet,
    ) -> list[Violation]:
        """Evaluate a single constraint for the given side prefix ('left_', 'right_', or '')."""
        ...


class EvaluatorRegistry:
    """Immutable mapping from constraint `type` string to evaluator implementation."""

    def __init__(self, evaluators: Iterable[ConstraintEvaluator] = ()) -> None:
        self._evaluators: dict[str, ConstraintEvaluator] = {
            ev.constraint_type: ev for ev in evaluators
        }

    def get(self, constraint_type: str) -> ConstraintEvaluator | None:
        return self._evaluators.get(constraint_type)

    def types(self) -> tuple[str, ...]:
        return tuple(sorted(self._evaluators))

    def with_evaluator(self, evaluator: ConstraintEvaluator) -> EvaluatorRegistry:
        """Return a new registry with `evaluator` added or replaced (pure/non-mutating)."""
        updated = list(self._evaluators.values())
        updated = [ev for ev in updated if ev.constraint_type != evaluator.constraint_type]
        updated.append(evaluator)
        return EvaluatorRegistry(updated)


def get_joint_axis_value(pose: Pose, side_prefix: str, joint: str, axis: str) -> float | None:
    """Lookup a joint axis value in a Pose, resolving side prefixes cleanly."""
    full_joint = f"{side_prefix}{joint}" if side_prefix else joint
    axes = pose.joints.get(full_joint)
    if axes is None:
        return None
    return axes.get(axis)


def clamp(value: float, low: float, high: float) -> float:
    """Clamp numeric value into [low, high]."""
    if value < low:
        return low
    if value > high:
        return high
    return value
