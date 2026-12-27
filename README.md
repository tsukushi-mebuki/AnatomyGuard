# AnatomyGuard

**English** | [日本語](README.ja.md)

**Tool-agnostic anatomical range-of-motion (ROM) specification and pure-logic pose validation engine for generative AI, rigging, and 2D/3D avatars.**

AnatomyGuard prevents impossible "dislocated" poses (such as a raised elbow with a forward-facing palm that exceeds shoulder + forearm twist limits, or arm elevation without scapular upward rotation) by separating declarative anatomical rules from any specific 3D/2D software.

---

## Why AnatomyGuard?

* **Language- & Tool-Agnostic Specification (`spec/`)**: Rules live in versioned YAML validated by JSON Schema — usable across Python, future Rust/WASM cores, ComfyUI, Blender, Live2D, and LLM agents.
* **Beyond Single-Axis Clamping**: Evaluates not only single-joint hard/comfort limits and locked DOFs, but also **conditional limits** (`IF parent angle THEN dynamic child ROM`) and **kinematic coupling** (scapulohumeral rhythm, multi-joint weighted twist sums).
* **Deterministic & Pure**: `validate(pose, ruleset)` is a pure function returning structured violations, anatomical rationale, and a clamped `suggested_pose` ready for AI self-correction loops.
* **Built to Be Modified**: Fork built-in human rules with `extends` + `overrides` for stylized anime/chibi characters, add new body-part YAML modules, or plug in custom `ConstraintEvaluator` classes without touching core engine code.

---

## Quick Start

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -e ".[dev]"
```

### Validate via CLI

```bash
# Inspect built-in ruleset
anatomy-guard rules

# Validate pose files (pass / warn / fail)
anatomy-guard check tests/golden/upper_limb/pass/relaxed_wave.json
anatomy-guard check tests/golden/upper_limb/fail/raised_elbow_palm_forward_dislocation.json --json

# Validate all Layer 1 YAML rules against JSON Schema
anatomy-guard validate-spec

# Export a browser-ready 2D arm posture x palm/back lookup table (JSON)
anatomy-guard export-lut -r human_standard -o arm_lut.json --compact
anatomy-guard export-lut -r anime_stylized -o arm_lut_anime.json --compact
```

### Run as a Local MCP Server (for AI Agents)

```bash
pip install -e ".[mcp]"
anatomy-guard-mcp
# or: anatomy-guard mcp
```

Runs 100% offline over `stdio` ($0 hosting cost, zero data egress, no arbitrary file paths). See [Local MCP Server Guide](docs/mcp.md) for client config examples and the security model.

### Validate via Python API

```python
from anatomy_guard import load_ruleset, validate

ruleset = load_ruleset("human_standard")
pose = {
    "schema_version": "0.1.0",
    "joints": {
        "right_scapula": {"upward_rotation": 30.0},
        "right_shoulder": {"abduction": 90.0, "axial_rotation": -70.0},
        "right_elbow": {"flexion": 90.0},
        "right_forearm": {"pronation": -180.0},
    },
}

report = validate(pose, ruleset)
print(report.status, report.passed)       # fail False
print(report.violations[0].rule_id)       # hard_limit:right_forearm.pronation
print(report.suggested_pose)              # Suggested clamped joint angles
```

---

## Repository Layout (3-Layer Architecture)

```text
AnatomyGuard/
├── spec/                       # Layer 1: Language-agnostic specification & data
│   ├── schemas/                #   JSON Schema (ruleset, pose, report)
│   └── rules/                  #   Full-body modular YAML (`spine_neck`, `upper_limb`, `hand`, `lower_limb`)
├── src/anatomy_guard/          # Layer 2: Pure-logic Python engine + CLI
│   ├── evaluators/             #   Pluggable evaluators (`hard_limit`, `conditional_limit`, `kinematic_coupling`, `polygon_envelope`, `self_collision`)
│   ├── adapters/               #   Layer 3 adapters (`PoseAdapter` protocol + local `mcp_server.py`)
│   ├── engine.py               #   Pure `validate()` entry point
│   ├── loader.py               #   `extends` / `includes` / `overrides` ruleset resolver
│   └── cli.py                  #   `anatomy-guard` CLI
├── tests/
│   ├── golden/                 #   Language-agnostic Pass/Warn/Fail Golden Test datasets
│   └── python/                 #   Schema, Golden, extensibility, and CLI tests
├── docs/                       # Architecture & anatomical coordinate conventions
└── examples/                   # Ready-to-run customization examples
```

---

## Documentation

* [Anatomical Conventions & Coordinate Spec](docs/conventions.md)
* [Architecture & Extension Guide](docs/architecture.md)
* [Local MCP Server Guide](docs/mcp.md)
* [2D Arm Pose Lookup Table (LUT) Guide](docs/lut.md)
* [Contributing Guide](CONTRIBUTING.md)

## Running Tests

```bash
pytest
ruff check src tests examples
```

## License

Licensed under the [Apache License 2.0](LICENSE).
