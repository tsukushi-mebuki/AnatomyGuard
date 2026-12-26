"""Base protocol for Layer 3 environment adapters (Blender, ComfyUI, Live2D, MCP)."""

from __future__ import annotations

from typing import Generic, Protocol, TypeVar, runtime_checkable

from anatomy_guard.models import Pose, ValidationReport

RawPoseT = TypeVar("RawPoseT")


@runtime_checkable
class PoseAdapter(Protocol, Generic[RawPoseT]):
    """Translates between a host tool's coordinate/parameter format and AnatomyGuard Pose."""

    adapter_name: str

    def to_pose(self, raw: RawPoseT) -> Pose:
        """Convert host tool pose data into canonical anatomical Pose angles (deg)."""
        ...

    def apply_suggestions(self, raw: RawPoseT, report: ValidationReport) -> RawPoseT:
        """Project `report.suggested_pose` back into the host tool's representation."""
        ...
