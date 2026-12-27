"""RuleSet loading, modular include merging, inheritance (`extends`), and overrides."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

import yaml

from anatomy_guard.models import ConstraintSpec, JointDefinition, RuleSet

_SPEC_DIR_CANDIDATES = (
    Path(__file__).resolve().parents[2] / "spec",  # Editable / repo checkout
    Path(__file__).resolve().parent / "_spec",     # Installed wheel bundle
    Path.cwd() / "spec",                           # Working directory fallback
)


def find_spec_dir() -> Path:
    """Locate the `spec/` directory containing schemas and built-in YAML rules."""
    for candidate in _SPEC_DIR_CANDIDATES:
        if (candidate / "rules").is_dir() and (candidate / "schemas").is_dir():
            return candidate
    raise FileNotFoundError(
        "Could not locate AnatomyGuard 'spec/' directory. "
        "Pass an explicit path to load_ruleset()."
    )


def resolve_ruleset_path(path_or_name: str | Path) -> Path:
    """Resolve either an explicit file path or a built-in ruleset name."""
    raw = Path(path_or_name)
    if raw.is_file():
        return raw.resolve()

    spec_rules = find_spec_dir() / "rules"
    candidates = [
        spec_rules / f"{path_or_name}.yaml",
        spec_rules / f"{path_or_name}.yml",
        spec_rules / "presets" / f"{path_or_name}.yaml",
        spec_rules / "presets" / f"{path_or_name}.yml",
        spec_rules / "modules" / f"{path_or_name}.yaml",
        spec_rules / "modules" / f"{path_or_name}.yml",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()

    raise FileNotFoundError(f"Ruleset not found: {path_or_name}")


def _deep_merge_joint_dicts(
    base: dict[str, Any], incoming: dict[str, Any]
) -> dict[str, Any]:
    merged = deepcopy(base)
    for joint_name, joint_def in incoming.items():
        if joint_name not in merged:
            merged[joint_name] = deepcopy(joint_def)
            continue
        existing = merged[joint_name]
        for key, value in joint_def.items():
            if key == "axes" and isinstance(value, dict):
                existing.setdefault("axes", {})
                for axis_name, axis_def in value.items():
                    if axis_name in existing["axes"]:
                        existing["axes"][axis_name].update(deepcopy(axis_def))
                    else:
                        existing["axes"][axis_name] = deepcopy(axis_def)
            else:
                existing[key] = deepcopy(value)
    return merged


def _merge_constraints(
    base: list[dict[str, Any]], incoming: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    by_id: dict[str, dict[str, Any]] = {c["id"]: deepcopy(c) for c in base}
    order: list[str] = [c["id"] for c in base]
    for item in incoming:
        cid = item["id"]
        if cid in by_id:
            by_id[cid].update(deepcopy(item))
        else:
            by_id[cid] = deepcopy(item)
            order.append(cid)
    return [by_id[cid] for cid in order]


def _apply_overrides(
    joints: dict[str, Any],
    constraints: list[dict[str, Any]],
    overrides: dict[str, Any],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    joint_overrides = overrides.get("joints", {})
    if joint_overrides:
        joints = _deep_merge_joint_dicts(joints, joint_overrides)

    constraint_overrides = overrides.get("constraints", {})
    if constraint_overrides:
        updated: list[dict[str, Any]] = []
        known_ids = {c["id"] for c in constraints}
        for unknown in set(constraint_overrides) - known_ids:
            raise ValueError(f"Override references unknown constraint id: '{unknown}'")
        for item in constraints:
            cid = item["id"]
            if cid in constraint_overrides:
                merged = deepcopy(item)
                merged.update(deepcopy(constraint_overrides[cid]))
                updated.append(merged)
            else:
                updated.append(item)
        constraints = updated

    return joints, constraints


def _assert_within_allowed_roots(path: Path, allowed_roots: tuple[Path, ...] | None) -> None:
    if allowed_roots is None:
        return
    resolved = path.resolve()
    for root in allowed_roots:
        if resolved.is_relative_to(root.resolve()):
            return
    raise PermissionError(
        f"Access denied: ruleset path '{resolved.name}' is outside allowed rule directories."
    )


def _load_raw_resolved(
    path: Path,
    visited: set[Path],
    allowed_roots: tuple[Path, ...] | None = None,
) -> dict[str, Any]:
    resolved = path.resolve()
    _assert_within_allowed_roots(resolved, allowed_roots)
    if resolved in visited:
        raise ValueError(f"Circular ruleset extends/includes detected at: {resolved}")
    visited = visited | {resolved}

    with resolved.open("r", encoding="utf-8") as fh:
        data: dict[str, Any] = yaml.safe_load(fh) or {}

    joints: dict[str, Any] = {}
    constraints: list[dict[str, Any]] = []
    references: dict[str, str] = {}

    if "extends" in data and data["extends"]:
        parent_ref = data["extends"]
        parent_candidate = (resolved.parent / parent_ref).resolve()
        parent_path = (
            parent_candidate if parent_candidate.is_file() else resolve_ruleset_path(parent_ref)
        )
        parent_data = _load_raw_resolved(parent_path, visited, allowed_roots=allowed_roots)
        references.update(parent_data.get("references", {}))
        joints = _deep_merge_joint_dicts(joints, parent_data.get("joints", {}))
        constraints = _merge_constraints(constraints, parent_data.get("constraints", []))

    for include_ref in data.get("includes", []) or []:
        include_path = (resolved.parent / include_ref).resolve()
        if not include_path.is_file():
            include_path = resolve_ruleset_path(include_ref)
        inc_data = _load_raw_resolved(include_path, visited, allowed_roots=allowed_roots)
        references.update(inc_data.get("references", {}))
        joints = _deep_merge_joint_dicts(joints, inc_data.get("joints", {}))
        constraints = _merge_constraints(constraints, inc_data.get("constraints", []))

    if data.get("references"):
        references.update(data["references"])
    if data.get("joints"):
        joints = _deep_merge_joint_dicts(joints, data["joints"])
    if data.get("constraints"):
        constraints = _merge_constraints(constraints, data["constraints"])
    if data.get("overrides"):
        joints, constraints = _apply_overrides(joints, constraints, data["overrides"])

    return {
        "schema_version": data.get("schema_version", "0.1.0"),
        "id": data["id"],
        "name": data.get("name"),
        "description": data.get("description"),
        "units": data.get("units", "deg"),
        "references": references,
        "joints": joints,
        "constraints": constraints,
    }


def load_ruleset(
    path_or_name: str | Path = "human_standard",
    *,
    allowed_roots: tuple[Path, ...] | None = None,
) -> RuleSet:
    """Load and resolve a ruleset YAML (with `extends`, `includes`, and `overrides`).

    When `allowed_roots` is provided, the target file and every transitively referenced
    `extends` / `includes` file must resolve inside one of those directories.
    """
    path = resolve_ruleset_path(path_or_name)
    resolved = _load_raw_resolved(path, visited=set(), allowed_roots=allowed_roots)

    joints = {
        name: JointDefinition.model_validate(spec)
        for name, spec in resolved["joints"].items()
    }
    constraints = tuple(
        ConstraintSpec.model_validate(item) for item in resolved["constraints"]
    )
    return RuleSet(
        schema_version=resolved["schema_version"],
        id=resolved["id"],
        name=resolved["name"],
        description=resolved["description"],
        units=resolved["units"],
        references=resolved["references"],
        joints=joints,
        constraints=constraints,
    )


def _check_joint_axis_ref(
    ruleset: RuleSet, joint: str, axis: str, label: str, errors: list[str]
) -> None:
    jdef = ruleset.joints.get(joint)
    if jdef is None:
        errors.append(f"{label}: unknown joint '{joint}'")
    elif axis not in jdef.axes:
        errors.append(f"{label}: unknown axis '{axis}' on joint '{joint}'")


def validate_ruleset_semantics(ruleset: RuleSet) -> list[str]:
    """Validate internal referential and numerical consistency of a resolved RuleSet."""
    errors: list[str] = []

    for joint_name, jdef in ruleset.joints.items():
        if jdef.parent is not None and jdef.parent not in ruleset.joints:
            errors.append(f"joint '{joint_name}': unknown parent '{jdef.parent}'")
        for ref_code in jdef.references:
            if ref_code not in ruleset.references:
                errors.append(f"joint '{joint_name}': unknown reference '{ref_code}'")
        for axis_name, ax in jdef.axes.items():
            for ref_code in ax.references:
                if ref_code not in ruleset.references:
                    errors.append(
                        f"axis '{joint_name}.{axis_name}': unknown reference '{ref_code}'"
                    )

    for c in ruleset.constraints:
        params = c.extra_params()
        for ref_code in c.references:
            if ref_code not in ruleset.references:
                errors.append(f"constraint '{c.id}': unknown reference '{ref_code}'")

        if c.type == "conditional_limit":
            driver = params.get("driver", {})
            target = params.get("target", {})
            _check_joint_axis_ref(
                ruleset, driver["joint"], driver["axis"], f"constraint '{c.id}' driver", errors
            )
            _check_joint_axis_ref(
                ruleset, target["joint"], target["axis"], f"constraint '{c.id}' target", errors
            )
            bps = params.get("breakpoints", [])
            dvals = [float(b["driver_value"]) for b in bps]
            if dvals != sorted(dvals):
                errors.append(f"constraint '{c.id}': breakpoints driver_value not sorted")
            if len(set(dvals)) != len(dvals):
                errors.append(f"constraint '{c.id}': duplicate driver_value in breakpoints")
            t_jdef = ruleset.joints.get(target["joint"])
            t_lim = t_jdef.axes.get(target["axis"]) if t_jdef else None
            for b in bps:
                lo, hi = float(b["min"]), float(b["max"])
                if lo > hi:
                    errors.append(
                        f"constraint '{c.id}': breakpoint min ({lo}) > max ({hi})"
                    )
                if t_lim is not None and (lo < t_lim.hard_min - 1e-6 or hi > t_lim.hard_max + 1e-6):
                    errors.append(
                        f"constraint '{c.id}': breakpoint [{lo}, {hi}] exceeds "
                        f"{target['joint']}.{target['axis']} hard "
                        f"[{t_lim.hard_min}, {t_lim.hard_max}]"
                    )
        elif c.type == "kinematic_coupling":
            mode = params.get("mode")
            if mode == "ratio":
                drv = params["driver"]
                flw = params["follower"]
                _check_joint_axis_ref(
                    ruleset, drv["joint"], drv["axis"], f"constraint '{c.id}' driver", errors
                )
                _check_joint_axis_ref(
                    ruleset, flw["joint"], flw["axis"], f"constraint '{c.id}' follower", errors
                )
            elif mode == "weighted_sum":
                for term in params.get("terms", []):
                    _check_joint_axis_ref(
                        ruleset, term["joint"], term["axis"], f"constraint '{c.id}' term", errors
                    )
                for cond in params.get("conditions", []) or []:
                    _check_joint_axis_ref(
                        ruleset,
                        cond["joint"],
                        cond["axis"],
                        f"constraint '{c.id}' condition",
                        errors,
                    )
                if "clamp_target" in params:
                    ct = params["clamp_target"]
                    _check_joint_axis_ref(
                        ruleset,
                        ct["joint"],
                        ct["axis"],
                        f"constraint '{c.id}' clamp_target",
                        errors,
                    )
        elif c.type == "polygon_envelope":
            xr = params["x_axis"]
            yr = params["y_axis"]
            _check_joint_axis_ref(
                ruleset, xr["joint"], xr["axis"], f"constraint '{c.id}' x_axis", errors
            )
            _check_joint_axis_ref(
                ruleset, yr["joint"], yr["axis"], f"constraint '{c.id}' y_axis", errors
            )
            verts = params.get("vertices", [])
            xs = [float(v[0]) for v in verts]
            ys = [float(v[1]) for v in verts]
            x_jdef = ruleset.joints.get(xr["joint"])
            y_jdef = ruleset.joints.get(yr["joint"])
            x_lim = x_jdef.axes.get(xr["axis"]) if x_jdef else None
            y_lim = y_jdef.axes.get(yr["axis"]) if y_jdef else None
            if x_lim is not None and (
                min(xs) < x_lim.hard_min - 1e-6 or max(xs) > x_lim.hard_max + 1e-6
            ):
                errors.append(
                    f"constraint '{c.id}': polygon X [{min(xs)}, {max(xs)}] exceeds "
                    f"{xr['joint']}.{xr['axis']} hard [{x_lim.hard_min}, {x_lim.hard_max}]"
                )
            if y_lim is not None and (
                min(ys) < y_lim.hard_min - 1e-6 or max(ys) > y_lim.hard_max + 1e-6
            ):
                errors.append(
                    f"constraint '{c.id}': polygon Y [{min(ys)}, {max(ys)}] exceeds "
                    f"{yr['joint']}.{yr['axis']} hard [{y_lim.hard_min}, {y_lim.hard_max}]"
                )

    return errors
