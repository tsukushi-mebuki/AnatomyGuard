"""Precomputed 2D arm pose lookup table (LUT) exporter for browsers and 2D/Live2D apps.

Sweeps anatomically valid 3D upper-limb poses (choosing optimal unobserved scapular
angles automatically) and projects them onto a front-facing orthographic 2D plane:
- `upper_arm_angle_deg`: 0 = straight down, +90 = horizontal outward, ±180 = straight up,
  negative = angled inward across torso.
- `forearm_angle_deg`: same convention measured from the elbow.
- `hand_facing`: "palm" (palm toward camera), "back" (back of hand toward camera),
  or "edge" (thumb/pinky side toward camera).

The emitted JSON has zero runtime dependencies and supports O(1) lookups in JS/TS.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from anatomy_guard.evaluators.conditional_limit import _interpolate_bounds
from anatomy_guard.evaluators.self_collision import (
    CapsuleObstacle,
    _check_collisions,
    compute_upper_limb_frame,
)
from anatomy_guard.models import RuleSet

_UPPER_LIMB_JOINTS = frozenset({"scapula", "shoulder", "elbow", "forearm"})


@dataclass(frozen=True)
class _AxisBounds:
    low: float
    high: float


@dataclass(frozen=True)
class _CollisionSpec:
    shoulder_origin: tuple[float, float, float]
    upper_len: float
    upper_rad: float
    forearm_len: float
    forearm_rad: float
    obstacles: list[CapsuleObstacle]
    margin: float


_DEFAULT_ANCHORS = (-180.0, -90.0, 0.0, 90.0, 180.0)


def _aligned_grid(
    start: float,
    stop: float,
    step: float,
    anchors: tuple[float, ...] = _DEFAULT_ANCHORS,
) -> list[float]:
    """Build a sorted grid containing endpoints, key anchors (0, +/-90, +/-180), and step ticks."""
    points: set[float] = {round(start, 4), round(stop, 4)}
    for anchor in anchors:
        if start - 1e-9 <= anchor <= stop + 1e-9:
            points.add(round(anchor, 4))

    first_k = math.ceil((start - 1e-9) / step)
    last_k = math.floor((stop + 1e-9) / step)
    for k in range(first_k, last_k + 1):
        val = k * step
        if start - 1e-9 <= val <= stop + 1e-9:
            points.add(round(val, 4))
    return sorted(points)


def _axis_bounds(ruleset: RuleSet, joint: str, axis: str, strict: bool) -> _AxisBounds:
    jdef = ruleset.joints.get(joint)
    if jdef is None or axis not in jdef.axes:
        return _AxisBounds(-180.0, 180.0)
    lim = jdef.axes[axis]
    if strict and lim.comfort_min is not None and lim.comfort_max is not None:
        return _AxisBounds(lim.comfort_min, lim.comfort_max)
    return _AxisBounds(lim.hard_min, lim.hard_max)


def _bin_angle(angle_deg: float, bin_size_deg: int) -> int:
    # Wrap +180 into the top bin [180 - bin_size, 180]
    if angle_deg >= 180.0:
        return 180 - bin_size_deg
    if angle_deg < -180.0:
        return -180
    return int(math.floor(angle_deg / bin_size_deg) * bin_size_deg)


def _merge_bins_to_intervals(bins: set[int], bin_size_deg: int) -> list[list[int]]:
    if not bins:
        return []
    ordered = sorted(bins)
    intervals: list[list[int]] = []
    start = ordered[0]
    end = start + bin_size_deg
    for b in ordered[1:]:
        if b == end:
            end = b + bin_size_deg
        else:
            intervals.append([start, end])
            start = b
            end = b + bin_size_deg
    intervals.append([start, end])
    return intervals


def _project_2d_angle_deg(dx: float, dy: float, dz: float, side_sign: float) -> tuple[float, float]:
    """Return (angle_deg, projected_length) in the side-mirrored front camera plane."""
    u_out = side_sign * dz
    u_up = dy
    length = math.hypot(u_out, u_up)
    angle = math.degrees(math.atan2(u_out, -u_up))
    return angle, length


def _classify_facing(palm_x: float, palm_threshold: float) -> str:
    if palm_x >= palm_threshold:
        return "palm"
    if palm_x <= -palm_threshold:
        return "back"
    return "edge"


_UPPER_FACINGS = ("front", "outer", "inner", "back")
_HAND_FACINGS = ("palm", "back", "edge")


def _classify_upper_facing(
    fwd: tuple[float, float, float],
    u_out_dir: float,
    u_up_dir: float,
    threshold: float,
) -> str:
    """Classify which way the inner elbow (`fwd`) faces: front, back, outer, or inner."""
    if fwd[0] >= threshold:
        return "front"
    if fwd[0] <= -threshold:
        return "back"
    # Project onto 2D external-rotation axis (-u_up, u_out) in (outward, up) plane.
    # Positive = external rotation ("outer"), negative = internal rotation ("inner").
    ext_comp = (-u_up_dir) * fwd[2] + u_out_dir * fwd[1]
    return "outer" if ext_comp >= 0.0 else "inner"


def _extract_collision_spec(ruleset: RuleSet, strict: bool) -> _CollisionSpec | None:
    for c in ruleset.constraints:
        if not c.enabled or c.type != "self_collision":
            continue
        if c.severity == "warning" and not strict:
            continue
        params = c.extra_params()
        origin = params["shoulder_origin"]
        obstacles = [
            CapsuleObstacle(
                name=str(obs["name"]),
                p0=(float(obs["p0"][0]), float(obs["p0"][1]), float(obs["p0"][2])),
                p1=(float(obs["p1"][0]), float(obs["p1"][1]), float(obs["p1"][2])),
                radius=float(obs["radius"]),
            )
            for obs in params["obstacles"]
        ]
        return _CollisionSpec(
            shoulder_origin=(float(origin[0]), float(origin[1]), float(origin[2])),
            upper_len=float(params["segments"]["upper_arm"]["length"]),
            upper_rad=float(params["segments"]["upper_arm"]["radius"]),
            forearm_len=float(params["segments"]["forearm"]["length"]),
            forearm_rad=float(params["segments"]["forearm"]["radius"]),
            obstacles=obstacles,
            margin=float(params.get("clearance_margin", 0.0)),
        )
    return None


def _resolve_optimal_scapula(
    *,
    s_flex: float,
    s_abd: float,
    up_bounds: _AxisBounds,
    tilt_bounds: _AxisBounds,
    ratio_rules: list[dict[str, Any]],
    tilt_cond_rules: list[dict[str, Any]],
) -> tuple[float, float] | None:
    """Choose the best valid (upward_rotation, posterior_tilt) for unobserved scapula."""
    up_lo, up_hi = up_bounds.low, up_bounds.high
    tilt_lo, tilt_hi = tilt_bounds.low, tilt_bounds.high
    vals = {"shoulder.flexion": s_flex, "shoulder.abduction": s_abd}

    for params in ratio_rules:
        if params["follower"]["joint"] != "scapula":
            continue
        dkey = f"{params['driver']['joint']}.{params['driver']['axis']}"
        if dkey not in vals:
            continue
        driver_val = vals[dkey]
        active_above = params.get("active_above")
        if active_above is not None and driver_val <= float(active_above):
            continue
        expected = (driver_val - float(params.get("offset", 0.0))) * float(params["ratio"])
        tol = float(params["tolerance"])
        enforce = str(params.get("enforce", "both"))
        eff_lo = -math.inf if enforce == "max_only" else expected - tol
        eff_hi = math.inf if enforce == "min_only" else expected + tol
        if params["follower"]["axis"] == "upward_rotation":
            up_lo = max(up_lo, eff_lo)
            up_hi = min(up_hi, eff_hi)
        elif params["follower"]["axis"] == "posterior_tilt":
            tilt_lo = max(tilt_lo, eff_lo)
            tilt_hi = min(tilt_hi, eff_hi)

    for params in tilt_cond_rules:
        dkey = f"{params['driver']['joint']}.{params['driver']['axis']}"
        if dkey not in vals:
            continue
        driver_val = vals[dkey]
        when_range = params.get("when_driver_range")
        if when_range is not None and not (
            float(when_range[0]) <= driver_val <= float(when_range[1])
        ):
            continue
        dyn_min, dyn_max = _interpolate_bounds(driver_val, params["breakpoints"])
        tilt_lo = max(tilt_lo, dyn_min)
        tilt_hi = min(tilt_hi, dyn_max)

    if up_lo > up_hi + 1e-6 or tilt_lo > tilt_hi + 1e-6:
        return None
    return ((up_lo + up_hi) * 0.5, (tilt_lo + tilt_hi) * 0.5)


def export_2d_arm_lut(
    ruleset: RuleSet,
    *,
    bin_size_deg: int = 10,
    flexion_step_deg: float = 5.0,
    abduction_step_deg: float = 5.0,
    axial_rotation_step_deg: float = 5.0,
    elbow_step_deg: float = 5.0,
    pronation_step_deg: float = 15.0,
    palm_threshold: float = 0.5,
    min_projected_len: float = 0.25,
    strict: bool = False,
    include_collision: bool = True,
) -> dict[str, Any]:
    """Sweep valid 3D upper-limb poses and export a browser-ready 2D lookup table dict."""
    if bin_size_deg <= 0 or 180 % bin_size_deg != 0:
        raise ValueError("bin_size_deg must be a positive divisor of 180 (e.g., 5, 10, 15, 20).")
    if not (0.0 < palm_threshold < 1.0):
        raise ValueError("palm_threshold must lie strictly between 0.0 and 1.0.")
    if not (0.0 <= min_projected_len < 1.0):
        raise ValueError("min_projected_len must lie in [0.0, 1.0).")

    scap_up_b = _axis_bounds(ruleset, "scapula", "upward_rotation", strict)
    scap_tilt_b = _axis_bounds(ruleset, "scapula", "posterior_tilt", strict)
    s_flex_b = _axis_bounds(ruleset, "shoulder", "flexion", strict)
    s_abd_b = _axis_bounds(ruleset, "shoulder", "abduction", strict)
    s_rot_b = _axis_bounds(ruleset, "shoulder", "axial_rotation", strict)
    e_flex_b = _axis_bounds(ruleset, "elbow", "flexion", strict)
    f_pro_b = _axis_bounds(ruleset, "forearm", "pronation", strict)

    # Filter enabled constraints affecting the upper limb (ignoring warning-only unless strict)
    scap_ratio_rules: list[dict[str, Any]] = []
    scap_tilt_cond_rules: list[dict[str, Any]] = []
    cond_rules: list[dict[str, Any]] = []
    wsum_rules: list[dict[str, Any]] = []

    for c in ruleset.constraints:
        if not c.enabled or (c.severity == "warning" and not strict):
            continue
        params = c.extra_params()
        if c.type == "kinematic_coupling" and params.get("mode") == "ratio":
            if (
                params["driver"]["joint"] in _UPPER_LIMB_JOINTS
                and params["follower"]["joint"] in _UPPER_LIMB_JOINTS
            ):
                if params["follower"]["joint"] == "scapula":
                    scap_ratio_rules.append(params)
                else:
                    cond_rules.append(params)
        elif c.type == "conditional_limit":
            if (
                params["driver"]["joint"] in _UPPER_LIMB_JOINTS
                and params["target"]["joint"] in _UPPER_LIMB_JOINTS
            ):
                if (
                    params["target"]["joint"] == "scapula"
                    and params["target"]["axis"] == "posterior_tilt"
                ):
                    scap_tilt_cond_rules.append(params)
                else:
                    cond_rules.append(params)
        elif c.type == "kinematic_coupling" and params.get("mode") == "weighted_sum":
            terms = params.get("terms", [])
            if all(t["joint"] in _UPPER_LIMB_JOINTS for t in terms):
                wsum_rules.append(params)

    collision_spec = _extract_collision_spec(ruleset, strict) if include_collision else None

    # Precompute shoulder conditional rules vs elbow/forearm conditional rules for fast pruning
    shoulder_cond_rules = [
        p
        for p in cond_rules
        if p.get("target", {}).get("joint") == "shoulder"
    ]
    forearm_cond_rules = [
        p
        for p in cond_rules
        if p.get("target", {}).get("joint") == "forearm"
    ]

    flex_grid = _aligned_grid(s_flex_b.low, s_flex_b.high, flexion_step_deg)
    abd_grid = _aligned_grid(s_abd_b.low, s_abd_b.high, abduction_step_deg)
    rot_grid = _aligned_grid(s_rot_b.low, s_rot_b.high, axial_rotation_step_deg)
    elbow_grid = _aligned_grid(max(0.0, e_flex_b.low), e_flex_b.high, elbow_step_deg)
    pron_grid = _aligned_grid(f_pro_b.low, f_pro_b.high, pronation_step_deg)

    # Collect valid forearm bins and minimum upper-arm out-of-plane swing angle (deg)
    bins_by_facing: dict[str, dict[int, set[int]]] = {f: {} for f in _HAND_FACINGS}
    min_oop_by_facing: dict[str, dict[int, dict[int, float]]] = {f: {} for f in _HAND_FACINGS}
    bins_by_upper: dict[str, dict[str, dict[int, set[int]]]] = {
        uf: {hf: {} for hf in _HAND_FACINGS} for uf in _UPPER_FACINGS
    }
    min_oop_by_upper: dict[str, dict[str, dict[int, dict[int, float]]]] = {
        uf: {hf: {} for hf in _HAND_FACINGS} for uf in _UPPER_FACINGS
    }

    origin = collision_spec.shoulder_origin if collision_spec else (0.0, 0.42, 0.19)
    u_len = collision_spec.upper_len if collision_spec else 0.30
    f_len = collision_spec.forearm_len if collision_spec else 0.26

    pose_candidates = 0
    valid_arm_poses = 0
    valid_full_samples = 0

    for s_flex in flex_grid:
        for s_abd in abd_grid:
            scap_opt = _resolve_optimal_scapula(
                s_flex=s_flex,
                s_abd=s_abd,
                up_bounds=scap_up_b,
                tilt_bounds=scap_tilt_b,
                ratio_rules=scap_ratio_rules,
                tilt_cond_rules=scap_tilt_cond_rules,
            )
            if scap_opt is None:
                continue

            # Precompute tightest shoulder axial rotation bounds for this (flex, abd)
            rot_lo, rot_hi = s_rot_b.low, s_rot_b.high
            for p in shoulder_cond_rules:
                d_joint, d_axis = p["driver"]["joint"], p["driver"]["axis"]
                if d_joint != "shoulder":
                    continue
                dval = s_flex if d_axis == "flexion" else (s_abd if d_axis == "abduction" else None)
                if dval is None:
                    continue
                when_range = p.get("when_driver_range")
                if when_range is not None and not (
                    float(when_range[0]) <= dval <= float(when_range[1])
                ):
                    continue
                dyn_min, dyn_max = _interpolate_bounds(dval, p["breakpoints"])
                rot_lo = max(rot_lo, dyn_min)
                rot_hi = min(rot_hi, dyn_max)
            if rot_lo > rot_hi + 1e-6:
                continue

            # Quick upper-arm projection check (independent of axial rotation / elbow / pronation)
            p_sh0, p_el0, _, _, _ = compute_upper_limb_frame(
                side_sign=1.0,
                shoulder_origin=origin,
                upper_len=u_len,
                forearm_len=f_len,
                shoulder_flexion=s_flex,
                shoulder_abduction=s_abd,
                shoulder_horizontal_adduction=0.0,
                shoulder_axial_rotation=0.0,
                elbow_flexion=0.0,
            )
            u_dx = p_el0[0] - p_sh0[0]
            u_dy = p_el0[1] - p_sh0[1]
            u_dz = p_el0[2] - p_sh0[2]
            u_angle, u_proj = _project_2d_angle_deg(u_dx, u_dy, u_dz, side_sign=1.0)
            if u_proj < u_len * min_projected_len:
                continue
            u_out_dir = u_dz / u_proj
            u_up_dir = u_dy / u_proj
            u_bin = _bin_angle(u_angle, bin_size_deg)
            out_of_plane_deg = math.degrees(math.asin(min(1.0, abs(u_dx) / u_len)))

            # Skip entire (flex, abd) slice if upper arm already collides with torso/head
            if collision_spec is not None and _check_collisions(
                p_shoulder=p_sh0,
                p_elbow=p_el0,
                p_wrist=p_el0,
                upper_radius=collision_spec.upper_rad,
                forearm_radius=collision_spec.forearm_rad,
                obstacles=collision_spec.obstacles,
                margin=collision_spec.margin,
                check_forearm=False,
            ) is not None:
                continue

            # Always include conditional axial-rotation endpoints (e.g. -75 at abd=90)
            sample_rotations = [
                r for r in rot_grid if rot_lo - 1e-6 <= r <= rot_hi + 1e-6
            ]
            if not sample_rotations:
                sample_rotations = [(rot_lo + rot_hi) * 0.5]
            else:
                if abs(sample_rotations[0] - rot_lo) > 1e-3:
                    sample_rotations.insert(0, round(rot_lo, 4))
                if abs(sample_rotations[-1] - rot_hi) > 1e-3:
                    sample_rotations.append(round(rot_hi, 4))

            for s_rot in sample_rotations:
                for e_flex in elbow_grid:
                    pose_candidates += 1
                    p_sh, p_el, p_wr, palm0, _ = compute_upper_limb_frame(
                        side_sign=1.0,
                        shoulder_origin=origin,
                        upper_len=u_len,
                        forearm_len=f_len,
                        shoulder_flexion=s_flex,
                        shoulder_abduction=s_abd,
                        shoulder_horizontal_adduction=0.0,
                        shoulder_axial_rotation=s_rot,
                        elbow_flexion=e_flex,
                        forearm_pronation=0.0,
                    )

                    if collision_spec is not None and _check_collisions(
                        p_shoulder=p_sh,
                        p_elbow=p_el,
                        p_wrist=p_wr,
                        upper_radius=collision_spec.upper_rad,
                        forearm_radius=collision_spec.forearm_rad,
                        obstacles=collision_spec.obstacles,
                        margin=collision_spec.margin,
                        check_forearm=True,
                    ) is not None:
                        continue

                    f_angle, f_proj = _project_2d_angle_deg(
                        p_wr[0] - p_el[0], p_wr[1] - p_el[1], p_wr[2] - p_el[2], side_sign=1.0
                    )
                    if f_proj < f_len * min_projected_len:
                        continue
                    f_bin = _bin_angle(f_angle, bin_size_deg)

                    # Compute valid forearm pronation bounds for this (flex, abd, rot, elbow)
                    pro_lo, pro_hi = f_pro_b.low, f_pro_b.high
                    for p in forearm_cond_rules:
                        d_joint, d_axis = p["driver"]["joint"], p["driver"]["axis"]
                        dval = (
                            e_flex
                            if d_joint == "elbow" and d_axis == "flexion"
                            else (
                                s_flex
                                if d_joint == "shoulder" and d_axis == "flexion"
                                else (
                                    s_abd
                                    if d_joint == "shoulder" and d_axis == "abduction"
                                    else None
                                )
                            )
                        )
                        if dval is None:
                            continue
                        when_range = p.get("when_driver_range")
                        if when_range is not None and not (
                            float(when_range[0]) <= dval <= float(when_range[1])
                        ):
                            continue
                        dyn_min, dyn_max = _interpolate_bounds(dval, p["breakpoints"])
                        pro_lo = max(pro_lo, dyn_min)
                        pro_hi = min(pro_hi, dyn_max)

                    angle_map: dict[tuple[str, str], float] = {
                        ("scapula", "upward_rotation"): scap_opt[0],
                        ("scapula", "posterior_tilt"): scap_opt[1],
                        ("shoulder", "flexion"): s_flex,
                        ("shoulder", "abduction"): s_abd,
                        ("shoulder", "axial_rotation"): s_rot,
                        ("elbow", "flexion"): e_flex,
                    }
                    for p in wsum_rules:
                        conds_ok = True
                        for cond in p.get("conditions", []) or []:
                            cval = angle_map.get((cond["joint"], cond["axis"]))
                            if cval is None:
                                conds_ok = False
                                break
                            if "min" in cond and cval < float(cond["min"]):
                                conds_ok = False
                                break
                            if "max" in cond and cval > float(cond["max"]):
                                conds_ok = False
                                break
                        if not conds_ok:
                            continue

                        other_sum = 0.0
                        pro_weight = 0.0
                        missing_term = False
                        for term in p["terms"]:
                            tkey = (term["joint"], term["axis"])
                            w = float(term["weight"])
                            if tkey == ("forearm", "pronation"):
                                pro_weight += w
                            else:
                                tval = angle_map.get(tkey)
                                if tval is None:
                                    missing_term = True
                                    break
                                other_sum += tval * w
                        if missing_term or pro_weight == 0.0:
                            continue

                        lo_rem = (float(p["min"]) - other_sum) / pro_weight
                        hi_rem = (float(p["max"]) - other_sum) / pro_weight
                        pro_lo = max(pro_lo, min(lo_rem, hi_rem))
                        pro_hi = min(pro_hi, max(lo_rem, hi_rem))

                    if pro_lo > pro_hi + 1e-6:
                        continue

                    valid_arm_poses += 1
                    f_dir = (
                        (p_wr[0] - p_el[0]) / f_len,
                        (p_wr[1] - p_el[1]) / f_len,
                        (p_wr[2] - p_el[2]) / f_len,
                    )
                    # Evaluate pronation endpoints + grid samples cleanly via Rodrigues around f_dir
                    sample_pronations = [
                        pr for pr in pron_grid if pro_lo - 1e-6 <= pr <= pro_hi + 1e-6
                    ]
                    if not sample_pronations:
                        sample_pronations = [(pro_lo + pro_hi) * 0.5]
                    else:
                        if abs(sample_pronations[0] - pro_lo) > 1e-3:
                            sample_pronations.append(pro_lo)
                        if abs(sample_pronations[-1] - pro_hi) > 1e-3:
                            sample_pronations.append(pro_hi)

                    # Inline palm.x rotation around unit f_dir for speed
                    px0, py0, pz0 = palm0
                    # Upper-arm inner-elbow (`fwd`) direction: down x palm0
                    dn_x, dn_y, dn_z = u_dx / u_len, u_dy / u_len, u_dz / u_len
                    upper_fwd = (
                        dn_y * pz0 - dn_z * py0,
                        dn_z * px0 - dn_x * pz0,
                        dn_x * py0 - dn_y * px0,
                    )
                    u_facing = _classify_upper_facing(
                        upper_fwd, u_out_dir, u_up_dir, palm_threshold
                    )
                    fx, fy, fz = f_dir
                    k_dot_p = fx * px0 + fy * py0 + fz * pz0
                    k_cross_p_x = fy * pz0 - fz * py0
                    for pr in sample_pronations:
                        p_rad = -math.radians(pr)
                        c_p = math.cos(p_rad)
                        s_p = math.sin(p_rad)
                        palm_x = px0 * c_p + k_cross_p_x * s_p + fx * k_dot_p * (1.0 - c_p)
                        facing = _classify_facing(palm_x, palm_threshold)
                        bins_by_facing[facing].setdefault(u_bin, set()).add(f_bin)
                        oop_u = min_oop_by_facing[facing].setdefault(u_bin, {})
                        prev_oop = oop_u.get(f_bin)
                        if prev_oop is None or out_of_plane_deg < prev_oop:
                            oop_u[f_bin] = out_of_plane_deg

                        bins_by_upper[u_facing][facing].setdefault(u_bin, set()).add(f_bin)
                        oop_uf = min_oop_by_upper[u_facing][facing].setdefault(u_bin, {})
                        prev_oop_uf = oop_uf.get(f_bin)
                        if prev_oop_uf is None or out_of_plane_deg < prev_oop_uf:
                            oop_uf[f_bin] = out_of_plane_deg
                        valid_full_samples += 1

    # Serialize sorted merged [lo, hi] intervals and min out-of-plane swing angles
    allowed_forearm_ranges: dict[str, dict[str, list[list[int]]]] = {}
    min_out_of_plane_deg: dict[str, dict[str, dict[str, float]]] = {}
    cell_counts: dict[str, int] = {}
    for facing in _HAND_FACINGS:
        upper_map = bins_by_facing[facing]
        allowed_forearm_ranges[facing] = {
            str(u_bin): _merge_bins_to_intervals(f_bins, bin_size_deg)
            for u_bin, f_bins in sorted(upper_map.items())
        }
        oop_map = min_oop_by_facing[facing]
        min_out_of_plane_deg[facing] = {
            str(u_bin): {
                str(f_bin): round(val, 1)
                for f_bin, val in sorted(f_map.items())
            }
            for u_bin, f_map in sorted(oop_map.items())
        }
        cell_counts[facing] = sum(len(f_bins) for f_bins in upper_map.values())

    allowed_by_upper: dict[str, dict[str, dict[str, list[list[int]]]]] = {}
    min_oop_by_upper_out: dict[str, dict[str, dict[str, dict[str, float]]]] = {}
    for uf in _UPPER_FACINGS:
        allowed_by_upper[uf] = {}
        min_oop_by_upper_out[uf] = {}
        for facing in _HAND_FACINGS:
            upper_map = bins_by_upper[uf][facing]
            allowed_by_upper[uf][facing] = {
                str(u_bin): _merge_bins_to_intervals(f_bins, bin_size_deg)
                for u_bin, f_bins in sorted(upper_map.items())
            }
            oop_map = min_oop_by_upper[uf][facing]
            min_oop_by_upper_out[uf][facing] = {
                str(u_bin): {
                    str(f_bin): round(val, 1)
                    for f_bin, val in sorted(f_map.items())
                }
                for u_bin, f_map in sorted(oop_map.items())
            }

    return {
        "schema_version": ruleset.schema_version,
        "ruleset_id": ruleset.id,
        "ruleset_name": ruleset.name,
        "strict": strict,
        "include_collision": include_collision and collision_spec is not None,
        "bin_size_deg": bin_size_deg,
        "palm_threshold": palm_threshold,
        "min_projected_len": min_projected_len,
        "upper_facing_values": list(_UPPER_FACINGS),
        "angle_convention": {
            "projection": "front orthographic (+X camera looking toward -X, +Y up)",
            "side_symmetry": (
                "mirrored outward frame (u_out = side_sign * Z > 0 means away from torso)"
            ),
            "upper_arm_angle_deg": (
                "atan2(u_out, -u_up): 0=down, +90=horizontal outward, +/-180=up, negative=inward"
            ),
            "forearm_angle_deg": (
                "atan2(u_out, -u_up): 0=down, +90=horizontal outward, +/-180=up, negative=inward"
            ),
            "hand_facing": (
                "palm (palm.x >= threshold), back (palm.x <= -threshold), edge (otherwise)"
            ),
            "upper_facing": (
                "optional inner-elbow direction: front (fwd.x >= threshold), "
                "back (fwd.x <= -threshold), outer (external rotation side), "
                "inner (internal rotation side); omit or use 'any' to allow all orientations"
            ),
            "min_out_of_plane_deg": (
                "minimum asin(|upper_arm.x| / upper_len) in degrees [0, 90] required to reach "
                "each (facing, u_bin, f_bin) cell; 0 means achievable flat in the frontal plane"
            ),
            "lookup_rule": (
                "u_bin = floor(upper_arm_angle_deg / bin_size_deg) * bin_size_deg; "
                "f_bin = floor(forearm_angle_deg / bin_size_deg) * bin_size_deg; "
                "valid if any [lo, hi] in allowed_forearm_ranges[facing][u_bin] satisfies "
                "lo <= forearm_angle_deg <= hi; optionally scope by "
                "allowed_forearm_ranges_by_upper_facing[upper_facing][facing][u_bin]"
            ),
        },
        "stats": {
            "valid_arm_poses": valid_arm_poses,
            "valid_full_samples": valid_full_samples,
            "valid_cells": cell_counts,
        },
        "allowed_forearm_ranges": allowed_forearm_ranges,
        "min_out_of_plane_deg": min_out_of_plane_deg,
        "allowed_forearm_ranges_by_upper_facing": allowed_by_upper,
        "min_out_of_plane_deg_by_upper_facing": min_oop_by_upper_out,
    }
