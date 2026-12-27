"""2D non-rectangular polygon envelope evaluator (e.g., Wrist Dart-Thrower's Motion)."""

from __future__ import annotations

import math
from typing import Any

from anatomy_guard.evaluators.base import BOUNDARY_EPS, get_joint_axis_value, round_inward
from anatomy_guard.models import ConstraintSpec, Pose, RuleSet, Violation

_BOUNDARY_EPS = BOUNDARY_EPS


def _closest_point_on_segment(
    px: float, py: float, ax: float, ay: float, bx: float, by: float
) -> tuple[float, float, float]:
    """Return (closest_x, closest_y, squared_distance) from P to segment AB."""
    dx = bx - ax
    dy = by - ay
    seg_len_sq = dx * dx + dy * dy
    if seg_len_sq <= 1e-12:
        return ax, ay, (px - ax) ** 2 + (py - ay) ** 2
    t = ((px - ax) * dx + (py - ay) * dy) / seg_len_sq
    t = max(0.0, min(1.0, t))
    cx = ax + t * dx
    cy = ay + t * dy
    return cx, cy, (px - cx) ** 2 + (py - cy) ** 2


def _point_in_or_on_polygon(
    px: float, py: float, vertices: list[tuple[float, float]]
) -> bool:
    """Determine if (px, py) lies inside or within _BOUNDARY_EPS of a simple 2D polygon."""
    n = len(vertices)
    for i in range(n):
        ax, ay = vertices[i]
        bx, by = vertices[(i + 1) % n]
        _, _, dist_sq = _closest_point_on_segment(px, py, ax, ay, bx, by)
        if dist_sq <= _BOUNDARY_EPS * _BOUNDARY_EPS:
            return True

    inside = False
    j = n - 1
    for i in range(n):
        xi, yi = vertices[i]
        xj, yj = vertices[j]
        intersects = ((yi > py) != (yj > py)) and (
            px < (xj - xi) * (py - yi) / (yj - yi) + xi
        )
        if intersects:
            inside = not inside
        j = i
    return inside


def _nearest_point_on_polygon(
    px: float, py: float, vertices: list[tuple[float, float]]
) -> tuple[float, float]:
    """Project an exterior point onto the closest edge point of the polygon."""
    best_x, best_y = vertices[0]
    best_dist_sq = math.inf
    n = len(vertices)
    for i in range(n):
        ax, ay = vertices[i]
        bx, by = vertices[(i + 1) % n]
        cx, cy, dist_sq = _closest_point_on_segment(px, py, ax, ay, bx, by)
        if dist_sq < best_dist_sq:
            best_dist_sq = dist_sq
            best_x, best_y = cx, cy
    return best_x, best_y


def _vertical_slice_bounds(
    x: float, vertices: list[tuple[float, float]]
) -> tuple[float, float] | None:
    """Compute [y_min, y_max] where vertical line X=x intersects polygon edges."""
    ys: list[float] = []
    n = len(vertices)
    for i in range(n):
        ax, ay = vertices[i]
        bx, by = vertices[(i + 1) % n]
        if abs(bx - ax) <= 1e-12:
            if abs(x - ax) <= _BOUNDARY_EPS:
                ys.extend((ay, by))
            continue
        if (ax <= x <= bx) or (bx <= x <= ax):
            t = (x - ax) / (bx - ax)
            ys.append(ay + t * (by - ay))
    if not ys:
        return None
    return min(ys), max(ys)


def _horizontal_slice_bounds(
    y: float, vertices: list[tuple[float, float]]
) -> tuple[float, float] | None:
    """Compute [x_min, x_max] where horizontal line Y=y intersects polygon edges."""
    xs: list[float] = []
    n = len(vertices)
    for i in range(n):
        ax, ay = vertices[i]
        bx, by = vertices[(i + 1) % n]
        if abs(by - ay) <= 1e-12:
            if abs(y - ay) <= _BOUNDARY_EPS:
                xs.extend((ax, bx))
            continue
        if (ay <= y <= by) or (by <= y <= ay):
            t = (y - ay) / (by - ay)
            xs.append(ax + t * (bx - ax))
    if not xs:
        return None
    return min(xs), max(xs)


