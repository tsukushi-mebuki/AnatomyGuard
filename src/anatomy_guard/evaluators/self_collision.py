"""Pure-math upper-limb forward kinematics and capsule self-collision evaluator.

Coordinate frame (thorax-centered right-handed, meters):
- +X: Anterior (forward)
- +Y: Superior (up)
- +Z: Lateral right (mirrored across Z for the left arm)
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from anatomy_guard.evaluators.base import get_joint_axis_value
from anatomy_guard.models import ConstraintSpec, Pose, RuleSet, Violation

Vec3 = tuple[float, float, float]


@dataclass(frozen=True)
class CapsuleObstacle:
    name: str
    p0: Vec3
    p1: Vec3
    radius: float


def _add(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _sub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _scale(v: Vec3, s: float) -> Vec3:
    return (v[0] * s, v[1] * s, v[2] * s)


def _dot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a: Vec3, b: Vec3) -> Vec3:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _norm(v: Vec3) -> float:
    return math.sqrt(_dot(v, v))


def _normalize(v: Vec3) -> Vec3:
    n = _norm(v)
    if n <= 1e-12:
        return (0.0, 0.0, 0.0)
    return (v[0] / n, v[1] / n, v[2] / n)


def _rodrigues(v: Vec3, axis: Vec3, angle_rad: float) -> Vec3:
    """Rotate vector `v` around unit `axis` by `angle_rad` (right-hand rule)."""
    if abs(angle_rad) <= 1e-12:
        return v
    k = _normalize(axis)
    c = math.cos(angle_rad)
    s = math.sin(angle_rad)
    k_dot_v = _dot(k, v)
    k_cross_v = _cross(k, v)
    return (
        v[0] * c + k_cross_v[0] * s + k[0] * k_dot_v * (1.0 - c),
        v[1] * c + k_cross_v[1] * s + k[1] * k_dot_v * (1.0 - c),
        v[2] * c + k_cross_v[2] * s + k[2] * k_dot_v * (1.0 - c),
    )


def segment_to_segment_distance(p1: Vec3, q1: Vec3, p2: Vec3, q2: Vec3) -> float:
    """Exact Euclidean distance between two 3D line segments P1Q1 and P2Q2 (Ericson, RTCD)."""
    d1 = _sub(q1, p1)
    d2 = _sub(q2, p2)
    r = _sub(p1, p2)
    a = _dot(d1, d1)
    e = _dot(d2, d2)
    f = _dot(d2, r)
    eps = 1e-12

    if a <= eps and e <= eps:
        return _norm(r)
    if a <= eps:
        s = 0.0
        t = max(0.0, min(1.0, f / e))
    else:
        c = _dot(d1, r)
        if e <= eps:
            t = 0.0
            s = max(0.0, min(1.0, -c / a))
        else:
            b = _dot(d1, d2)
            denom = a * e - b * b
            s = max(0.0, min(1.0, (b * f - c * e) / denom)) if denom > eps else 0.0
            t = (b * s + f) / e
            if t < 0.0:
                t = 0.0
                s = max(0.0, min(1.0, -c / a))
            elif t > 1.0:
                t = 1.0
                s = max(0.0, min(1.0, (b - c) / a))

    c1 = _add(p1, _scale(d1, s))
    c2 = _add(p2, _scale(d2, t))
    return _norm(_sub(c1, c2))


def compute_upper_limb_frame(
    *,
    side_sign: float,
    shoulder_origin: Vec3,
    upper_len: float,
    forearm_len: float,
    shoulder_flexion: float,
    shoulder_abduction: float,
    shoulder_horizontal_adduction: float,
    shoulder_axial_rotation: float,
    elbow_flexion: float,
    forearm_pronation: float = 0.0,
) -> tuple[Vec3, Vec3, Vec3, Vec3, Vec3]:
    """Compute (shoulder_pos, elbow_pos, wrist_pos, palm_normal, thumb_dir) in thorax coords.

    Right-handed thorax frame:
    - +X: Anterior (forward, toward a front-facing camera)
    - +Y: Superior (up)
    - +Z: Lateral right (mirrored across Z when `side_sign == -1.0`)
    """
    p_shoulder: Vec3 = (
        shoulder_origin[0],
        shoulder_origin[1],
        shoulder_origin[2] * side_sign,
    )

    down: Vec3 = (0.0, -1.0, 0.0)
    fwd: Vec3 = (1.0, 0.0, 0.0)
    # Neutral pose: thumb points forward (+X), right palm faces medially (-Z), left palm (+Z).
    palm: Vec3 = (0.0, 0.0, -side_sign)

    # 1. Spherical elevation combining flexion (+X) and abduction (+Z * side_sign)
    #    without double-rotating overhead when both angles are specified.
    f_rad = math.radians(shoulder_flexion)
    a_rad = math.radians(shoulder_abduction)
    mag = math.hypot(f_rad, a_rad)
    if mag > 1e-12:
        elev = max(abs(f_rad), abs(a_rad))
        target_horiz = _normalize((f_rad, 0.0, side_sign * a_rad))
        rot_axis = _cross(down, target_horiz)
        if _norm(rot_axis) > 1e-12:
            down = _rodrigues(down, rot_axis, elev)
            fwd = _rodrigues(fwd, rot_axis, elev)
            palm = _rodrigues(palm, rot_axis, elev)

    # 2. Horizontal adduction sweeps the arm across the chest around +Y
    if abs(shoulder_horizontal_adduction) > 1e-12:
        h_rad = math.radians(shoulder_horizontal_adduction) * side_sign
        down = _rodrigues(down, (0.0, 1.0, 0.0), h_rad)
        fwd = _rodrigues(fwd, (0.0, 1.0, 0.0), h_rad)
        palm = _rodrigues(palm, (0.0, 1.0, 0.0), h_rad)

    # 3. Humeral axial rotation around the humerus bone axis (`down`)
    #    External (+) swings `fwd` laterally (+Z * side_sign); internal (-) swings medially.
    if abs(shoulder_axial_rotation) > 1e-12:
        r_rad = math.radians(shoulder_axial_rotation) * side_sign
        fwd = _rodrigues(fwd, down, r_rad)
        palm = _rodrigues(palm, down, r_rad)

    p_elbow = _add(p_shoulder, _scale(down, upper_len))

    # 4. Elbow flexion rotates forearm from `down` toward `fwd` (palm is normal to this plane).
    eb_rad = math.radians(elbow_flexion)
    c_eb = math.cos(eb_rad)
    s_eb = math.sin(eb_rad)
    forearm_dir = _add(_scale(down, c_eb), _scale(fwd, s_eb))
    thumb_dir = _add(_scale(down, -s_eb), _scale(fwd, c_eb))
    p_wrist = _add(p_elbow, _scale(forearm_dir, forearm_len))

    # 5. Forearm pronation (+ turns right palm from medial -Z toward posterior -X).
    if abs(forearm_pronation) > 1e-12:
        p_rad = -side_sign * math.radians(forearm_pronation)
        palm = _rodrigues(palm, forearm_dir, p_rad)
        thumb_dir = _rodrigues(thumb_dir, forearm_dir, p_rad)

    return p_shoulder, p_elbow, p_wrist, _normalize(palm), _normalize(thumb_dir)


def compute_upper_limb_fk(
    *,
    side_sign: float,
    shoulder_origin: Vec3,
    upper_len: float,
    forearm_len: float,
    shoulder_flexion: float,
    shoulder_abduction: float,
    shoulder_horizontal_adduction: float,
    shoulder_axial_rotation: float,
    elbow_flexion: float,
) -> tuple[Vec3, Vec3, Vec3]:
    """Compute (shoulder_pos, elbow_pos, wrist_pos) in thorax coordinates via spherical FK."""
    p_sh, p_el, p_wr, _, _ = compute_upper_limb_frame(
        side_sign=side_sign,
        shoulder_origin=shoulder_origin,
        upper_len=upper_len,
        forearm_len=forearm_len,
        shoulder_flexion=shoulder_flexion,
        shoulder_abduction=shoulder_abduction,
        shoulder_horizontal_adduction=shoulder_horizontal_adduction,
        shoulder_axial_rotation=shoulder_axial_rotation,
        elbow_flexion=elbow_flexion,
    )
    return p_sh, p_el, p_wr


def _check_collisions(
    *,
    p_shoulder: Vec3,
    p_elbow: Vec3,
    p_wrist: Vec3,
    upper_radius: float,
    forearm_radius: float,
    obstacles: list[CapsuleObstacle],
    margin: float,
    check_forearm: bool,
) -> tuple[str, str, float] | None:
    """Return deepest collision `(segment_name, obstacle_name, penetration_m)` or None."""
    # Start the upper-arm collision segment slightly distal to the glenohumeral joint
    # so the shoulder socket itself does not falsely collide with the upper ribcage.
    u_start = _add(p_shoulder, _scale(_sub(p_elbow, p_shoulder), 0.25))
    segments: list[tuple[str, Vec3, Vec3, float]] = [
        ("upper_arm", u_start, p_elbow, upper_radius),
    ]
    if check_forearm:
        f_start = _add(p_elbow, _scale(_sub(p_wrist, p_elbow), 0.15))
        segments.append(("forearm", f_start, p_wrist, forearm_radius))

    worst: tuple[str, str, float] | None = None
    for seg_name, sp0, sp1, seg_r in segments:
        for obs in obstacles:
            dist = segment_to_segment_distance(sp0, sp1, obs.p0, obs.p1)
            required = seg_r + obs.radius + margin
            penetration = required - dist
            if penetration > 1e-4 and (worst is None or penetration > worst[2]):
                worst = (seg_name, obs.name, penetration)
    return worst


class SelfCollisionEvaluator:
    """Evaluates upper-limb capsule self-collision against torso/head obstacles."""

    constraint_type = "self_collision"

    def evaluate(
        self,
        pose: Pose,
        constraint: ConstraintSpec,
        side_prefix: str,
        ruleset: RuleSet,
    ) -> list[Violation]:
        s_flex = get_joint_axis_value(pose, side_prefix, "shoulder", "flexion")
        s_abd = get_joint_axis_value(pose, side_prefix, "shoulder", "abduction")
        s_had = get_joint_axis_value(pose, side_prefix, "shoulder", "horizontal_adduction")
        s_rot = get_joint_axis_value(pose, side_prefix, "shoulder", "axial_rotation")
        e_flex = get_joint_axis_value(pose, side_prefix, "elbow", "flexion")

        # Require at least one shoulder angle to evaluate upper-limb geometry
        if s_flex is None and s_abd is None and s_had is None and s_rot is None:
            return []

        params = constraint.extra_params()
        origin_raw = params["shoulder_origin"]
        shoulder_origin: Vec3 = (
            float(origin_raw[0]),
            float(origin_raw[1]),
            float(origin_raw[2]),
        )
        upper_len = float(params["segments"]["upper_arm"]["length"])
        upper_rad = float(params["segments"]["upper_arm"]["radius"])
        forearm_len = float(params["segments"]["forearm"]["length"])
        forearm_rad = float(params["segments"]["forearm"]["radius"])
        margin = float(params.get("clearance_margin", 0.0))

        obstacles = [
            CapsuleObstacle(
                name=str(obs["name"]),
                p0=(float(obs["p0"][0]), float(obs["p0"][1]), float(obs["p0"][2])),
                p1=(float(obs["p1"][0]), float(obs["p1"][1]), float(obs["p1"][2])),
                radius=float(obs["radius"]),
            )
            for obs in params["obstacles"]
        ]

        side_sign = -1.0 if side_prefix == "left_" else 1.0
        check_forearm = e_flex is not None

        flex_val = float(s_flex or 0.0)
        abd_val = float(s_abd or 0.0)
        had_val = float(s_had or 0.0)
        rot_val = float(s_rot or 0.0)
        eflex_val = float(e_flex or 0.0)

        p_sh, p_el, p_wr = compute_upper_limb_fk(
            side_sign=side_sign,
            shoulder_origin=shoulder_origin,
            upper_len=upper_len,
            forearm_len=forearm_len,
            shoulder_flexion=flex_val,
            shoulder_abduction=abd_val,
            shoulder_horizontal_adduction=had_val,
            shoulder_axial_rotation=rot_val,
            elbow_flexion=eflex_val,
        )

        collision = _check_collisions(
            p_shoulder=p_sh,
            p_elbow=p_el,
            p_wrist=p_wr,
            upper_radius=upper_rad,
            forearm_radius=forearm_rad,
            obstacles=obstacles,
            margin=margin,
            check_forearm=check_forearm,
        )
        if collision is None:
            return []

        seg_name, obs_name, penetration = collision
        fix_joint_base, fix_axis, fix_actual, fix_suggested, fix_range = self._find_minimal_escape(
            ruleset=ruleset,
            side_sign=side_sign,
            shoulder_origin=shoulder_origin,
            upper_len=upper_len,
            upper_rad=upper_rad,
            forearm_len=forearm_len,
            forearm_rad=forearm_rad,
            obstacles=obstacles,
            margin=margin,
            check_forearm=check_forearm,
            seg_name=seg_name,
            obs_name=obs_name,
            angles={
                "flexion": flex_val,
                "abduction": abd_val,
                "horizontal_adduction": had_val,
                "axial_rotation": rot_val,
                "elbow_flexion": eflex_val,
            },
            present={
                "flexion": s_flex is not None,
                "abduction": s_abd is not None,
                "horizontal_adduction": s_had is not None,
                "axial_rotation": s_rot is not None,
                "elbow_flexion": e_flex is not None,
            },
        )

        full_joint = f"{side_prefix}{fix_joint_base}" if side_prefix else fix_joint_base
        return [
            Violation(
                rule_id=constraint.id,
                rule_type=self.constraint_type,
                severity=constraint.severity,
                joint=full_joint,
                axis=fix_axis,
                actual=fix_actual,
                allowed_range=fix_range,
                suggested_value=round(fix_suggested, 4),
                message=(
                    f"{side_prefix}{seg_name} penetrates '{obs_name}' by "
                    f"{penetration * 100.0:.1f} cm; adjust {full_joint}.{fix_axis} "
                    f"from {fix_actual:.2f} deg toward {fix_suggested:.2f} deg."
                ),
                rationale=constraint.rationale or constraint.description,
            )
        ]

    def _find_minimal_escape(
        self,
        *,
        ruleset: RuleSet,
        side_sign: float,
        shoulder_origin: Vec3,
        upper_len: float,
        upper_rad: float,
        forearm_len: float,
        forearm_rad: float,
        obstacles: list[CapsuleObstacle],
        margin: float,
        check_forearm: bool,
        seg_name: str,
        obs_name: str,
        angles: dict[str, float],
        present: dict[str, bool],
    ) -> tuple[str, str, float, float, tuple[float, float]]:
        """Deterministic 1-degree search for the smallest single-axis escape from collision."""

        def _is_clear(cand: dict[str, float]) -> bool:
            p_sh, p_el, p_wr = compute_upper_limb_fk(
                side_sign=side_sign,
                shoulder_origin=shoulder_origin,
                upper_len=upper_len,
                forearm_len=forearm_len,
                shoulder_flexion=cand["flexion"],
                shoulder_abduction=cand["abduction"],
                shoulder_horizontal_adduction=cand["horizontal_adduction"],
                shoulder_axial_rotation=cand["axial_rotation"],
                elbow_flexion=cand["elbow_flexion"],
            )
            return (
                _check_collisions(
                    p_shoulder=p_sh,
                    p_elbow=p_el,
                    p_wrist=p_wr,
                    upper_radius=upper_rad,
                    forearm_radius=forearm_rad,
                    obstacles=obstacles,
                    margin=margin,
                    check_forearm=check_forearm,
                )
                is None
            )

        def _axis_bound(joint_base: str, axis_name: str, use_max: bool, fallback: float) -> float:
            jdef = ruleset.joints.get(joint_base)
            if jdef is None or axis_name not in jdef.axes:
                return fallback
            lim = jdef.axes[axis_name]
            return lim.hard_max if use_max else lim.hard_min

        # Ordered candidate adjustments: (angle_key, joint_base, axis_name, step_dir, bound)
        candidates: list[tuple[str, str, str, float, float]]
        if seg_name == "upper_arm":
            candidates = [
                ("abduction", "shoulder", "abduction", +1.0,
                 _axis_bound("shoulder", "abduction", True, 180.0)),
                ("flexion", "shoulder", "flexion", +1.0,
                 _axis_bound("shoulder", "flexion", True, 180.0)),
                ("horizontal_adduction", "shoulder", "horizontal_adduction", -1.0,
                 _axis_bound("shoulder", "horizontal_adduction", False, -40.0)),
            ]
        elif obs_name == "head":
            candidates = [
                ("elbow_flexion", "elbow", "flexion", -1.0,
                 max(0.0, _axis_bound("elbow", "flexion", False, 0.0))),
                ("axial_rotation", "shoulder", "axial_rotation", -1.0,
                 max(-10.0, _axis_bound("shoulder", "axial_rotation", False, -10.0))),
                ("abduction", "shoulder", "abduction", -1.0,
                 max(0.0, _axis_bound("shoulder", "abduction", False, 0.0))),
            ]
        else:
            candidates = [
                ("axial_rotation", "shoulder", "axial_rotation", +1.0,
                 min(70.0, _axis_bound("shoulder", "axial_rotation", True, 70.0))),
                ("abduction", "shoulder", "abduction", +1.0,
                 _axis_bound("shoulder", "abduction", True, 180.0)),
                ("elbow_flexion", "elbow", "flexion", -1.0,
                 max(0.0, _axis_bound("elbow", "flexion", False, 0.0))),
                ("flexion", "shoulder", "flexion", +1.0,
                 _axis_bound("shoulder", "flexion", True, 180.0)),
            ]

        # Prefer axes that were explicitly provided in the input pose
        ordered = [c for c in candidates if present[c[0]]] + [
            c for c in candidates if not present[c[0]]
        ]

        for key, joint_base, axis_name, step_dir, bound in ordered:
            start = angles[key]
            for delta in range(1, 181):
                val = start + step_dir * delta
                if (step_dir > 0 and val > bound) or (step_dir < 0 and val < bound):
                    break
                trial = dict(angles)
                trial[key] = val
                if _is_clear(trial):
                    low = min(val, bound)
                    high = max(val, bound)
                    return joint_base, axis_name, start, val, (round(low, 4), round(high, 4))

        # Fallback: lift shoulder outward if single-axis escape was exhausted
        return "shoulder", "abduction", angles["abduction"], 30.0, (0.0, 180.0)
