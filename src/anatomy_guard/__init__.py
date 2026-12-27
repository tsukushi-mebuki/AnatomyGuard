"""AnatomyGuard: Tool-agnostic anatomical pose validation engine."""

from anatomy_guard.engine import validate
from anatomy_guard.evaluators import ConstraintEvaluator, EvaluatorRegistry, default_registry
from anatomy_guard.loader import load_ruleset
from anatomy_guard.models import (
    AxisLimit,
    ConstraintSpec,
    JointDefinition,
    Pose,
    RuleSet,
    Severity,
    Status,
    ValidationReport,
    Violation,
)

__version__ = "0.2.1"

__all__ = [
    "AxisLimit",
    "ConstraintEvaluator",
    "ConstraintSpec",
    "EvaluatorRegistry",
    "JointDefinition",
    "Pose",
    "RuleSet",
    "Severity",
    "Status",
    "ValidationReport",
    "Violation",
    "__version__",
    "default_registry",
    "load_ruleset",
    "validate",
]
