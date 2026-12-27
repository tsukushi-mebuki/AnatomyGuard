"""Unit and CLI tests for the 2D arm pose lookup table (LUT) exporter."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from anatomy_guard import load_ruleset
from anatomy_guard.adapters.lut_exporter import _aligned_grid, export_2d_arm_lut
from anatomy_guard.cli import main
from anatomy_guard.evaluators.self_collision import compute_upper_limb_frame


def _is_allowed(lut: dict, upper_deg: float, forearm_deg: float, facing: str) -> bool:
    step = lut["bin_size_deg"]
    clamped = max(-180.0, min(180.0 - step, upper_deg))
    u_bin = int(math.floor(clamped / step) * step)
    ranges = lut["allowed_forearm_ranges"][facing].get(str(u_bin), [])
    return any(lo <= forearm_deg <= hi for lo, hi in ranges)


def _cell_set(lut: dict, facing: str) -> set[tuple[int, int]]:
    return {
        (int(u_str), int(f_str))
        for u_str, f_map in lut["min_out_of_plane_deg"][facing].items()
        for f_str in f_map
    }


def test_upper_limb_frame_palm_orientation_matches_anatomy() -> None:
    origin = (0.0, 0.42, 0.19)

    # Neutral right arm: thumb forward (+X), palm faces medially (-Z)
    _, _, _, palm_neu, thumb_neu = compute_upper_limb_frame(
        side_sign=1.0,
        shoulder_origin=origin,
        upper_len=0.30,
        forearm_len=0.26,
        shoulder_flexion=0.0,
        shoulder_abduction=0.0,
        shoulder_horizontal_adduction=0.0,
        shoulder_axial_rotation=0.0,
        elbow_flexion=0.0,
        forearm_pronation=0.0,
    )
    assert math.isclose(palm_neu[2], -1.0, abs_tol=1e-6)
    assert math.isclose(thumb_neu[0], 1.0, abs_tol=1e-6)

    # Pronation (+90) turns right palm backward (-X); supination (-90) turns forward (+X)
    _, _, _, palm_pro, _ = compute_upper_limb_frame(
        side_sign=1.0,
        shoulder_origin=origin,
        upper_len=0.30,
        forearm_len=0.26,
        shoulder_flexion=0.0,
        shoulder_abduction=0.0,
        shoulder_horizontal_adduction=0.0,
        shoulder_axial_rotation=0.0,
        elbow_flexion=0.0,
        forearm_pronation=90.0,
    )
    _, _, _, palm_sup, _ = compute_upper_limb_frame(
        side_sign=1.0,
        shoulder_origin=origin,
        upper_len=0.30,
        forearm_len=0.26,
        shoulder_flexion=0.0,
        shoulder_abduction=0.0,
        shoulder_horizontal_adduction=0.0,
        shoulder_axial_rotation=0.0,
        elbow_flexion=0.0,
        forearm_pronation=-90.0,
    )
    assert math.isclose(palm_pro[0], -1.0, abs_tol=1e-6)
    assert math.isclose(palm_sup[0], 1.0, abs_tol=1e-6)

    # Raised arm (abd=90, elb=90, rot=+90 high-five/wave): palm faces forward (+X)
    _, _, _, palm_wave, _ = compute_upper_limb_frame(
        side_sign=1.0,
        shoulder_origin=origin,
        upper_len=0.30,
        forearm_len=0.26,
        shoulder_flexion=0.0,
        shoulder_abduction=90.0,
        shoulder_horizontal_adduction=0.0,
        shoulder_axial_rotation=90.0,
        elbow_flexion=90.0,
        forearm_pronation=0.0,
    )
    assert math.isclose(palm_wave[0], 1.0, abs_tol=1e-6)

    # Raised arm (abd=90, elb=90, rot=-90 hanging straight down): back of hand faces forward (-X)
    _, _, _, palm_hang, _ = compute_upper_limb_frame(
        side_sign=1.0,
        shoulder_origin=origin,
        upper_len=0.30,
        forearm_len=0.26,
        shoulder_flexion=0.0,
        shoulder_abduction=90.0,
        shoulder_horizontal_adduction=0.0,
        shoulder_axial_rotation=-90.0,
        elbow_flexion=90.0,
        forearm_pronation=0.0,
    )
    assert math.isclose(palm_hang[0], -1.0, abs_tol=1e-6)


def test_aligned_grid_always_includes_endpoints_and_anchors() -> None:
    flex_grid = _aligned_grid(-55.0, 180.0, 15.0)
    assert -55.0 in flex_grid
    assert 0.0 in flex_grid
    assert 90.0 in flex_grid
    assert 180.0 in flex_grid
    assert flex_grid == sorted(set(flex_grid))

    abd_grid = _aligned_grid(-45.0, 180.0, 10.0)
    assert -45.0 in abd_grid
    assert 0.0 in abd_grid
    assert 90.0 in abd_grid
    assert 180.0 in abd_grid

    rot_grid = _aligned_grid(-95.0, 100.0, 10.0)
    assert -95.0 in rot_grid
    assert -90.0 in rot_grid
    assert 0.0 in rot_grid
    assert 90.0 in rot_grid
    assert 100.0 in rot_grid


def test_lut_blocks_dislocated_palm_at_raised_elbow_and_allows_back() -> None:
    human = load_ruleset("human_standard")
    anime = load_ruleset("anime_stylized")

    fast_kw = dict(
        bin_size_deg=10,
        palm_threshold=0.5,
        flexion_step_deg=15.0,
        abduction_step_deg=10.0,
        axial_rotation_step_deg=10.0,
        elbow_step_deg=10.0,
        pronation_step_deg=15.0,
    )
    lut_human = export_2d_arm_lut(human, **fast_kw)
    lut_anime = export_2d_arm_lut(anime, **fast_kw)

    # Hanging straight down (forearm=0) with elbow raised horizontally (upper=90):
    # - Back of hand facing camera is valid in both profiles
    assert _is_allowed(lut_human, 90.0, 0.0, "back") is True
    assert _is_allowed(lut_anime, 90.0, 0.0, "back") is True
    # - Palm facing straight at camera while hanging down is blocked in human_standard;
    #   in anime_stylized [-10, 0) stays blocked and [0, 10) requires large out-of-plane swing.
    assert _is_allowed(lut_human, 90.0, 0.0, "palm") is False
    assert _is_allowed(lut_anime, 90.0, -5.0, "palm") is False
    assert lut_anime["min_out_of_plane_deg"]["palm"]["90"]["0"] >= 20.0
    # - Waving forearm straight up (forearm=170) with palm facing camera is valid in-plane (0 deg)
    assert _is_allowed(lut_human, 90.0, 170.0, "palm") is True
    assert lut_human["min_out_of_plane_deg"]["palm"]["90"]["170"] == 0.0
    # - Near-hanging palm-forward cell (forearm=10) requires significant forward/back swing
    assert lut_human["min_out_of_plane_deg"]["palm"]["90"]["10"] >= 20.0
    # - Back of hand hanging straight down (forearm=0) is achievable flat in frontal plane (0 deg)
    assert lut_human["min_out_of_plane_deg"]["back"]["90"]["0"] == 0.0

    # Stylized profile covers at least as many valid cells as clinical human_standard
    assert lut_anime["stats"]["valid_cells"]["palm"] >= lut_human["stats"]["valid_cells"]["palm"]


def test_lut_step_halving_does_not_add_cells() -> None:
    human = load_ruleset("human_standard")
    coarse = export_2d_arm_lut(
        human,
        bin_size_deg=10,
        palm_threshold=0.5,
        flexion_step_deg=15.0,
        abduction_step_deg=10.0,
        axial_rotation_step_deg=10.0,
        elbow_step_deg=10.0,
        pronation_step_deg=15.0,
    )
    half_pron = export_2d_arm_lut(
        human,
        bin_size_deg=10,
        palm_threshold=0.5,
        flexion_step_deg=15.0,
        abduction_step_deg=10.0,
        axial_rotation_step_deg=10.0,
        elbow_step_deg=10.0,
        pronation_step_deg=7.5,
    )
    for facing in ("palm", "back", "edge"):
        assert _cell_set(half_pron, facing) == _cell_set(coarse, facing)


def test_lut_sampled_valid_poses_pass_canonical_validate() -> None:
    """Verify LUT's fast solver stays consistent with canonical validate()."""
    from anatomy_guard import validate
    from anatomy_guard.adapters.lut_exporter import _axis_bounds, _resolve_optimal_scapula

    rs = load_ruleset("human_standard")
    r_rules = [
        c.extra_params()
        for c in rs.constraints
        if c.enabled
        and c.type == "kinematic_coupling"
        and c.extra_params().get("mode") == "ratio"
        and c.extra_params()["follower"]["joint"] == "scapula"
    ]
    t_rules = [
        c.extra_params()
        for c in rs.constraints
        if c.enabled
        and c.type == "conditional_limit"
        and c.extra_params()["target"]["joint"] == "scapula"
    ]
    up_b = _axis_bounds(rs, "scapula", "upward_rotation", False)
    ti_b = _axis_bounds(rs, "scapula", "posterior_tilt", False)

    for sf, sa, sr, ef, pr in [
        (0.0, 90.0, -75.0, 90.0, 0.0),
        (65.0, 170.0, 30.0, 20.0, 0.0),
        (140.0, 150.0, 40.0, 10.0, 10.0),
        (0.0, 0.0, 0.0, 0.0, -72.0),
    ]:
        scap = _resolve_optimal_scapula(
            s_flex=sf,
            s_abd=sa,
            up_bounds=up_b,
            tilt_bounds=ti_b,
            ratio_rules=r_rules,
            tilt_cond_rules=t_rules,
        )
        assert scap is not None
        rep = validate(
            {
                "schema_version": "0.1.0",
                "joints": {
                    "right_scapula": {"upward_rotation": scap[0], "posterior_tilt": scap[1]},
                    "right_shoulder": {"flexion": sf, "abduction": sa, "axial_rotation": sr},
                    "right_elbow": {"flexion": ef},
                    "right_forearm": {"pronation": pr},
                },
            },
            rs,
        )
        assert rep.passed is True, f"Parity mismatch for {(sf, sa, sr, ef, pr)}: {rep.violations}"


