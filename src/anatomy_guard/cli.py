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
from anatomy_guard.loader import find_spec_dir, load_ruleset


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
        else:
            print(f"[PASS] {rf}")

    return 1 if errors_found else 0


def _cmd_mcp(args: argparse.Namespace) -> int:
    from anatomy_guard.adapters.mcp_server import run_stdio_server

    return run_stdio_server(rules_dir=args.rules_dir)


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

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
