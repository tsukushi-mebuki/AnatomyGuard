# Anatomical Conventions & Coordinate Specification

AnatomyGuard's Layer 1 rules are **tool-agnostic** and **coordinate-system-independent**.
Rather than binding rules to engine-specific Euler XYZ axes (which differ across Blender, Unity, Live2D, and OpenPose), all rules and poses are expressed in **anatomical motion axes** measured in **degrees (`deg`)**.

Layer 3 adapters are responsible for converting between a specific tool's bone/parameter space and this canonical representation.

---

## 1. Neutral Reference Pose (`0°`)

All angles are `0.0°` in the following neutral reference pose:

* **Torso / Spine**: Upright, facing forward.
* **Scapula**: Relaxed, resting neutrally on the ribcage.
* **Shoulder**: Upper arm hanging straight down along the side of the torso.
* **Elbow**: Fully extended (`0°`).
* **Forearm**: **Neutral mid-position (thumb pointing forward)** — *not* fully supinated.
  * This choice ensures symmetric pronation (`+`) and supination (`-`) ranges around `0°` (`-90°` to `+90°`), matching standard rigging and animation workflows.
* **Wrist**: Straight continuation of the forearm.

---

## 2. Bilateral Naming Convention

Symmetric joints are defined once in YAML with `bilateral: true` (e.g., `shoulder`) and expanded by the loader into:

* `left_<joint>` (e.g., `left_shoulder`, `left_elbow`)
* `right_<joint>` (e.g., `right_shoulder`, `right_elbow`)

Sign conventions are **anatomically mirrored** so that the same numerical range applies identically to both left and right sides (e.g., `+90°` `abduction` always lifts the arm away from the torso on both left and right).

---

## 3. Upper Limb Axis Definitions (MVP)

| Joint | Axis | Positive (`+`) | Negative (`-`) | Hard Limit (`deg`) | Comfort Limit (`deg`) |
| :--- | :--- | :--- | :--- | :---: | :---: |
| `scapula` | `elevation` | Elevation (shrug up) | Depression (drop down) | `[-10, 45]` | `[-5, 30]` |
| `scapula` | `protraction` | Protraction (forward) | Retraction (backward) | `[-20, 30]` | `[-15, 25]` |
| `scapula` | `upward_rotation` | Upward rotation | Downward rotation | `[-5, 60]` | `[0, 50]` |
| `shoulder` | `flexion` | Flexion (arm forward/up) | Extension (arm backward) | `[-60, 180]` | `[-45, 165]` |
| `shoulder` | `abduction` | Abduction (away from torso) | Adduction (across torso) | `[-45, 180]` | `[-30, 165]` |
| `shoulder` | `axial_rotation` | External rotation | Internal rotation | `[-90, 90]` | `[-70, 80]` |
| `elbow` | `flexion` | Flexion (bend) | Hyperextension | `[-10, 145]` | `[0, 135]` |
| `elbow` | `varus_valgus` | Valgus (locked) | Varus (locked) | `[-5, 5]` | `[0, 0]` |
| `elbow` | `axial_rotation` | External twist (locked) | Internal twist (locked) | `[0, 0]` | — |
| `forearm` | `pronation` | Pronation (palm inward/down) | Supination (palm outward/up) | `[-90, 90]` | `[-80, 80]` |
| `wrist` | `flexion` | Palmar flexion (palm in) | Dorsiflexion (hand back) | `[-75, 85]` | `[-65, 75]` |
| `wrist` | `radial_deviation` | Radial (thumb side) | Ulnar (pinky side) | `[-45, 25]` | `[-35, 20]` |
| `wrist` | `axial_rotation` | External twist (locked) | Internal twist (locked) | `[-5, 5]` | `[0, 0]` |

---

## 4. Severity Semantics

* **`pass`**: All provided joint axes are within both hard and comfort ranges, and all dynamic constraints hold.
* **`warn`**: No hard limits or `error`-severity constraints are broken, but one or more axes exceed the `comfort` range (or trigger a `warning`-severity constraint). `passed` remains `true`.
* **`fail`**: One or more `hard` limits or `error`-severity constraints are violated (anatomically impossible / dislocated pose). `passed` is `false`.
