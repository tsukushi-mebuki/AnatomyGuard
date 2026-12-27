"""Unit and CLI tests for the 2D arm pose lookup table (LUT) exporter."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from anatomy_guard import load_ruleset
from anatomy_guard.adapters.lut_exporter import export_2d_arm_lut
from anatomy_guard.cli import main
from anatomy_guard.evaluators.self_collision import compute_upper_limb_frame


def _is_allowed(lut: dict, upper_deg: float, forearm_deg: float, facing: str) -> bool:
    step = lut["bin_size_deg"]
    clamped = max(-180.0, min(180.0 - step, upper_deg))
    u_bin = int(math.floor(clamped / step) * step)
    ranges = lut["allowed_forearm_ranges"][facing].get(str(u_bin), [])
    return any(lo <= forearm_deg <= hi for lo, hi in ranges)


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


def test_lut_blocks_dislocated_palm_at_raised_elbow_and_allows_back() -> None:
    human = load_ruleset("human_standard")
    anime = load_ruleset("anime_stylized")

    lut_human = export_2d_arm_lut(human, bin_size_deg=10, palm_threshold=0.5)
    lut_anime = export_2d_arm_lut(anime, bin_size_deg=10, palm_threshold=0.5)

    # Hanging straight down (forearm=0) with elbow raised horizontally (upper=90):
    # - Back of hand facing camera is valid in both profiles
    assert _is_allowed(lut_human, 90.0, 0.0, "back") is True
    assert _is_allowed(lut_anime, 90.0, 0.0, "back") is True
    # - Palm facing straight at camera is anatomically impossible in both profiles
    assert _is_allowed(lut_human, 90.0, 0.0, "palm") is False
    assert _is_allowed(lut_anime, 90.0, 0.0, "palm") is False
    # - Waving forearm straight up (forearm=170) with palm facing camera is valid
    assert _is_allowed(lut_human, 90.0, 170.0, "palm") is True

    # Stylized profile covers at least as many valid cells as clinical human_standard
    assert lut_anime["stats"]["valid_cells"]["palm"] >= lut_human["stats"]["valid_cells"]["palm"]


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
