"""Extensible evaluator plugin registry for AnatomyGuard constraints."""

from anatomy_guard.evaluators.base import ConstraintEvaluator, EvaluatorRegistry
from anatomy_guard.evaluators.conditional_limit import ConditionalLimitEvaluator
from anatomy_guard.evaluators.hard_limit import evaluate_hard_limits
from anatomy_guard.evaluators.kinematic_coupling import KinematicCouplingEvaluator
from anatomy_guard.evaluators.polygon_envelope import PolygonEnvelopeEvaluator
from anatomy_guard.evaluators.self_collision import SelfCollisionEvaluator


def default_registry() -> EvaluatorRegistry:
    """Return a fresh registry populated with all built-in constraint evaluators."""
    return EvaluatorRegistry(
        (
            ConditionalLimitEvaluator(),
            KinematicCouplingEvaluator(),
            PolygonEnvelopeEvaluator(),
            SelfCollisionEvaluator(),
        )
    )


__all__ = [
    "ConditionalLimitEvaluator",
    "ConstraintEvaluator",
    "EvaluatorRegistry",
    "KinematicCouplingEvaluator",
    "PolygonEnvelopeEvaluator",
    "SelfCollisionEvaluator",
    "default_registry",
    "evaluate_hard_limits",
]
