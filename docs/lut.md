# 2D Arm Pose Lookup Table (LUT) Guide

For **browser apps, Live2D rigs, and 2D webcam trackers** (which cannot run Python directly and only observe 2D projected arm angles plus whether the palm or back of the hand faces the camera), AnatomyGuard provides a **zero-dependency JSON lookup table exporter**: `anatomy-guard export-lut`.

---

## 1. Export a Lookup Table

```bash
# Clinical human standard (~3.5 KB minified)
anatomy-guard export-lut -r human_standard -o arm_lut_human.json --compact

# Relaxed anime / VTuber profile
anatomy-guard export-lut -r anime_stylized -o arm_lut_anime.json --compact
```

Key options:
* `--bin-size 10` — Angular bin size in degrees (must divide 180; e.g., `5`, `10`, `15`).
* `--palm-threshold 0.5` — Minimum `|palm.x|` camera-facing component (`0.5` ≈ within 60° of facing straight at camera) to classify as `"palm"` or `"back"` instead of `"edge"`.
* `--min-projected-len 0.25` — Ignores heavily foreshortened segments pointing straight toward the camera.
* `--strict` — Use comfort ROM bounds instead of hard anatomical limits.
* `--no-collision` — Omit upper-limb torso/head capsule self-collision filtering.

---

## 2. Angle Convention (Side-Symmetric Front Camera)

The camera looks straight at the front of the character (`+X` looking toward `-X`, `+Y` up). Using the **mirrored outward axis** (`u_out > 0` always points *away* from the torso for both left and right arms):

```text
angle = atan2(u_out, -u_up)   // in degrees [-180, 180]
```

* `0°` = pointing straight **down**
* `+90°` = pointing **horizontally outward** (T-pose)
* `±180°` = pointing straight **up** (overhead)
* `-90°` = pointing **horizontally inward** across the torso

`hand_facing`:
* `"palm"` — palm normal faces camera (`palm.x >= palm_threshold`)
* `"back"` — back of hand faces camera (`palm.x <= -palm_threshold`)
* `"edge"` — thumb/pinky side faces camera (`|palm.x| < palm_threshold`)

`upper_facing` (optional — omit or use `"any"` for 3D full-rotation rigs, or scope for 2D/Live2D rigs):
* `"front"` — inner elbow (`fwd`) faces the camera (`fwd.x >= palm_threshold`)
* `"back"` — inner elbow faces away from the camera (`fwd.x <= -palm_threshold`)
* `"outer"` — inner elbow faces toward external rotation (`+axial_rotation`)
* `"inner"` — inner elbow faces toward internal rotation (`-axial_rotation`)

---

## 3. Sample Forbidden Zones & Out-of-Plane Swing (`palm_threshold = 0.5`)

At `upper_arm ≈ 90°` (upper arm raised horizontally outward) with the aligned high-resolution default grid (`flex=5°`, `abd=5°`, `rot=5°`, `elbow=5°`, `pron=15°`, always hitting range endpoints, `0°`, `±90°`, `±180°`, and conditional `axial_rotation` bounds):

| Profile | `back` (back of hand facing camera) | `palm` (palm facing camera) | Valid Cells (`palm / back / edge`) |
| :--- | :--- | :--- | :--- |
| `human_standard` | `[-180, 180]` (all angles reachable) | `[-180, -20], [10, 180]` (blocks `-20°..+10°`) | `1025 / 1078 / 1137` |
| `anime_stylized` | `[-180, 180]` | `[-180, -10], [0, 180]` (blocks `-10°..0°`; `0°..10°` requires large out-of-plane swing) | `1083 / 1104 / 1154` |

Each valid cell also records `min_out_of_plane_deg[facing][uBin][fBin]` — the minimum angle `asin(|upper_arm.x| / upper_len)` in degrees `[0, 90]` by which the upper arm must swing forward/backward out of the frontal plane to reach that 2D posture (`0.0` = achievable completely flat in the frontal plane).

> **Scope note**: The default 2D arm sweep samples `elbow.flexion >= 0°` (skipping hyperextension `[-10°, 0°)`) and keeps `shoulder.horizontal_adduction = 0°` (cross-chest swings are covered by `flexion` + negative `abduction`).

---

## 4. Browser / TypeScript Lookup ($O(1)$, Zero Dependencies)

A ready-to-drop-in ES module with `isArmPoseAllowed`, `getMinOutOfPlaneDeg`, `clampForearmDeg`, and `screenVectorToArmDeg` is included at [examples/cotolie_arm_lut.mjs](../examples/cotolie_arm_lut.mjs).

```ts
type HandFacing = "palm" | "back" | "edge";

interface ArmLut {
  bin_size_deg: number;
  allowed_forearm_ranges: Record<HandFacing, Record<string, [number, number][]>>;
  min_out_of_plane_deg: Record<HandFacing, Record<string, Record<string, number>>>;
}

export function isArmPoseAllowed(
  lut: ArmLut,
  upperArmDeg: number,
  forearmDeg: number,
  facing: HandFacing,
): boolean {
  const step = lut.bin_size_deg;
  const clamped = Math.max(-180, Math.min(180 - step, upperArmDeg));
  const uBin = Math.floor(clamped / step) * step;
  const ranges = lut.allowed_forearm_ranges[facing][String(uBin)];
  if (!ranges) return false;
  return ranges.some(([lo, hi]) => forearmDeg >= lo && forearmDeg <= hi);
}

export function getMinOutOfPlaneDeg(
  lut: ArmLut,
  upperArmDeg: number,
  forearmDeg: number,
  facing: HandFacing,
): number | null {
  const step = lut.bin_size_deg;
  const uBin = Math.floor(Math.max(-180, Math.min(180 - step, upperArmDeg)) / step) * step;
  const fBin = Math.floor(Math.max(-180, Math.min(180 - step, forearmDeg)) / step) * step;
  return lut.min_out_of_plane_deg[facing][String(uBin)]?.[String(fBin)] ?? null;
}
```
