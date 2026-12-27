# Changelog

All notable changes to AnatomyGuard will be documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- **Clinical Reference Grade Upper Limb (`spec/rules/modules/upper_limb.yaml`)**:
  - Added citation traceability (`references`) across schemas, models, loader, MCP `describe_ruleset`, and automated tests.
  - Recalibrated ROM against JOA 2022 and ISB 2005; added `scapula.posterior_tilt` and `shoulder.horizontal_adduction`.
  - Added sagittal forward-flexion scapulohumeral rhythm (>60 deg setting phase), overhead posterior scapular tilt, shoulder extension rotation limits, and elbow-extension forearm rotation modulation.
- **New `polygon_envelope` Evaluator**:
  - Pure 2D simple-polygon containment and boundary projection (`nearest_point`, `y_only`, `x_only`).
  - Replaced symmetric wrist approximation with an asymmetric 11-vertex Dart-Thrower's Motion (DTM) envelope.
- **Hand & Finger Module (`spec/rules/modules/hand.yaml`)**:
  - 15 bilateral joints (thumb CMC/MCP/IP + digits 2–5 MCP/PIP/DIP = 30 hand joints).
  - Intrafinger `DIP ≈ (2/3) PIP` coupling, MCP flexion–abduction collateral ligament lock, ring-finger juncturae tendinum interfinger enslaving (preserving peace and rock-horns gestures), and wrist–finger tenodesis constraints.
- **New `self_collision` Evaluator**:
  - Dependency-free spherical upper-limb forward kinematics and 3D capsule-vs-capsule collision checks against customizable torso/head obstacles (`upper_limb_self_collision`), with deterministic minimal-escape `suggested_pose` generation.
- **Spine, Pelvis & Neck Module (`spec/rules/modules/spine_neck.yaml`)**:
  - 4 midline joints (`pelvis`, `lumbar_spine`, `thoracic_spine`, `neck`) calibrated to ISB 2002 and JOA 2022.
  - Regional lumbar rotation lock (`±15°`), combined thoracolumbar flexion/rotation sums, lumbopelvic rhythm, and sagittal–rotation coupling for lumbar and cervical spine.
- **Lower Limb Module (`spec/rules/modules/lower_limb.yaml`)**:
  - 4 bilateral joints (`hip`, `knee`, `ankle`, `toes` = 8 lower-limb joints) adopting JOA 2022 revised ankle terminology.
  - Knee Screw-Home rotation lock, biarticular muscle constraints (hamstrings, rectus femoris, gastrocnemius), hip deep-flexion FAI limit, and asymmetric 2D ankle mortise envelope.
- **Documentation & Reference Dossier**:
  - Added `docs/references/upper_limb_biomechanics.md` and `docs/references/spine_and_lower_limb_biomechanics.md` summarizing primary clinical/biomechanical sources.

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
