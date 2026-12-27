"""Tests for the MediaPipe Hands 21-landmark adapter."""

from __future__ import annotations

import math

import pytest

from anatomy_guard import load_ruleset, validate
from anatomy_guard.adapters import MediaPipeHandAdapter, PoseAdapter, landmarks_to_hand_pose


def _build_synthetic_hand(
    *,
    side: str = "right",
    curl_deg: float = 0.0,
    index_pip_deg: float | None = None,
    index_dip_deg: float | None = None,
    splay_deg: float = 0.0,
) -> list[tuple[float, float, float]]:
    """Build 21 synthetic landmarks in world coords (+Y up, +Z out of palm)."""
    rad_sign = -1.0 if side == "right" else 1.0
    pts: list[tuple[float, float, float]] = [(0.0, 0.0, 0.0)] * 21
    pts[0] = (0.0, 0.0, 0.0)  # wrist

    # Thumb (CMC -> MCP -> IP -> TIP)
    pts[1] = (1.5 * rad_sign, 2.0, 0.2)
    pts[2] = (3.5 * rad_sign, 4.0, 0.8)
    pts[3] = (4.8 * rad_sign, 5.8, 1.3)
    pts[4] = (5.8 * rad_sign, 7.2, 1.7)

    # Digits 2-5
    x_offsets = [2.0 * rad_sign, 0.5 * rad_sign, -1.0 * rad_sign, -2.5 * rad_sign]
    mcp_indices = [5, 9, 13, 17]
    abd_signs = [1.0, 0.0, -1.0, -1.5]
    for i, mcp_idx in enumerate(mcp_indices):
        mx, my, mz = x_offsets[i], 8.0, 0.0
        pts[mcp_idx] = (mx, my, mz)

        pip_ang = index_pip_deg if (i == 0 and index_pip_deg is not None) else curl_deg
        dip_ang = index_dip_deg if (i == 0 and index_dip_deg is not None) else curl_deg * 0.67
        mcp_ang = curl_deg * 0.8

        # Proximal phalanx
        a_splay = math.radians(splay_deg * abd_signs[i])
        a_mcp = math.radians(mcp_ang)
        vx = math.sin(a_splay) * rad_sign
        vy = math.cos(a_splay) * math.cos(a_mcp)
        vz = math.cos(a_splay) * math.sin(a_mcp)
        pip = (mx + 3.0 * vx, my + 3.0 * vy, mz + 3.0 * vz)
        pts[mcp_idx + 1] = pip

        # Middle phalanx (cumulative flexion in Y-Z)
        a_pip = math.radians(mcp_ang + pip_ang)
        dip = (pip[0], pip[1] + 2.2 * math.cos(a_pip), pip[2] + 2.2 * math.sin(a_pip))
        pts[mcp_idx + 2] = dip

        # Distal phalanx
        a_dip = math.radians(mcp_ang + pip_ang + dip_ang)
        tip = (dip[0], dip[1] + 1.6 * math.cos(a_dip), dip[2] + 1.6 * math.sin(a_dip))
        pts[mcp_idx + 3] = tip

    return pts


def test_adapter_protocol_and_validation_open_hand() -> None:
    adapter = MediaPipeHandAdapter(side="right")
    assert isinstance(adapter, PoseAdapter)

    lm = _build_synthetic_hand(side="right", curl_deg=10.0, splay_deg=8.0)
    pose = adapter.to_pose(lm)
    assert "right_index_mcp" in pose.joints
    assert "right_thumb_cmc" in pose.joints
    assert pose.joints["right_index_mcp"]["abduction"] > 0.0

    rs = load_ruleset("human_standard")
    report = validate(pose, rs)
    assert report.passed, report.violations


def test_left_and_right_symmetry() -> None:
    r_lm = _build_synthetic_hand(side="right", curl_deg=45.0)
    l_lm = _build_synthetic_hand(side="left", curl_deg=45.0)
    r_pose = landmarks_to_hand_pose(r_lm, side="right")
    l_pose = landmarks_to_hand_pose(l_lm, side="left")

    assert r_pose.joints["right_index_pip"]["flexion"] == pytest.approx(
        l_pose.joints["left_index_pip"]["flexion"], abs=0.5
    )
    assert r_pose.joints["right_index_dip"]["flexion"] == pytest.approx(
        l_pose.joints["left_index_dip"]["flexion"], abs=0.5
    )


def test_detects_impossible_pip_dip_decoupling_and_hyperextension() -> None:
    # Index PIP bent 85 deg while DIP hyperextended -25 deg -> triggers hand.yaml rules
    lm = _build_synthetic_hand(side="right", curl_deg=10.0, index_pip_deg=85.0, index_dip_deg=-25.0)
    pose = landmarks_to_hand_pose(lm, side="right")

    rs = load_ruleset("human_standard")
    report = validate(pose, rs)
    assert not report.passed
    rule_ids = {v.rule_id for v in report.violations}
    assert "index_pip_dip_coupling" in rule_ids
    assert "hard_limit:right_index_dip.flexion" in rule_ids


def test_accepts_dict_and_object_landmarks_and_rejects_wrong_count() -> None:
    lm = _build_synthetic_hand(side="right")
    dicts = [{"x": x, "y": y, "z": z} for x, y, z in lm]
    pose = landmarks_to_hand_pose(dicts, side="right")
    assert "right_little_dip" in pose.joints

    with pytest.raises(ValueError, match="21"):
        landmarks_to_hand_pose(lm[:20], side="right")
