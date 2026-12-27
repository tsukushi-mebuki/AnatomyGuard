"""MediaPipe Hands (21 3D landmarks) adapter for AnatomyGuard.

Converts 21 3D hand landmarks (tuple, dict, or object with ``.x/.y/.z``)
into canonical anatomical joint angles matching ``spec/rules/modules/hand.yaml``
with zero runtime dependencies on ``mediapipe`` or ``numpy``.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any, Literal

from anatomy_guard.models import Pose, ValidationReport

Vec3 = tuple[float, float, float]
HandSide = Literal["left", "right"]

# Canonical MediaPipe Hands 21-landmark indices.
WRIST = 0
THUMB_CMC = 1
THUMB_MCP = 2
THUMB_IP = 3
THUMB_TIP = 4
INDEX_MCP = 5
INDEX_PIP = 6
INDEX_DIP = 7
INDEX_TIP = 8
MIDDLE_MCP = 9
MIDDLE_PIP = 10
MIDDLE_DIP = 11
MIDDLE_TIP = 12
RING_MCP = 13
RING_PIP = 14
RING_DIP = 15
RING_TIP = 16
PINKY_MCP = 17
PINKY_PIP = 18
PINKY_DIP = 19
PINKY_TIP = 20

_FINGER_SPECS: tuple[tuple[str, int, int, int, int, float], ...] = (
    # (name, mcp, pip, dip, tip, radial_sign_for_abduction)
    ("index", INDEX_MCP, INDEX_PIP, INDEX_DIP, INDEX_TIP, 1.0),
    ("middle", MIDDLE_MCP, MIDDLE_PIP, MIDDLE_DIP, MIDDLE_TIP, 1.0),
    ("ring", RING_MCP, RING_PIP, RING_DIP, RING_TIP, -1.0),
    ("little", PINKY_MCP, PINKY_PIP, PINKY_DIP, PINKY_TIP, -1.0),
)


def _sub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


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


def _normalize(v: Vec3, fallback: Vec3 = (0.0, 1.0, 0.0)) -> Vec3:
    n = _norm(v)
    if n < 1e-9:
        return fallback
    return (v[0] / n, v[1] / n, v[2] / n)


def _extract_point(item: Any, index: int) -> Vec3:
    if isinstance(item, Mapping):
        return (float(item["x"]), float(item["y"]), float(item["z"]))
    if hasattr(item, "x") and hasattr(item, "y") and hasattr(item, "z"):
        return (float(item.x), float(item.y), float(item.z))
    if isinstance(item, (tuple, list)) and len(item) >= 3:
        return (float(item[0]), float(item[1]), float(item[2]))
    raise ValueError(f"Landmark at index {index} must be (x, y, z), a mapping, or have .x/.y/.z")


def _signed_hinge_angle(v1: Vec3, v2: Vec3, bend_axis: Vec3) -> float:
    """Signed angle in degrees from ``v1`` to ``v2`` around ``bend_axis``."""
    c = _cross(v1, v2)
    sin_val = _dot(c, bend_axis)
    cos_val = _dot(v1, v2)
    return round(math.degrees(math.atan2(sin_val, cos_val)), 3)


def landmarks_to_hand_pose(
    landmarks: Sequence[Any],
    *,
    side: HandSide = "right",
) -> Pose:
    """Convert 21 MediaPipe Hands 3D landmarks into an AnatomyGuard ``Pose``.

    Parameters
    ----------
    landmarks:
        Sequence of 21 3D points (tuples/lists ``(x, y, z)``, dicts with
        ``x/y/z``, or objects with ``.x/.y/.z`` attributes).
    side:
        ``"right"`` or ``"left"`` hand.
    """
    if len(landmarks) != 21:
        raise ValueError(f"Expected 21 hand landmarks, got {len(landmarks)}")
    if side not in ("left", "right"):
        raise ValueError(f"side must be 'left' or 'right', got {side!r}")

    pts: list[Vec3] = [_extract_point(item, idx) for idx, item in enumerate(landmarks)]

    # Orthonormal palm basis:
    # u_fwd: wrist -> middle MCP (distal along palm)
    # u_palm: palmar (volar) normal pointing out of the palm
    # u_rad: radial direction pointing from pinky side toward index/thumb side
    u_fwd = _normalize(_sub(pts[MIDDLE_MCP], pts[WRIST]), (0.0, 1.0, 0.0))
    v_rad_raw = _sub(pts[INDEX_MCP], pts[PINKY_MCP])
    palm_raw = _cross(u_fwd, v_rad_raw) if side == "right" else _cross(v_rad_raw, u_fwd)
    u_palm = _normalize(palm_raw, (0.0, 0.0, 1.0))
    rad_raw = _cross(u_palm, u_fwd) if side == "right" else _cross(u_fwd, u_palm)
    u_rad = _normalize(rad_raw, (-1.0, 0.0, 0.0) if side == "right" else (1.0, 0.0, 0.0))

    # Flexion hinge axis for digits 2-5: cross(u_fwd, u_palm)
    u_finger_bend = _normalize(_cross(u_fwd, u_palm), u_rad)

    joints: dict[str, dict[str, float]] = {}

    # Digits 2-5: index, middle, ring, little
    for finger_name, mcp_idx, pip_idx, dip_idx, tip_idx, rad_sign in _FINGER_SPECS:
        v_prox = _normalize(_sub(pts[pip_idx], pts[mcp_idx]), u_fwd)
        v_mid = _normalize(_sub(pts[dip_idx], pts[pip_idx]), v_prox)
        v_dist = _normalize(_sub(pts[tip_idx], pts[dip_idx]), v_mid)

        mcp_flex = math.degrees(math.atan2(_dot(v_prox, u_palm), _dot(v_prox, u_fwd)))
        fwd_palm_mag = math.hypot(_dot(v_prox, u_fwd), _dot(v_prox, u_palm))
        mcp_abd = rad_sign * math.degrees(math.atan2(_dot(v_prox, u_rad), fwd_palm_mag))

        pip_flex = _signed_hinge_angle(v_prox, v_mid, u_finger_bend)
        dip_flex = _signed_hinge_angle(v_mid, v_dist, u_finger_bend)

        joints[f"{finger_name}_mcp"] = {
            "flexion": round(mcp_flex, 3),
            "abduction": round(mcp_abd, 3),
        }
        joints[f"{finger_name}_pip"] = {"flexion": pip_flex}
        joints[f"{finger_name}_dip"] = {"flexion": dip_flex}

    # Thumb (CMC -> MCP -> IP -> TIP)
    v_tmeta = _normalize(_sub(pts[THUMB_MCP], pts[THUMB_CMC]), u_fwd)
    v_tprox = _normalize(_sub(pts[THUMB_IP], pts[THUMB_MCP]), v_tmeta)
    v_tdist = _normalize(_sub(pts[THUMB_TIP], pts[THUMB_IP]), v_tprox)

    palmar_abd = math.degrees(
        math.atan2(
            _dot(v_tmeta, u_palm),
            math.hypot(_dot(v_tmeta, u_fwd), _dot(v_tmeta, u_rad)),
        )
    )
    radial_abd = math.degrees(math.atan2(_dot(v_tmeta, u_rad), _dot(v_tmeta, u_fwd)))
    opp_num = max(0.0, _dot(v_tmeta, u_palm)) + max(0.0, -_dot(v_tprox, u_rad))
    opp_den = max(1e-6, _dot(v_tmeta, u_fwd) + max(0.0, _dot(v_tmeta, u_rad)))
    opposition = math.degrees(math.atan2(opp_num, opp_den))

    u_thumb_bend = _normalize(_cross(u_fwd, _normalize(_sub(u_palm, u_rad))), u_finger_bend)
    thumb_mcp_flex = _signed_hinge_angle(v_tmeta, v_tprox, u_thumb_bend)
    thumb_ip_flex = _signed_hinge_angle(v_tprox, v_tdist, u_thumb_bend)

    joints["thumb_cmc"] = {
        "palmar_abduction": round(palmar_abd, 3),
        "radial_abduction": round(radial_abd, 3),
        "opposition": round(opposition, 3),
    }
    joints["thumb_mcp"] = {"flexion": thumb_mcp_flex}
    joints["thumb_ip"] = {"flexion": thumb_ip_flex}

    # Prefix with side ('left_' or 'right_')
    prefixed = {f"{side}_{j}": axes for j, axes in joints.items()}
    return Pose(joints=prefixed)


class MediaPipeHandAdapter:
    """``PoseAdapter`` translating MediaPipe Hands 21-landmark arrays to ``Pose``."""

    adapter_name = "mediapipe_hands"

    def __init__(self, side: HandSide = "right") -> None:
        if side not in ("left", "right"):
            raise ValueError(f"side must be 'left' or 'right', got {side!r}")
        self.side: HandSide = side

    def to_pose(self, raw: Sequence[Any]) -> Pose:
        """Convert 21 MediaPipe Hands landmarks into an AnatomyGuard ``Pose``."""
        return landmarks_to_hand_pose(raw, side=self.side)

    def apply_suggestions(
        self, raw: Sequence[Any], report: ValidationReport
    ) -> list[Vec3]:
        """Return landmarks as normalized ``(x, y, z)`` tuples."""
        _ = report
        return [_extract_point(item, idx) for idx, item in enumerate(raw)]
