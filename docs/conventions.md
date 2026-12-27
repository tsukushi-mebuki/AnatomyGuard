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

### 2.1. 3D Thorax Frame (FK, Self-Collision & 2D LUT)

Spatial evaluators (`self_collision.py`) and the 2D arm LUT exporter (`lut_exporter.py`) use a right-handed thorax-centered coordinate frame (meters):

* **`+X`**: Anterior (forward, toward a front-facing camera)
* **`+Y`**: Superior (up)
* **`+Z`**: Lateral right (mirrored across `Z` for the left arm)
* **Neutral hand frame (`0°`)**: Thumb points forward (`+X`), right palm normal faces medially (`-Z`), left palm normal faces medially (`+Z`).
* **Parameterization note on `dof: 3`**: `scapula` and `shoulder` declare `dof: 3` (their anatomical degrees of freedom) while offering 4 unlocked convenience axes (`elevation / protraction / upward_rotation / posterior_tilt` and `flexion / abduction / horizontal_adduction / axial_rotation`) for compatibility with diverse rigging conventions.

---

## 3. Upper Limb Axis Definitions (Clinical Reference Grade)

Calibrated against **JOA 2022**, **ISB 2005 (Wu et al.)**, and 3D scapular/wrist biomechanics (see [references/upper_limb_biomechanics.md](references/upper_limb_biomechanics.md)).

| Joint | Axis | Positive (`+`) | Negative (`-`) | Hard Limit (`deg`) | Comfort Limit (`deg`) |
| :--- | :--- | :--- | :--- | :---: | :---: |
| `scapula` | `elevation` | Elevation (shrug up) | Depression (drop down) | `[-10, 40]` | `[-10, 20]` |
| `scapula` | `protraction` | Protraction (forward) | Retraction (backward) | `[-25, 30]` | `[-15, 25]` |
| `scapula` | `upward_rotation` | Upward rotation | Downward rotation | `[-5, 60]` | `[0, 50]` |
| `scapula` | `posterior_tilt` | Posterior tilt | Anterior tilt | `[-15, 35]` | `[-10, 25]` |
| `shoulder` | `flexion` | Flexion (arm forward/up) | Extension (arm backward) | `[-55, 180]` | `[-50, 170]` |
| `shoulder` | `abduction` | Abduction (away from torso) | Adduction (across torso) | `[-45, 180]` | `[-30, 170]` |
| `shoulder` | `horizontal_adduction` | Horizontal adduction (across chest) | Horizontal abduction (behind) | `[-40, 135]` | `[-30, 130]` |
| `shoulder` | `axial_rotation` | External rotation | Internal rotation | `[-90, 95]` | `[-80, 85]` |
| `elbow` | `flexion` | Flexion (bend) | Hyperextension | `[-10, 145]` | `[-5, 135]` |
| `elbow` | `varus_valgus` | Valgus (locked) | Varus (locked) | `[-5, 5]` | `[0, 0]` |
| `elbow` | `axial_rotation` | External twist (locked) | Internal twist (locked) | `[0, 0]` | — |
| `forearm` | `pronation` | Pronation (palm inward/down) | Supination (palm outward/up) | `[-90, 90]` | `[-80, 80]` |
| `wrist` | `flexion` | Palmar flexion (palm in) | Dorsiflexion (hand back) | `[-75, 90]` | `[-70, 85]` |
| `wrist` | `radial_deviation` | Radial (thumb side) | Ulnar (pinky side) | `[-55, 25]` | `[-45, 20]` |
| `wrist` | `axial_rotation` | External twist (locked) | Internal twist (locked) | `[-5, 5]` | `[0, 0]` |

---

## 4. Hand & Finger Axis Definitions (`modules/hand.yaml`)

All 15 hand joints are `bilateral: true` (expanding to `left_*` / `right_*`). Neutral (`0°`) corresponds to an open flat hand with fingers aligned straight forward.

| Joint(s) | Axis | Positive (`+`) | Negative (`-`) | Hard Limit (`deg`) | Comfort Limit (`deg`) |
| :--- | :--- | :--- | :--- | :---: | :---: |
| `thumb_cmc` | `palmar_abduction` | Away perpendicular to palm | Against palm | `[-15, 90]` | `[-10, 80]` |
| `thumb_cmc` | `radial_abduction` | Outward in palm plane | Inward | `[-15, 60]` | `[-10, 50]` |
| `thumb_cmc` | `opposition` | Across palm toward digits | Retroposition | `[-15, 70]` | `[0, 60]` |
| `thumb_mcp` | `flexion` | Flexion | Extension | `[-15, 65]` | `[-10, 60]` |
| `thumb_ip` | `flexion` | Flexion | Hyperextension | `[-20, 85]` | `[-10, 80]` |
| `{index,middle,ring,little}_mcp` | `flexion` | Flexion (curl) | Hyperextension | `[-45, 95]` | `[-30, 90]` |
| `{index,little}_mcp` | `abduction` | Splay away from middle | Squeeze inward | `[-15, 30]` | `[-10, 25]` |
| `middle_mcp` | `abduction` | Radial deviation | Ulnar deviation | `[-20, 20]` | `[-15, 15]` |
| `ring_mcp` | `abduction` | Splay away from middle | Squeeze inward | `[-15, 22]` | `[-10, 18]` |
| `{index,middle,ring,little}_pip` | `flexion` | Flexion | Hyperextension | `[-5, 110]` | `[0, 100]` |
| `{index,middle,ring,little}_dip` | `flexion` | Flexion | Hyperextension | `[-15, 85]` | `[-10, 80]` |
| `*_pip`, `*_dip`, `thumb_ip` | `abduction` | Lateral bend (locked) | Lateral bend (locked) | `[-3, 3]` | `[0, 0]` |

