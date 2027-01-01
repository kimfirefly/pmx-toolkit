"""Aggregate compatible curve-measurement records into robust median envelopes.

This module is a pure function library: it never touches model files, never
injects hardcoded character parameters, and writes nothing to disk by itself.
"""

from __future__ import annotations

from bisect import bisect_right
import math

from .section import percentile

SCHEMA = "curve-aggregate/v1"


def _interp_scalar(xs: list[float], ys: list[float], target: float) -> float:
    if target <= xs[0]:
        return ys[0]
    if target >= xs[-1]:
        return ys[-1]
    idx = min(max(bisect_right(xs, target) - 1, 0), len(xs) - 2)
    span = xs[idx + 1] - xs[idx]
    if span == 0.0:
        return ys[idx]
    ratio = (target - xs[idx]) / span
    return ys[idx] + ratio * (ys[idx + 1] - ys[idx])


def _interp_rows(rows: list[dict], key: str, v: float, cols: int) -> list[float]:
    v_values = []
    for row in rows:
        if len(row[key]) != cols:
            raise ValueError(f"Row column count {len(row[key])} does not match expected {cols}")
        v_values.append(float(row["v"]))
    return [
        _interp_scalar(v_values, [float(row[key][col]) for row in rows], v)
        for col in range(cols)
    ]


def _median_columns(vectors: list[list[float]]) -> list[float]:
    cols = len(vectors[0])
    result = []
    for col in range(cols):
        ordered = sorted(vec[col] for vec in vectors)
        n = len(ordered)
        mid = n // 2
        result.append(float(ordered[mid]) if n % 2 else (ordered[mid - 1] + ordered[mid]) / 2.0)
    return result


def _percentile_columns(vectors: list[list[float]], q: float) -> list[float]:
    cols = len(vectors[0])
    return [
        percentile([vec[col] for vec in vectors], q)
        for col in range(cols)
    ]


def _build_v_grid(v_start: float, v_stop: float, v_step: float) -> list[float]:
    if v_step <= 0:
        raise ValueError("v_step must be positive")
    if v_stop < v_start:
        raise ValueError("v_stop must be >= v_start")
    count = int(math.floor((v_stop - v_start) / v_step + 1e-9)) + 1
    return [round(v_start + i * v_step, 12) for i in range(count)]


def aggregate(records, group: str | None = None, status: str | None = "ok",
              min_samples: int = 3, v_start: float = 0.025, v_stop: float = 0.975,
              v_step: float = 0.0025, v_values=None) -> dict:
    """Aggregate records sharing optional ``group`` and ``status`` filters.

    Each record provides ``horizontal``: a list of rows ``{"v", "t", "x",
    "front_z"}`` plus optional ``lid_edge``: ``{"L": curve|None, "R": curve|None}``.
    Returns a pure dictionary using schema ``curve-aggregate/v1``.
    """
    if min_samples < 1:
        raise ValueError("min_samples must be >= 1")

    valid = [
        record for record in records
        if (group is None or record.get("group") == group)
        and (status is None or record.get("status") == status)
    ]
    if len(valid) < min_samples:
        raise ValueError(
            f"Need at least {min_samples} valid records (group={group!r}, status={status!r}); "
            f"got {len(valid)}"
        )

    grid = [float(v) for v in v_values] if v_values is not None else _build_v_grid(v_start, v_stop, v_step)
    sorted_per_record = []
    for record in valid:
        rows = sorted(record["horizontal"], key=lambda row: row["v"])
        if not rows:
            raise ValueError("Record horizontal curve must contain at least one row")
        row_cols = len(rows[0]["x"])
        for row in rows:
            if len(row["x"]) != row_cols or len(row["front_z"]) != row_cols:
                raise ValueError("x and front_z must have consistent non-zero column counts")
        sorted_per_record.append(rows)

    horizontal = []
    for v in grid:
        x_samples = []
        z_samples = []
        contributing_rows = []
        cols = None
        for rows in sorted_per_record:
            row_cols = len(rows[0]["x"])
            v_values_row = [float(row["v"]) for row in rows]
            v_min, v_max = v_values_row[0], v_values_row[-1]
            if v < v_min - 1e-9 or v > v_max + 1e-9:
                continue
            if cols is None:
                cols = row_cols
            elif row_cols != cols:
                raise ValueError("All contributing records must share the same curve width")
            x_samples.append(_interp_rows(rows, "x", v, row_cols))
            z_samples.append(_interp_rows(rows, "front_z", v, row_cols))
            contributing_rows.append(rows)

        if len(x_samples) < min_samples or cols is None:
            continue
        candidate_rows = [row for rows in contributing_rows for row in rows]
        nearest_ref = min(candidate_rows, key=lambda row: (abs(row["v"] - v), row["v"]))
        horizontal.append({
            "v": float(v),
            "t": nearest_ref["t"],
            "x": _median_columns(x_samples),
            "front_z": _median_columns(z_samples),
            "x_iqr": [_percentile_columns(x_samples, 25), _percentile_columns(x_samples, 75)],
            "front_z_iqr": [
                _percentile_columns(z_samples, 25),
                _percentile_columns(z_samples, 75),
            ],
            "sample_count": len(x_samples),
        })

    lid_edge = {}
    for side in ("L", "R"):
        curves = []
        for record in valid:
            lid = record.get("lid_edge") or {}
            curve = lid.get(side)
            if curve is not None:
                curves.append(curve)
        shape_ok = False
        if len(curves) >= min_samples:
            first_len = len(curves[0])
            shape_ok = (
                first_len >= 1
                and all(
                    len(c) == first_len and all(len(pt) == 3 for pt in c)
                    for c in curves
                )
            )
        if shape_ok:
            point_count = len(curves[0])
            points_out = []
            p25_out = []
            p75_out = []
            for point_index in range(point_count):
                samples = [curve[point_index] for curve in curves]
                points_out.append(_median_columns(samples))
                p25_out.append(_percentile_columns(samples, 25))
                p75_out.append(_percentile_columns(samples, 75))
            lid_edge[side] = {
                "points": points_out,
                "iqr": [p25_out, p75_out],
                "sample_count": len(curves),
            }
        else:
            lid_edge[side] = None

    groups = {record.get("group") for record in valid}
    resolved_group = group if group is not None else (next(iter(groups)) if len(groups) == 1 else None)
    return {
        "schema": SCHEMA,
        "group": resolved_group,
        "sample_count": len(valid),
        "horizontal": horizontal,
        "lid_edge": lid_edge,
    }
