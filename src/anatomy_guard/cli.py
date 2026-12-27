"""Command-line interface for AnatomyGuard."""

from __future__ import annotations

import argparse
import glob
import json
import sys
from pathlib import Path
from typing import Any

import jsonschema
import yaml

from anatomy_guard.engine import validate
from anatomy_guard.loader import find_spec_dir, load_ruleset, validate_ruleset_semantics


def _expand_paths(patterns: list[str]) -> list[Path]:
    paths: list[Path] = []
    for pattern in patterns:
        matches = glob.glob(pattern, recursive=True)
        if matches:
            paths.extend(Path(m) for m in sorted(matches) if Path(m).is_file())
        else:
            candidate = Path(pattern)
            if candidate.is_file():
                paths.append(candidate)
            else:
                raise FileNotFoundError(f"Pose file not found: {pattern}")
    return paths


def _cmd_check(args: argparse.Namespace) -> int:
    ruleset = load_ruleset(args.ruleset)
    files = _expand_paths(args.files)

    reports: list[dict[str, Any]] = []
    all_passed = True

    for file_path in files:
        with file_path.open("r", encoding="utf-8") as fh:
            raw = json.load(fh)
        # Support both raw Pose JSON and Golden Test wrapper files containing a `pose` key
        pose_data = raw["pose"] if isinstance(raw, dict) and "pose" in raw else raw
        report = validate(pose_data, ruleset, strict=args.strict)
        if not report.passed:
            all_passed = False

        if args.json:
            entry = report.to_schema_dict()
            entry["source_file"] = str(file_path)
            reports.append(entry)
        else:
            badge = {"pass": "PASS", "warn": "WARN", "fail": "FAIL"}[report.status]
            print(f"[{badge}] {file_path} (ruleset={ruleset.id})")
            for v in report.violations:
                print(
                    f"  - [{v.severity.upper()}] {v.rule_id}: {v.message} "
                    f"(suggested={v.suggested_value})"
                )

    if args.json:
        print(json.dumps(reports, indent=2, ensure_ascii=False))

    return 0 if all_passed else 1


def _cmd_rules(args: argparse.Namespace) -> int:
    ruleset = load_ruleset(args.ruleset)
    print(f"RuleSet: {ruleset.id} (schema v{ruleset.schema_version}, units={ruleset.units})")
    if ruleset.name:
        print(f"Name:    {ruleset.name}")
    print(f"\nJoints ({len(ruleset.joints)}):")
    for joint_name, joint in ruleset.joints.items():
        side_tag = "bilateral" if joint.bilateral else "single"
        axes = ", ".join(joint.axes.keys())
        print(f"  - {joint_name} [{side_tag}, DOF={joint.dof}]: {axes}")
    print(f"\nConstraints ({len(ruleset.constraints)}):")
    for c in ruleset.constraints:
        state = "enabled" if c.enabled else "disabled"
        print(f"  - {c.id} ({c.type}, {c.severity}, {state})")
    return 0


def _cmd_validate_spec(_args: argparse.Namespace) -> int:
    spec_dir = find_spec_dir()
    schema_path = spec_dir / "schemas" / "ruleset.schema.json"
    with schema_path.open("r", encoding="utf-8") as fh:
        ruleset_schema = json.load(fh)

    validator = jsonschema.Draft202012Validator(ruleset_schema)
    rule_files = sorted((spec_dir / "rules").rglob("*.yaml"))
    errors_found = False

    for rf in rule_files:
        with rf.open("r", encoding="utf-8") as fh:
            content = yaml.safe_load(fh)
        errs = list(validator.iter_errors(content))
        if errs:
            errors_found = True
            print(f"[FAIL] {rf}")
            for err in errs:
                print(f"  - {err.message}")
            continue
        # Run semantic checks on standalone rulesets and presets (modules like `hand.yaml`
        # may reference joints defined in sibling modules such as `wrist` in `upper_limb.yaml`).
        if rf.parent.name != "modules":
            rs = load_ruleset(rf)
            sem_errs = validate_ruleset_semantics(rs)
            if sem_errs:
                errors_found = True
                print(f"[FAIL] {rf} (semantic)")
                for msg in sem_errs:
                    print(f"  - {msg}")
                continue
        print(f"[PASS] {rf}")

    return 1 if errors_found else 0


def _cmd_mcp(args: argparse.Namespace) -> int:
    from anatomy_guard.adapters.mcp_server import run_stdio_server

    return run_stdio_server(rules_dir=args.rules_dir)