def test_lut_upper_facing_union_and_scoping() -> None:
    rs = load_ruleset("human_standard")
    lut = export_2d_arm_lut(
        rs,
        bin_size_deg=10,
        flexion_step_deg=15.0,
        abduction_step_deg=10.0,
        axial_rotation_step_deg=10.0,
        elbow_step_deg=10.0,
        pronation_step_deg=15.0,
    )
    assert lut["upper_facing_values"] == ["front", "outer", "inner", "back"]
    by_uf = lut["allowed_forearm_ranges_by_upper_facing"]
    oop_uf = lut["min_out_of_plane_deg_by_upper_facing"]

    for facing in ("palm", "back", "edge"):
        union_cells: set[tuple[str, str]] = set()
        for uf in lut["upper_facing_values"]:
            assert facing in by_uf[uf]
            for u_bin, f_map in oop_uf[uf][facing].items():
                for f_bin in f_map:
                    union_cells.add((u_bin, f_bin))
        base_cells = {
            (u_bin, f_bin)
            for u_bin, f_map in lut["min_out_of_plane_deg"][facing].items()
            for f_bin in f_map
        }
        assert union_cells == base_cells

        # Scoping to "front" inner-elbow only must be a strict subset of "any"
        front_cells = {
            (u_bin, f_bin)
            for u_bin, f_map in oop_uf["front"][facing].items()
            for f_bin in f_map
        }
        assert 0 < len(front_cells) < len(base_cells)