---

## 5. Spine, Pelvis & Neck Axis Definitions (`modules/spine_neck.yaml`)

All 4 spinal/pelvic joints are midline (`bilateral: false`). Positive `axial_rotation` and `lateral_bending` correspond to turning/tilting toward the anatomical **right**.

| Joint | Axis | Positive (`+`) | Negative (`-`) | Hard Limit (`deg`) | Comfort Limit (`deg`) |
| :--- | :--- | :--- | :--- | :---: | :---: |
| `pelvis` | `anterior_tilt` | Anterior tilt | Posterior tilt | `[-25, 35]` | `[-15, 25]` |
| `pelvis` | `lateral_tilt` | Right drop | Left drop | `[-25, 25]` | `[-15, 15]` |
| `pelvis` | `axial_rotation` | Right rotation | Left rotation | `[-45, 45]` | `[-30, 30]` |
| `lumbar_spine` | `flexion` | Forward flexion | Extension | `[-30, 45]` | `[-20, 35]` |
| `lumbar_spine` | `lateral_bending` | Right bending | Left bending | `[-30, 30]` | `[-20, 20]` |
| `lumbar_spine` | `axial_rotation` | Right rotation | Left rotation | `[-15, 15]` | `[-10, 10]` |
| `thoracic_spine` | `flexion` | Forward flexion | Extension | `[-25, 40]` | `[-15, 30]` |
| `thoracic_spine` | `lateral_bending` | Right bending | Left bending | `[-30, 30]` | `[-20, 20]` |
| `thoracic_spine` | `axial_rotation` | Right rotation | Left rotation | `[-40, 40]` | `[-35, 35]` |
| `neck` | `flexion` | Forward flexion | Extension | `[-55, 65]` | `[-50, 60]` |
| `neck` | `lateral_bending` | Right bending | Left bending | `[-50, 50]` | `[-45, 45]` |
| `neck` | `axial_rotation` | Right rotation | Left rotation | `[-80, 80]` | `[-60, 60]` |

---

## 6. Lower Limb Axis Definitions (`modules/lower_limb.yaml`)

All 4 lower-limb joints are `bilateral: true` (expanding to `left_*` / `right_*`). Ankle terminology strictly follows the JOA 2022 revision (`dorsiflexion`/`plantarflexion`, `inversion`/`eversion`).

| Joint | Axis | Positive (`+`) | Negative (`-`) | Hard Limit (`deg`) | Comfort Limit (`deg`) |
| :--- | :--- | :--- | :--- | :---: | :---: |
| `hip` | `flexion` | Flexion (thigh forward/up) | Extension (thigh backward) | `[-25, 135]` | `[-15, 125]` |
| `hip` | `abduction` | Abduction (outward) | Adduction (inward) | `[-25, 60]` | `[-20, 45]` |
| `hip` | `axial_rotation` | External rotation | Internal rotation | `[-50, 55]` | `[-45, 45]` |
| `knee` | `flexion` | Flexion (bend back) | Hyperextension | `[-5, 150]` | `[0, 135]` |
| `knee` | `axial_rotation` | Tibial external rotation | Tibial internal rotation | `[-20, 35]` | `[-15, 25]` |
| `knee` | `varus_valgus` | Valgus (locked) | Varus (locked) | `[-5, 5]` | `[0, 0]` |
| `ankle` | `dorsiflexion` | Dorsiflexion (toes up) | Plantarflexion (toes down) | `[-60, 30]` | `[-45, 20]` |
| `ankle` | `inversion` | Inversion (sole inward) | Eversion (sole outward) | `[-25, 35]` | `[-20, 30]` |
| `ankle` | `axial_rotation` | External twist (locked) | Internal twist (locked) | `[-8, 8]` | `[-5, 5]` |
| `toes` | `extension` | Extension (push-off up) | Flexion (curl down) | `[-40, 70]` | `[-30, 60]` |

---

## 7. Severity Semantics

* **`pass`**: All provided joint axes are within both hard and comfort ranges, and all dynamic constraints hold.
* **`warn`**: No hard limits or `error`-severity constraints are broken, but one or more axes exceed the `comfort` range (or trigger a `warning`-severity constraint). `passed` remains `true`.
* **`fail`**: One or more `hard` limits or `error`-severity constraints are violated (anatomically impossible / dislocated pose). `passed` is `false`.
