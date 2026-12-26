# Contributing to AnatomyGuard

Thank you for your interest in improving AnatomyGuard! Because anatomical edge cases vary widely across art styles, rigs, and AI generators, community contributions of new rules, Golden Test poses, evaluators, and adapters are the core strength of this project.

## Ways to Contribute

1. **Report or Submit Edge-Case Poses (Golden Tests)**
   * Found a "dislocated" AI pose that passed validation, or a natural pose that falsely failed?
   * Add a JSON file under `tests/golden/<module>/<pass|warn|fail>/` following `spec/schemas/pose.schema.json`.
   * Run `pytest` — new Golden Test files are discovered automatically.

2. **Refine or Add Anatomical Rules (`spec/rules/`)**
   * Follow the axis & sign conventions in [docs/conventions.md](docs/conventions.md).
   * Always provide a clear `rationale` explaining *why* the constraint exists anatomically (this text is surfaced directly to users and LLM agents).
   * Keep rules declarative (no code strings or `eval`-style expressions) so they remain portable to Rust/WASM.
   * Run `anatomy-guard validate-spec` to verify JSON Schema conformance.

3. **Add a New Constraint Evaluator (`src/anatomy_guard/evaluators/`)**
   * Implement the `ConstraintEvaluator` protocol as a stateless, pure class (1 file per constraint type).
   * Update `spec/schemas/ruleset.schema.json` if adding a built-in constraint type.
   * Add unit tests in `tests/python/` and Golden Test cases in `tests/golden/`.

4. **Build a Layer 3 Adapter**
   * Implement `PoseAdapter` (`src/anatomy_guard/adapters/base.py`) for Blender, ComfyUI, Live2D, VRM, or MCP servers.

## Development Setup

```bash
python -m venv .venv
pip install -e ".[dev]"
pytest
ruff check src tests examples
anatomy-guard validate-spec
```

## Versioning Policy

* `spec/schemas/` and `spec/rules/` follow **SemVer** (`schema_version`).
* Breaking changes to axis names, sign conventions, or schema fields require a version bump and migration notes.