def test_lut_exporter_validates_arguments() -> None:
    rs = load_ruleset("human_standard")
    with pytest.raises(ValueError, match="divisor of 180"):
        export_2d_arm_lut(rs, bin_size_deg=7)
    with pytest.raises(ValueError, match="palm_threshold"):
        export_2d_arm_lut(rs, palm_threshold=1.2)


def test_cli_export_lut_writes_compact_json(tmp_path: Path, capsys) -> None:
    out_file = tmp_path / "arm_lut.json"
    code = main(
        [
            "export-lut",
            "-r",
            "human_standard",
            "--bin-size",
            "15",
            "--flexion-step",
            "30",
            "--abduction-step",
            "15",
            "--axial-rotation-step",
            "15",
            "--elbow-step",
            "15",
            "--compact",
            "-o",
            str(out_file),
        ]
    )
    stdout = capsys.readouterr().out
    assert code == 0
    assert "[OK]" in stdout
    assert out_file.is_file()

    payload = json.loads(out_file.read_text(encoding="utf-8"))
    assert payload["ruleset_id"] == "human_standard"
    assert payload["bin_size_deg"] == 15
    assert set(payload["allowed_forearm_ranges"].keys()) == {"palm", "back", "edge"}
    assert set(payload["min_out_of_plane_deg"].keys()) == {"palm", "back", "edge"}