class PolygonEnvelopeEvaluator:
    """Evaluates whether a coupled 2-axis pose lies inside a 2D anatomical polygon."""

    constraint_type = "polygon_envelope"

    def evaluate(
        self,
        pose: Pose,
        constraint: ConstraintSpec,
        side_prefix: str,
        ruleset: RuleSet,
    ) -> list[Violation]:
        params = constraint.extra_params()
        x_ref: dict[str, str] = params["x_axis"]
        y_ref: dict[str, str] = params["y_axis"]
        raw_vertices: list[list[Any]] = params["vertices"]
        strategy: str = str(params.get("clamp_strategy", "nearest_point"))

        x_val = get_joint_axis_value(pose, side_prefix, x_ref["joint"], x_ref["axis"])
        y_val = get_joint_axis_value(pose, side_prefix, y_ref["joint"], y_ref["axis"])
        if x_val is None or y_val is None:
            return []

        vertices = [(float(v[0]), float(v[1])) for v in raw_vertices]
        if _point_in_or_on_polygon(x_val, y_val, vertices):
            return []

        x_joint = f"{side_prefix}{x_ref['joint']}" if side_prefix else x_ref["joint"]
        y_joint = f"{side_prefix}{y_ref['joint']}" if side_prefix else y_ref["joint"]

        xs = [v[0] for v in vertices]
        ys = [v[1] for v in vertices]

        # Determine target corrected point (sx, sy)
        sx, sy = _nearest_point_on_polygon(x_val, y_val, vertices)
        if strategy == "y_only":
            clamped_x = max(min(xs), min(max(xs), x_val))
            y_bounds = _vertical_slice_bounds(clamped_x, vertices)
            if y_bounds is not None:
                sx = clamped_x
                sy = max(y_bounds[0], min(y_bounds[1], y_val))
        elif strategy == "x_only":
            clamped_y = max(min(ys), min(max(ys), y_val))
            x_bounds = _horizontal_slice_bounds(clamped_y, vertices)
            if x_bounds is not None:
                sy = clamped_y
                sx = max(x_bounds[0], min(x_bounds[1], x_val))

        x_slice = _horizontal_slice_bounds(sy, vertices) or (min(xs), max(xs))
        y_slice = _vertical_slice_bounds(sx, vertices) or (min(ys), max(ys))

        violations: list[Violation] = []
        rationale = constraint.rationale or constraint.description

        if abs(sx - x_val) > _BOUNDARY_EPS:
            violations.append(
                Violation(
                    rule_id=constraint.id,
                    rule_type=self.constraint_type,
                    severity=constraint.severity,
                    joint=x_joint,
                    axis=x_ref["axis"],
                    actual=x_val,
                    allowed_range=(round(x_slice[0], 4), round(x_slice[1], 4)),
                    suggested_value=round_inward(sx, x_slice[0], x_slice[1]),
                    message=(
                        f"({x_joint}.{x_ref['axis']}={x_val:.2f}, "
                        f"{y_joint}.{y_ref['axis']}={y_val:.2f}) falls outside the "
                        f"2D anatomical envelope; adjust {x_joint}.{x_ref['axis']} "
                        f"toward {sx:.2f} deg."
                    ),
                    rationale=rationale,
                )
            )

        if abs(sy - y_val) > _BOUNDARY_EPS:
            violations.append(
                Violation(
                    rule_id=constraint.id,
                    rule_type=self.constraint_type,
                    severity=constraint.severity,
                    joint=y_joint,
                    axis=y_ref["axis"],
                    actual=y_val,
                    allowed_range=(round(y_slice[0], 4), round(y_slice[1], 4)),
                    suggested_value=round_inward(sy, y_slice[0], y_slice[1]),
                    message=(
                        f"({x_joint}.{x_ref['axis']}={x_val:.2f}, "
                        f"{y_joint}.{y_ref['axis']}={y_val:.2f}) falls outside the "
                        f"2D anatomical envelope; adjust {y_joint}.{y_ref['axis']} "
                        f"toward {sy:.2f} deg."
                    ),
                    rationale=rationale,
                )
            )

        return violations
