# Changelog

All notable changes to AnatomyGuard will be documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- **Optional `upper_facing` axis in 2D Arm LUT (`lut_exporter.py`, `cotolie_arm_lut.mjs`, `docs/demo/index.html`)**: Exported `allowed_forearm_ranges_by_upper_facing` and `min_out_of_plane_deg_by_upper_facing` (`front`, `outer`, `inner`, `back`) alongside the `"any"` union so 3D apps can allow all orientations while 2D/Live2D apps can optionally restrict by inner-elbow direction.
- **Interactive offline browser demo (`docs/demo/index.html`)**: Zero-install 2D arm pose checker with drag handles, preset profiles, `upper_facing` and `maxOutOfPlaneDeg` toggles, and one-click correction preview.
- **MediaPipe Hands 21-landmark adapter (`src/anatomy_guard/adapters/mediapipe_hands.py`)**: Added `MediaPipeHandAdapter` and `landmarks_to_hand_pose()` translating 21 3D hand landmarks into canonical `hand.yaml` joint angles (`thumb_*`, `index_*`, `middle_*`, `ring_*`, `little_*`) with zero extra dependencies.
- **Browser ES module LUT helper (`examples/cotolie_arm_lut.mjs`)**: Added zero-dependency JS helpers (`isArmPoseAllowed`, `getMinOutOfPlaneDeg`, `clampForearmDeg`, `screenVectorToArmDeg`) for 2D camera-driven rigs such as Cotolie.
- **PyPI Trusted Publishing workflow (`.github/workflows/publish.yml`)**: Automated sdist/wheel build and OIDC PyPI publish on GitHub Release `published`.

### Removed
- **Legacy disabled `raised_elbow_palm_orientation_dislocation` rule**: Removed the obsolete `enabled: false` angle-sum block from `upper_limb.yaml` (forward-facing palm contradictions are already prevented by `hard_limit` + `shoulder_impingement_internal_rotation` + `elbow_extension_modulates_forearm_rotation` and FK LUT checks).

## [0.2.4] - 2026-12-27

### Fixed
- **Eliminated rounding non-convergence in self-correction loop**: Added shared `BOUNDARY_EPS = 1e-4` and `round_inward()` across evaluators and `engine.py`, preventing `round(..., 4)` from pushing clamped `suggested_value` outside exact bounds (previously caused 396/500 random poses to loop).
- **Intersected conflicting rule intervals in `engine.py`**: Replaced blind last-write-wins overwrite when building `suggested_pose` with interval intersection bounded by the target axis's hard/comfort limits.
- **Resolved scapulohumeral rhythm conflict (`upper_limb.yaml`, `kinematic_coupling.py`, `ruleset.schema.json`, `lut_exporter.py`)**: Added `enforce: "both" | "min_only" | "max_only"` for `ratio` constraints and applied `min_only` to abduction/flexion scapulohumeral rhythms, eliminating 39/2,208 empty `(flex, abd)` slices.
- **Tightened input validation (`models.py`, `hard_limit.py`)**: Rejected `NaN` / `Infinity` in `Pose` (`allow_inf_nan=False`), validated `comfort` bounds lie within `hard` bounds, and emitted `unknown_joint` / `unknown_axis` warnings when a pose references undefined joints or axes on a non-empty ruleset.
- **Fixed `anime_stylized` wrist override mismatch & `polygon_envelope` fallback**: Extended `wrist_dtm_envelope` and `tenodesis_wrist_*_mcp` overrides in `anime_stylized.yaml` to match `wrist.flexion` (`[-85, 95]`), and clamped `x`/`y` cleanly to polygon bounds under `y_only`/`x_only` strategies.
- **Removed `when_driver_range` boundary discontinuities & hardcoded `self_collision` escape bounds**: Connected `scapular_posterior_tilt_overhead`, `shoulder_extension_limits_rotation`, `rectus_femoris_hip_extension_limits_knee`, and `hip_deep_flexion_fai_internal_rotation` smoothly to target hard limits, added `-45°` breakpoint on `shoulder_impingement_internal_rotation`, and read escape search bounds dynamically from `ruleset.joints`.

### Added
- **Semantic ruleset validation (`validate_ruleset_semantics`)**: Added referential, reference-code, breakpoint-ordering, and hard-bound checks into `anatomy-guard validate-spec` and exposed `self_contained` on MCP `list_rulesets()`.
- **Consistency regression test suite (`tests/python/test_consistency.py`)**: Covers semantic checks, `NaN`/typo hygiene, rhythm solvability, `anime_stylized` wrist consistency, and zero-rounding-failure fuzzing; added LUT-vs-`validate()` parity check in `test_lut_exporter.py`.

## [0.2.3] - 2026-12-27

### Fixed
- **Aligned 2D arm LUT sampling grid (`lut_exporter.py`)**: Always includes axis range endpoints, key anchor angles (`0°`, `±90°`, `±180°`), step multiples, and conditional `axial_rotation` bounds (e.g., `-75°` at `90°` abduction). Tightened default steps (`flex=5°`, `abd=5°`, `rot=5°`, `elbow=5°`, `pron=15°`), increasing `human_standard` valid cells to `palm=1025 / back=1078 / edge=1137` (zero cells lost).

### Added
- **Per-cell minimum upper-arm out-of-plane angle (`min_out_of_plane_deg`)**: Added `min_out_of_plane_deg[facing][uBin][fBin]` (`asin(|upper_arm.x| / upper_len)` in `[0, 90]°`) to `export-lut` output so 2D apps can distinguish flat frontal-plane poses (`0°`) from poses requiring large forward/backward upper-arm swings.
- **CLI step-size flags for `export-lut`**: Added `--flexion-step`, `--abduction-step`, `--axial-rotation-step`, `--elbow-step`, and `--pronation-step`.

