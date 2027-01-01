"""Pure-Python triangle-plane intersections, boundary loops, and contour resampling."""

from __future__ import annotations

from bisect import bisect_right
from collections import Counter, defaultdict
import math

Point3 = tuple[float, float, float]


def _point_close(first: Point3, second: Point3, atol: float, rtol: float = 0.0) -> bool:
    return all(
        abs(first[i] - second[i]) <= atol + rtol * abs(second[i])
        for i in range(3)
    )


def triangle_plane(positions, faces, axis: int, value: float) -> list[tuple[Point3, Point3]]:
    """Return 3D line segments where triangles cross the plane coord[axis] == value.

    Coplanar triangles (all three vertices on the plane) do not define a unique
    section edge and are skipped.
    """
    if axis not in (0, 1, 2):
        raise ValueError("Section axis must be 0, 1, or 2")
    points = [tuple(float(c) for c in p) for p in positions]
    tolerance = 1e-10
    segments: list[tuple[Point3, Point3]] = []

    for face in faces:
        triangle = [points[int(face[i])] for i in range(3)]
        distances = [p[axis] - value for p in triangle]
        intersections: list[Point3] = []

        for index in range(3):
            if abs(distances[index]) <= tolerance:
                intersections.append(triangle[index])

        for first, second in ((0, 1), (1, 2), (2, 0)):
            d0 = distances[first]
            d1 = distances[second]
            if (d0 < -tolerance and d1 > tolerance) or (
                d0 > tolerance and d1 < -tolerance
            ):
                ratio = d0 / (d0 - d1)
                intersections.append(
                    tuple(
                        triangle[first][axis_i]
                        + ratio * (triangle[second][axis_i] - triangle[first][axis_i])
                        for axis_i in range(3)
                    )
                )

        unique: list[Point3] = []
        for point in intersections:
            if not any(_point_close(point, other, tolerance) for other in unique):
                unique.append(point)
        if len(unique) == 2:
            segments.append((unique[0], unique[1]))

    return segments


def _edge_key(first: int, second: int) -> tuple[int, int]:
    return (first, second) if first < second else (second, first)


def boundary_loops(faces) -> list[list[int]]:
    """Extract simple closed boundary loops of vertex indices (edge count == 1)."""
    edge_counts = Counter()
    for face in faces:
        indices = [int(face[i]) for i in range(3)]
        for first, second in (
            (indices[0], indices[1]),
            (indices[1], indices[2]),
            (indices[2], indices[0]),
        ):
            edge_counts[_edge_key(first, second)] += 1

    remaining = {edge for edge, count in edge_counts.items() if count == 1}
    if not remaining:
        return []

    adjacency = defaultdict(set)
    for first, second in remaining:
        adjacency[first].add(second)
        adjacency[second].add(first)
    if any(len(neighbors) != 2 for neighbors in adjacency.values()):
        raise ValueError("Boundary is not a set of simple loops (non-manifold vertex or branch)")

    loops: list[list[int]] = []
    while remaining:
        start = min(remaining)[0]
        current = start
        loop = [start]

        while True:
            candidates = sorted(
                neighbor
                for neighbor in adjacency[current]
                if _edge_key(current, neighbor) in remaining
            )
            if not candidates:
                if current != start:
                    raise ValueError("Boundary chain did not close into a simple loop")
                break

            following = candidates[0]
            remaining.remove(_edge_key(current, following))
            if following == start:
                if len(loop) < 3:
                    raise ValueError("Boundary loop has fewer than 3 vertices")
                break
            if following in loop:
                raise ValueError("Boundary self-intersects by revisiting a vertex")
            loop.append(following)
            current = following

        loops.append(loop)

    return loops


def _interp_targets(source: list[Point3], targets: list[float]) -> list[Point3]:
    segments = [
        tuple(source[(i + 1) % len(source)][axis] - source[i][axis] for axis in range(3))
        for i in range(len(source))
    ]
    lengths = [math.sqrt(sum(c * c for c in seg)) for seg in segments]
    perimeter = sum(lengths)
    if perimeter <= 1e-12:
        raise ValueError("Cannot resample a zero-perimeter loop")

    cumulative = [0.0]
    for length in lengths:
        cumulative.append(cumulative[-1] + length)
    closed = list(source) + [source[0]]

    sampled: list[Point3] = []
    for target in targets:
        idx = min(max(bisect_right(cumulative, target) - 1, 0), len(source) - 1)
        seg_len = lengths[idx]
        if seg_len == 0.0:
            ratio = 0.0
        else:
            ratio = (target - cumulative[idx]) / seg_len
            ratio = min(max(ratio, 0.0), 1.0)
        sampled.append(
            tuple(
                closed[idx][axis] + ratio * (closed[idx + 1][axis] - closed[idx][axis])
                for axis in range(3)
            )
        )
    return sampled


def resample_closed(points, count: int = 128) -> list[Point3]:
    """Resample a closed 3D loop uniformly by arc length.

    The output is rotated so sample 0 sits at the maximum X coordinate and its
    XY projection winds counter-clockwise (positive signed area).
    """
    if count < 1:
        raise ValueError("Sample count must be positive")
    source = [tuple(float(c) for c in p) for p in points]
    if len(source) > 1 and _point_close(source[0], source[-1], 1e-8, 1e-5):
        source = source[:-1]
    if len(source) < 3:
        raise ValueError("Closed loop needs at least three distinct vertices")

    perimeter = sum(
        math.dist(source[i], source[(i + 1) % len(source)]) for i in range(len(source))
    )
    if perimeter <= 1e-12:
        raise ValueError("Cannot resample a zero-perimeter loop")
    targets = [perimeter * i / count for i in range(count)]
    sampled = _interp_targets(source, targets)

    start = max(range(len(sampled)), key=lambda i: sampled[i][0])
    sampled = sampled[start:] + sampled[:start]
    signed_area = 0.0
    for i in range(len(sampled)):
        nxt = sampled[(i + 1) % len(sampled)]
        signed_area += sampled[i][0] * nxt[1] - nxt[0] * sampled[i][1]
    signed_area *= 0.5
    if signed_area < 0.0:
        sampled = [sampled[0]] + sampled[:0:-1]
    return sampled


def percentile(values, q: float) -> float:
    """Linear-interpolated percentile (q in [0, 100]), matching NumPy default."""
    ordered = sorted(float(v) for v in values)
    if not ordered:
        raise ValueError("Cannot compute percentile of an empty sequence")
    if not 0.0 <= q <= 100.0:
        raise ValueError("Percentile q must lie in [0, 100]")
    rank = (len(ordered) - 1) * (q / 100.0)
    low = int(math.floor(rank))
    high = min(low + 1, len(ordered) - 1)
    frac = rank - low
    return ordered[low] + (ordered[high] - ordered[low]) * frac


def p95(values) -> float:
    return round(percentile(values, 95), 12)
