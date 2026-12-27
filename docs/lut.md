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

---

## 3. Sample Forbidden Zones (`palm_threshold = 0.5`)

At `upper_arm ≈ 90°` (upper arm raised horizontally outward):

| Profile | `back` (back of hand facing camera) | `palm` (palm facing camera) |
| :--- | :--- | :--- |
| `human_standard` | `[-180, 180]` (all angles reachable) | `[-180, -30], [20, 180]` (**blocks `-30°..+20°` hanging straight down**) |
| `anime_stylized` | `[-180, 180]` | `[-180, -10], [10, 180]` (**still blocks `-10°..+10°` dislocated palm**) |

---

## 4. Browser / TypeScript Lookup ($O(1)$, Zero Dependencies)

```ts
type HandFacing = "palm" | "back" | "edge";

interface ArmLut {
  bin_size_deg: number;
  allowed_forearm_ranges: Record<HandFacing, Record<string, [number, number][]>>;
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
```