## [0.2.2] - 2026-12-27

### Fixed
- **Disabled faulty `raised_elbow_palm_orientation_dislocation` angle-sum heuristic (`upper_limb.yaml`)**: Set `enabled: false` pending replacement with a direct FK palm-normal orientation check. Verified via FK (`compute_upper_limb_frame()`) and real-body testing that `abd=90, rot=-50, elbow=90, pron=-80` produces a medial (torso-facing) palm `(-0.13, -0.11, -0.98)` rather than a forward-facing palm.
- **Corrected upper-limb golden tests**: Moved the old pose to `tests/golden/upper_limb/pass/raised_elbow_palm_medial.json`, and added FK-verified `tests/golden/upper_limb/fail/raised_elbow_palm_forward_dislocation.json` (`abd=90, rot=-70, elbow=90, pron=-180`, yielding `palm=(+0.94, +0.34, +0.00)` facing forward while failing `hard_limit:right_forearm.pronation`).
- **Updated `docs/lut.md` sample intervals**: Updated `upper_arm ≈ 90°` palm-facing forbidden zones reflecting the disabled heuristic (`human_standard`: `-30°..+20°`, `anime_stylized`: `-10°..+10°`).

## [0.2.1] - 2026-12-27

### Fixed
- **Official Verbatim Apache License 2.0 (`LICENSE`)**: Replaced shortened license file with the complete Apache 2.0 text including the official `APPENDIX`, fixing GitHub's license detection (`NOASSERTION` -> `Apache-2.0`).
- **Clinical Calibration of Shoulder Internal Rotation (`upper_limb.yaml`)**: Relaxed `shoulder_impingement_internal_rotation` at `90°` abduction from `-55°` to `-75°` to align with AAOS / Norkin-White (`70°`) and JOA (`70°–80°`) 2nd-position clinical norms while preserving `raised_elbow_palm_orientation_dislocation` detection.

### Added
- **Built-in `anime_stylized` Preset (`spec/rules/presets/anime_stylized.yaml`)**: Relaxed stylized profile extending `human_standard` (allowing `-90°` shoulder internal rotation at `90°` abduction so bent forearms can hang straight down vertically) while still blocking dislocated palm contradictions.
- **2D Arm Pose Lookup Table Exporter (`anatomy-guard export-lut`)**: Added `src/anatomy_guard/adapters/lut_exporter.py`, `compute_upper_limb_frame()` (with palm normal/thumb direction), and [docs/lut.md](docs/lut.md) to export compact browser-ready JSON lookup tables (`upper_arm_angle × forearm_angle × palm/back/edge`) with zero runtime dependencies.

## [0.2.0] - 2026-12-27

### Added
- **Full-Body Modular Specification (52 Bilateral/Midline Joints, 33 Dynamic Constraints)**:
  - **Clinical Reference Grade Upper Limb (`spec/rules/modules/upper_limb.yaml`)**: Recalibrated ROM against JOA 2022 and ISB 2005; added `scapula.posterior_tilt`, `shoulder.horizontal_adduction`, forward-flexion scapulohumeral rhythm (>60° setting phase), overhead posterior scapular tilt, shoulder extension rotation limits, and elbow-extension forearm rotation modulation.
  - **Hand & Finger Module (`spec/rules/modules/hand.yaml`)**: 15 bilateral joints (30 hand joints) with intrafinger `DIP ≈ (2/3) PIP` coupling, MCP flexion–abduction collateral ligament lock, ring-finger juncturae tendinum enslaving (preserving peace/rock-horns gestures), and wrist–finger tenodesis constraints.
  - **Spine, Pelvis & Neck Module (`spec/rules/modules/spine_neck.yaml`)**: 4 midline joints (`pelvis`, `lumbar_spine`, `thoracic_spine`, `neck`) with lumbar facet rotation limits (`±15°`), combined thoracolumbar flexion/rotation sums, lumbopelvic rhythm, and lumbar/cervical sagittal–rotation coupling.
  - **Lower Limb Module (`spec/rules/modules/lower_limb.yaml`)**: 4 bilateral joints (8 lower-limb joints) adopting JOA 2022 revised ankle terminology, knee Screw-Home rotation lock, biarticular muscle constraints (hamstrings, rectus femoris, gastrocnemius), hip deep-flexion FAI limit, and asymmetric 2D ankle mortise envelope.
- **New Constraint Evaluators**:
  - `polygon_envelope`: 2D non-rectangular anatomical envelope evaluation and boundary projection (`nearest_point`, `y_only`, `x_only`) powering wrist Dart-Thrower's Motion (DTM) and ankle mortise constraints.
  - `self_collision`: Dependency-free spherical upper-limb forward kinematics and 3D capsule-vs-capsule collision checks against customizable torso/head obstacles (`upper_limb_self_collision`).
- **Academic Citation Traceability (`references`)**:
  - Added `references` catalog and per-joint/per-constraint citation fields across JSON Schema, Pydantic models, loader, MCP `describe_ruleset`, and automated test verification.
- **Documentation & Reference Dossiers**:
  - Added `docs/references/upper_limb_biomechanics.md` and `docs/references/spine_and_lower_limb_biomechanics.md`.
  - Expanded Golden Test suite to 51 cases (140 total tests) verifying pass/warn/fail outcomes and the self-correction invariant.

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
