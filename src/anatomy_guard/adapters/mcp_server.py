"""Secure local MCP server (stdio) for AnatomyGuard.

Security model:
- Read-only, offline, pure computation (no shell execution, no network, no file writes).
- Never accepts arbitrary filesystem paths via MCP tool arguments: `ruleset` must match
  a strict identifier pattern (`^[a-z][a-z0-9_-]*$`) and resolve within built-in rules
  or an explicitly opted-in `--rules-dir` sandbox.
- Enforces bounds on input joint/axis counts to guard against malformed huge payloads.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Any

import yaml

from anatomy_guard.engine import validate
from anatomy_guard.evaluators import EvaluatorRegistry, default_registry
from anatomy_guard.loader import find_spec_dir, load_ruleset, validate_ruleset_semantics
from anatomy_guard.models import SCHEMA_VERSION, RuleSet

_RULESET_ID_RE = re.compile(r"^[a-z][a-z0-9_-]*$")
_MAX_JOINTS = 128
_MAX_AXES_PER_JOINT = 16


class MCPAnatomyService:
    """Stateless, sandboxed service backing the AnatomyGuard MCP tools.

    Separated from the MCP transport layer so it can be unit-tested directly
    and reused with custom EvaluatorRegistries or alternative transports.
    """

    def __init__(
        self,
        *,
        rules_dir: Path | None = None,
        registry: EvaluatorRegistry | None = None,
    ) -> None:
        self._builtin_rules_dir = (find_spec_dir() / "rules").resolve()
        self._custom_rules_dir: Path | None = None
        if rules_dir is not None:
            resolved_custom = rules_dir.resolve()
            if not resolved_custom.is_dir():
                raise FileNotFoundError(f"Custom rules directory does not exist: {resolved_custom}")
            self._custom_rules_dir = resolved_custom

        roots = [self._builtin_rules_dir]
        if self._custom_rules_dir is not None:
            roots.append(self._custom_rules_dir)
        self._allowed_roots: tuple[Path, ...] = tuple(roots)
        self._registry = registry if registry is not None else default_registry()

    def _discover_ruleset_files(self) -> dict[str, Path]:
        """Map safe ruleset IDs -> resolved YAML paths within allowed roots only."""
        discovered: dict[str, Path] = {}

        def _scan(root: Path) -> None:
            for yaml_path in sorted(root.rglob("*.yaml")):
                resolved = yaml_path.resolve()
                if not resolved.is_relative_to(root):
                    continue
                try:
                    with resolved.open("r", encoding="utf-8") as fh:
                        header = yaml.safe_load(fh)
                except Exception:
                    continue
                if isinstance(header, dict):
                    rid = header.get("id")
                    if isinstance(rid, str) and _RULESET_ID_RE.match(rid):
                        discovered[rid] = resolved

        _scan(self._builtin_rules_dir)
        if self._custom_rules_dir is not None:
            # Custom rules dir can add new IDs or override built-in IDs if explicitly enabled
            _scan(self._custom_rules_dir)
        return discovered

    def _resolve_safe_ruleset(self, ruleset_id: str) -> RuleSet:
        if not isinstance(ruleset_id, str) or not _RULESET_ID_RE.match(ruleset_id):
            raise ValueError(
                "Invalid ruleset identifier. Only lowercase identifiers matching "
                "'^[a-z][a-z0-9_-]*$' are allowed (filesystem paths are forbidden)."
            )

        catalog = self._discover_ruleset_files()
        target_path = catalog.get(ruleset_id)
        if target_path is None:
            available = ", ".join(sorted(catalog))
            raise ValueError(
                f"Unknown ruleset '{ruleset_id}'. Available rulesets: {available}"
            )

        return load_ruleset(target_path, allowed_roots=self._allowed_roots)

    def list_rulesets(self) -> dict[str, Any]:
        """List all ruleset IDs permitted in the current sandbox."""
        catalog = self._discover_ruleset_files()
        entries: list[dict[str, Any]] = []
        for rid in sorted(catalog):
            path = catalog[rid]
            source = (
                "builtin"
                if path.is_relative_to(self._builtin_rules_dir)
                else "custom"
            )
            ruleset = load_ruleset(path, allowed_roots=self._allowed_roots)
            sem_errors = validate_ruleset_semantics(ruleset)
            entries.append(
                {
                    "id": ruleset.id,
                    "name": ruleset.name,
                    "description": ruleset.description,
                    "schema_version": ruleset.schema_version,
                    "units": ruleset.units,
                    "source": source,
                    "self_contained": len(sem_errors) == 0,
                    "joint_count": len(ruleset.joints),
                    "constraint_count": len(ruleset.constraints),
                }
            )
        return {
            "custom_rules_enabled": self._custom_rules_dir is not None,
            "rulesets": entries,
        }

    def describe_ruleset(self, ruleset: str = "human_standard") -> dict[str, Any]:
        """Return joint/axis definitions, sign conventions, and active constraints."""
        rs = self._resolve_safe_ruleset(ruleset)
        joints_summary: dict[str, Any] = {}
        for joint_name, jdef in rs.joints.items():
            naming = (
                [f"left_{joint_name}", f"right_{joint_name}"]
                if jdef.bilateral
                else [joint_name]
            )
            joints_summary[joint_name] = {
                "pose_keys": naming,
                "parent": jdef.parent,
                "dof": jdef.dof,
                "description": jdef.description,
                "axes": {
                    axis_name: {
                        "positive": ax.positive,
                        "negative": ax.negative,
                        "hard_range": [ax.hard_min, ax.hard_max],
                        "comfort_range": (
                            [ax.comfort_min, ax.comfort_max]
                            if ax.comfort_min is not None and ax.comfort_max is not None
                            else None
                        ),
                        "locked": ax.locked,
                    }
                    for axis_name, ax in jdef.axes.items()
                },
            }

        constraints_summary = [
            {
                "id": c.id,
                "type": c.type,
                "enabled": c.enabled,
                "bilateral": c.bilateral,
                "severity": c.severity,
                "description": c.description,
                "rationale": c.rationale,
                "references": list(c.references),
            }
            for c in rs.constraints
        ]

        return {
            "id": rs.id,
            "name": rs.name,
            "schema_version": rs.schema_version,
            "units": rs.units,
            "references": rs.references,
            "joints": joints_summary,
            "constraints": constraints_summary,
        }

    def validate_pose(
        self,
        joints: dict[str, dict[str, float]],
        *,
        ruleset: str = "human_standard",
        strict: bool = False,
        pose_id: str | None = None,
    ) -> dict[str, Any]:
        """Validate joint angles against a permitted ruleset and return clamp suggestions."""
        if not isinstance(joints, dict) or not joints:
            raise ValueError("`joints` must be a non-empty object mapping joint names to axes.")
        if len(joints) > _MAX_JOINTS:
            raise ValueError(f"Too many joints ({len(joints)} > {_MAX_JOINTS}).")
        for jname, axes in joints.items():
            if not isinstance(axes, dict):
                raise ValueError(f"Joint '{jname}' must map axis names to numeric angles.")
            if len(axes) > _MAX_AXES_PER_JOINT:
                raise ValueError(
                    f"Joint '{jname}' has too many axes ({len(axes)} > {_MAX_AXES_PER_JOINT})."
                )

        rs = self._resolve_safe_ruleset(ruleset)
        pose_payload: dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "units": "deg",
            "joints": joints,
        }
        if pose_id is not None:
            pose_payload["pose_id"] = pose_id

        report = validate(pose_payload, rs, registry=self._registry, strict=strict)
        return report.to_schema_dict()


def create_mcp_server(
    *,
    rules_dir: Path | None = None,
    registry: EvaluatorRegistry | None = None,
) -> Any:
    """Create a FastMCP stdio server exposing AnatomyGuard validation tools."""
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError as exc:
        raise ImportError(
            "The optional 'mcp' dependency is required to run the MCP server. "
            'Install it with: pip install "anatomy-guard[mcp]"'
        ) from exc

    service = MCPAnatomyService(rules_dir=rules_dir, registry=registry)
    mcp = FastMCP(
        name="AnatomyGuard",
        instructions=(
            "Anatomical range-of-motion (ROM) and multi-joint kinematic pose validator. "
            "Call `describe_ruleset` first if you need exact joint names, axis names, and sign "
            "conventions (degrees, neutral reference pose = 0). Then call `validate_pose` to "
            "detect dislocated poses and receive `suggested_pose` corrections."
        ),
    )

    @mcp.tool()
    def validate_pose(
        joints: dict[str, dict[str, float]],
        ruleset: str = "human_standard",
        strict: bool = False,
        pose_id: str | None = None,
    ) -> dict[str, Any]:
        """Validate anatomical joint angles (in degrees) and return violations + suggested_pose.

        Args:
            joints: Map of joint names (e.g. `right_shoulder`, `right_elbow`, `right_forearm`)
                to axis angle maps in degrees.
            ruleset: Permitted ruleset identifier (default: `human_standard`).
                Filesystem paths are not accepted.
            strict: When True, comfort-range warnings also mark the pose as failed.
            pose_id: Optional caller-assigned identifier echoed back in the report.
        """
        return service.validate_pose(
            joints=joints,
            ruleset=ruleset,
            strict=strict,
            pose_id=pose_id,
        )

    @mcp.tool()
    def list_rulesets() -> dict[str, Any]:
        """List all anatomical rulesets available on this local AnatomyGuard MCP server."""
        return service.list_rulesets()

    @mcp.tool()
    def describe_ruleset(ruleset: str = "human_standard") -> dict[str, Any]:
        """Inspect joint names, axis sign conventions, ROM bounds, and dynamic constraints."""
        return service.describe_ruleset(ruleset=ruleset)

    return mcp


def run_stdio_server(*, rules_dir: Path | None = None) -> int:
    """Start the local AnatomyGuard MCP server over stdio."""
    server = create_mcp_server(rules_dir=rules_dir)
    server.run(transport="stdio")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="anatomy-guard-mcp",
        description="Run the AnatomyGuard local MCP server (stdio, offline, read-only).",
    )
    parser.add_argument(
        "--rules-dir",
        type=Path,
        default=None,
        help=(
            "Optional directory containing custom YAML rulesets to expose alongside "
            "built-in rules. Disabled by default for security."
        ),
    )
    args = parser.parse_args(argv)
    return run_stdio_server(rules_dir=args.rules_dir)


if __name__ == "__main__":
    sys.exit(main())
