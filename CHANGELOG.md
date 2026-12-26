# Changelog

All notable changes to AnatomyGuard will be documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/).

## [0.1.0] - 2026-12-26

### Added
- **Layer 1 Specification (`spec/`)**:
  - JSON Schemas (`ruleset.schema.json`, `pose.schema.json`, `report.schema.json`, Draft 2020-12).
  - Modular upper-limb anatomical ruleset (`modules/upper_limb.yaml`, aggregated via `human_standard.yaml`) covering scapula, shoulder, elbow, forearm, and wrist.
  - Anatomical coordinate & sign conventions documentation (`docs/conventions.md`).
- **Layer 2 Core Engine & CLI (`src/anatomy_guard/`)**:
  - Pure, deterministic `validate(pose, ruleset, registry=..., strict=...)` engine with `suggested_pose` clamp recommendations.
  - Modular YAML loader supporting `extends`, `includes`, `overrides`, and sandboxed `allowed_roots`.
  - Pluggable `ConstraintEvaluator` registry (`hard_limit`, `conditional_limit`, `kinematic_coupling`).
  - `anatomy-guard` CLI (`check`, `rules`, `validate-spec`, `mcp`).
- **Layer 3 Local MCP Server (`src/anatomy_guard/adapters/mcp_server.py`)**:
  - Zero-cost, offline, read-only stdio MCP server (`anatomy-guard-mcp`) exposing `list_rulesets`, `describe_ruleset`, and `validate_pose`.
  - Strict ID validation, path-traversal prevention, sandboxed `--rules-dir`, and payload bounds.
- **Testing & CI**:
  - Language-agnostic Golden Test suite (`tests/golden/upper_limb/`) verifying pass/warn/fail cases and the self-correction invariant.
  - Automated GitHub Actions CI running spec validation, `ruff`, `mypy --strict`, and `pytest`.
