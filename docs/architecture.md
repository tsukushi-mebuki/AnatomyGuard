# Architecture & Extension Guide

AnatomyGuard follows a strict **3-Layer Separation** so that anatomical knowledge (Layer 1), deterministic validation logic (Layer 2), and host-tool integrations (Layer 3) evolve independently.

```text
+-----------------------------------------------------------------------+
| Layer 1: Specification & Data (spec/) — Language-Agnostic             |
|   spec/schemas/{ruleset,pose,report}.schema.json                      |
|   spec/rules/human_standard.yaml + modules/*.yaml                     |
+-----------------------------------+-----------------------------------+
                                    |
                                    v
+-----------------------------------------------------------------------+
| Layer 2: Core Validation Engine (src/anatomy_guard/) — Pure Logic     |
|   loader.py  -> resolves `extends`, `includes`, and `overrides`       |
|   engine.py  -> pure function `validate(pose, ruleset, registry=...)` |
|   evaluators -> pluggable `ConstraintEvaluator` registry              |
+-----------------------------------+-----------------------------------+
                                    |
                                    v
+-----------------------------------------------------------------------+
| Layer 3: Ecosystem Adapters (src/anatomy_guard/adapters/ or external) |
|   PoseAdapter[RawPoseT] -> Blender, ComfyUI, Live2D, MCP Server, CLI  |
+-----------------------------------------------------------------------+
```

---

## 4 Built-In Extension Points

AnatomyGuard is intentionally structured so contributors and downstream users rarely need to fork or modify core code.

### 1. Fork & Tune Rules via YAML (`extends` + `overrides`)
Need looser elbows for an anime character or disabled scapular rhythm for a simplified rig? Create a standalone YAML file without copying base rules:

```yaml
schema_version: "0.1.0"
id: "my_character_profile"
extends: "human_standard"
overrides:
  joints:
    elbow:
      axes:
        flexion:
          hard_min: -20.0
  constraints:
    scapulohumeral_rhythm_abduction:
      enabled: false
```

See [examples/custom_ruleset_override.yaml](../examples/custom_ruleset_override.yaml).

### 2. Add New Body-Part Modules (`spec/rules/modules/`)
Body segments are split into independent YAML modules (`spine_neck.yaml`, `upper_limb.yaml`, `hand.yaml`, `lower_limb.yaml`) merged into `human_standard.yaml` via `includes`. Additional specialized modules (e.g., facial or character-specific layers) can be authored in isolation and included the same way.

### 3. Plug In Custom Constraint Evaluators (`EvaluatorRegistry`)
Every dynamic constraint type is handled by a stateless class implementing `ConstraintEvaluator` (`src/anatomy_guard/evaluators/base.py`).

* `ConstraintSpec` allows extra YAML fields (`extra="allow"`), so custom rule types can declare arbitrary parameters right inside YAML.
* `EvaluatorRegistry.with_evaluator(...)` is non-mutating: registering a custom evaluator creates a new registry without affecting global state.
* Built-in evaluators never use `eval()` or arbitrary expressions, keeping the specification safe and portable to a future Rust / PyO3 / WASM core.

See [examples/custom_evaluator.py](../examples/custom_evaluator.py).

### 4. Build a Layer 3 Tool Adapter (`PoseAdapter` & Built-In MCP Server)
Implement `anatomy_guard.adapters.PoseAdapter` to map between a host tool's bone/parameter space and AnatomyGuard's canonical anatomical axes (defined in [conventions.md](conventions.md)). Adapters can live in separate packages (e.g., `anatomy-guard-blender`, `anatomy-guard-comfyui`, `anatomy-guard-live2d`) depending only on `anatomy-guard`.

The first built-in Layer 3 adapter is the sandboxed local MCP server (`src/anatomy_guard/adapters/mcp_server.py`), separating transport-agnostic logic (`MCPAnatomyService`) from `FastMCP` bindings. See [mcp.md](mcp.md).

---

## Golden Testing & Self-Correction Invariant

`tests/golden/` stores language-agnostic JSON test cases grouped by body segment and expected outcome (`pass/`, `warn/`, `fail/`).

* Dropping a new `.json` file into `tests/golden/` automatically registers it in `pytest` (both schema validation and behavior verification).
* For every `fail` case, `test_golden.py` also verifies the **self-correction invariant**: feeding `report.suggested_pose` back into `validate()` must pass.
