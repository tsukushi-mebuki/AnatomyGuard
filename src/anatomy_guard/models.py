"""Immutable Pydantic v2 data models for AnatomyGuard specifications and reports."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SCHEMA_VERSION = "0.1.0"

Severity = Literal["error", "warning"]
Status = Literal["pass", "warn", "fail"]


class AxisLimit(BaseModel):
    """Single-axis anatomical range of motion definition."""

    model_config = ConfigDict(frozen=True)

    positive: str | None = None
    negative: str | None = None
    hard_min: float
    hard_max: float
    comfort_min: float | None = None
    comfort_max: float | None = None
    locked: bool = False
    description: str | None = None
    references: tuple[str, ...] = Field(default_factory=tuple)

    @model_validator(mode="after")
    def _validate_bounds(self) -> AxisLimit:
        if self.hard_min > self.hard_max:
            raise ValueError(f"hard_min ({self.hard_min}) must be <= hard_max ({self.hard_max})")
        if (self.comfort_min is None) != (self.comfort_max is None):
            raise ValueError("comfort_min and comfort_max must either both be set or both be None")
        if self.comfort_min is not None and self.comfort_max is not None:
            if self.comfort_min > self.comfort_max:
                raise ValueError(
                    f"comfort_min ({self.comfort_min}) must be <= comfort_max ({self.comfort_max})"
                )
            if self.comfort_min < self.hard_min or self.comfort_max > self.hard_max:
                raise ValueError(
                    f"comfort range [{self.comfort_min}, {self.comfort_max}] must lie within "
                    f"hard range [{self.hard_min}, {self.hard_max}]"
                )
        return self


class JointDefinition(BaseModel):
    """Joint structural metadata and per-axis limits."""

    model_config = ConfigDict(frozen=True)

    bilateral: bool = True
    parent: str | None = None
    dof: int | None = Field(default=None, ge=0, le=3)
    description: str | None = None
    references: tuple[str, ...] = Field(default_factory=tuple)
    axes: dict[str, AxisLimit]


class ConstraintSpec(BaseModel):
    """Declarative multi-axis / multi-joint constraint specification.

    Extra fields are intentionally permitted so third-party custom evaluators
    can declare their own parameters directly in YAML rulesets.
    """

    model_config = ConfigDict(frozen=True, extra="allow")

    id: str
    type: str
    enabled: bool = True
    bilateral: bool = True
    severity: Severity = "error"
    description: str | None = None
    rationale: str | None = None
    references: tuple[str, ...] = Field(default_factory=tuple)

    def extra_params(self) -> dict[str, Any]:
        """Return evaluator-specific fields beyond the shared metadata."""
        return dict(self.model_extra or {})


class RuleSet(BaseModel):
    """Resolved, self-contained anatomical ruleset."""

    model_config = ConfigDict(frozen=True)

    schema_version: str = SCHEMA_VERSION
    id: str
    name: str | None = None
    description: str | None = None
    units: Literal["deg"] = "deg"
    references: dict[str, str] = Field(default_factory=dict)
    joints: dict[str, JointDefinition] = Field(default_factory=dict)
    constraints: tuple[ConstraintSpec, ...] = Field(default_factory=tuple)


class Pose(BaseModel):
    """Tool-agnostic joint angle pose input."""

    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    schema_version: str = SCHEMA_VERSION
    pose_id: str | None = None
    units: Literal["deg"] = "deg"
    metadata: dict[str, Any] = Field(default_factory=dict)
    joints: dict[str, dict[str, float]]


class Violation(BaseModel):
    """Single rule violation with clamp recommendation."""

    model_config = ConfigDict(frozen=True)

    rule_id: str
    rule_type: str
    severity: Severity
    joint: str
    axis: str
    actual: float
    allowed_range: tuple[float, float]
    suggested_value: float
    message: str
    rationale: str | None = None


class ValidationReport(BaseModel):
    """Deterministic output returned by the pure validation engine."""

    model_config = ConfigDict(frozen=True)

    schema_version: str = SCHEMA_VERSION
    ruleset_id: str
    pose_id: str | None = None
    status: Status
    passed: bool
    violations: tuple[Violation, ...] = Field(default_factory=tuple)
    suggested_pose: dict[str, dict[str, float]] = Field(default_factory=dict)

    def to_schema_dict(self) -> dict[str, Any]:
        """Serialize into a plain dict matching spec/schemas/report.schema.json."""
        return self.model_dump(mode="json")