def _cmd_export_lut(args: argparse.Namespace) -> int:
    from anatomy_guard.adapters.lut_exporter import export_2d_arm_lut

    ruleset = load_ruleset(args.ruleset)
    lut = export_2d_arm_lut(
        ruleset,
        bin_size_deg=args.bin_size,
        flexion_step_deg=args.flexion_step,
        abduction_step_deg=args.abduction_step,
        axial_rotation_step_deg=args.axial_rotation_step,
        elbow_step_deg=args.elbow_step,
        pronation_step_deg=args.pronation_step,
        palm_threshold=args.palm_threshold,
        min_projected_len=args.min_projected_len,
        strict=args.strict,
        include_collision=not args.no_collision,
    )
    payload = json.dumps(lut, indent=None if args.compact else 2, ensure_ascii=False)
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload + "\n", encoding="utf-8")
        print(
            f"[OK] Exported 2D arm LUT ({ruleset.id}, bin={args.bin_size} deg, "
            f"cells={lut['stats']['valid_cells']}) -> {args.output}"
        )
    else:
        print(payload)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="anatomy-guard",
        description="AnatomyGuard: Anatomical range-of-motion validator for poses and rigs.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_check = sub.add_parser("check", help="Validate one or more pose JSON files.")
    p_check.add_argument("files", nargs="+", help="Pose JSON file paths or glob patterns.")
    p_check.add_argument(
        "-r",
        "--ruleset",
        default="human_standard",
        help="Built-in ruleset name or path to a custom YAML ruleset (default: human_standard).",
    )
    p_check.add_argument(
        "--strict",
        action="store_true",
        help="Treat comfort-limit warnings as failures.",
    )
    p_check.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON output.",
    )
    p_check.set_defaults(func=_cmd_check)

    p_rules = sub.add_parser("rules", help="Inspect joints and constraints in a ruleset.")
    p_rules.add_argument(
        "-r",
        "--ruleset",
        default="human_standard",
        help="Built-in ruleset name or path to a custom YAML ruleset.",
    )
    p_rules.set_defaults(func=_cmd_rules)

    p_spec = sub.add_parser(
        "validate-spec",
        help="Validate built-in YAML rules against JSON Schema.",
    )
    p_spec.set_defaults(func=_cmd_validate_spec)

    p_mcp = sub.add_parser(
        "mcp",
        help="Start the local offline stdio MCP server for AI agents.",
    )
    p_mcp.add_argument(
        "--rules-dir",
        type=Path,
        default=None,
        help="Optional sandboxed directory of custom YAML rulesets (disabled by default).",
    )
    p_mcp.set_defaults(func=_cmd_mcp)

    p_lut = sub.add_parser(
        "export-lut",
        help="Export a browser-ready 2D arm posture x palm/back lookup table (JSON).",
    )
    p_lut.add_argument(
        "-r",
        "--ruleset",
        default="human_standard",
        help="Built-in ruleset/preset name (e.g., human_standard, anime_stylized) or YAML path.",
    )
    p_lut.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="Write JSON output to this file path (prints to stdout when omitted).",
    )
    p_lut.add_argument(
        "--bin-size",
        type=int,
        default=10,
        help="Angular bin width in degrees (divisor of 180, default: 10).",
    )
    p_lut.add_argument(
        "--palm-threshold",
        type=float,
        default=0.5,
        help="Minimum |palm.x| component to classify as 'palm' or 'back' (default: 0.5).",
    )
    p_lut.add_argument(
        "--min-projected-len",
        type=float,
        default=0.25,
        help="Minimum 2D segment projection ratio to ignore foreshortened poses (default: 0.25).",
    )
    p_lut.add_argument(
        "--strict",
        action="store_true",
        help="Use comfort limits instead of hard anatomical limits.",
    )
    p_lut.add_argument(
        "--no-collision",
        action="store_true",
        help="Disable upper-limb torso/head capsule self-collision filtering.",
    )
    p_lut.add_argument(
        "--compact",
        action="store_true",
        help="Emit minified JSON without indentation.",
    )
    p_lut.add_argument(
        "--flexion-step", type=float, default=5.0, help="Shoulder flexion step (deg)."
    )
    p_lut.add_argument(
        "--abduction-step", type=float, default=5.0, help="Shoulder abduction step (deg)."
    )
    p_lut.add_argument(
        "--axial-rotation-step", type=float, default=5.0, help="Shoulder rotation step (deg)."
    )
    p_lut.add_argument(
        "--elbow-step", type=float, default=5.0, help="Elbow flexion step (deg)."
    )
    p_lut.add_argument(
        "--pronation-step", type=float, default=15.0, help="Forearm pronation step (deg)."
    )
    p_lut.set_defaults(func=_cmd_export_lut)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
