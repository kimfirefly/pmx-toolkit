"""Shared mesh-slice and bounding-box helpers on plain Python sequences."""

from __future__ import annotations

import hashlib
from pathlib import Path


def sha256(path: str | Path) -> str:
    """Compute the streaming SHA-256 hex digest of a file."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def resolve_reference(path: str | Path, root: str | Path) -> Path:
    """Resolve a PMX path only if it stays inside the given root directory."""
    root_path = Path(root).resolve()
    source = Path(path)
    candidate = (source if source.is_absolute() else root_path / source).resolve()
    try:
        candidate.relative_to(root_path)
    except ValueError as exc:
        raise ValueError("Path must stay inside the allowed root directory") from exc
    if candidate.suffix.lower() != ".pmx":
        raise ValueError("Only .pmx files are allowed")
    if not candidate.is_file():
        raise FileNotFoundError(f"PMX file does not exist: {candidate}")
    return candidate


def mesh_view(model, names: set[str]) -> tuple[list[tuple[float, float, float]],
                                             list[tuple[int, int, int]]]:
    """Extract selected material triangles as positions and local remapped faces."""
    selected_faces: list[tuple[int, int, int]] = []
    total_faces = len(model.faces)
    for material in model.materials:
        if material.name not in names:
            continue
        start = int(material.triangle_start)
        stop = start + int(material.triangle_count)
        if start < 0 or stop > total_faces or start > stop:
            raise ValueError(
                f"Material {material.name!r} triangle range [{start}:{stop}] "
                f"is outside [0:{total_faces}]"
            )
        for tri in model.faces[start:stop]:
            selected_faces.append((int(tri[0]), int(tri[1]), int(tri[2])))

    unique_indices = sorted({idx for tri in selected_faces for idx in tri})
    for idx in unique_indices:
        if idx < 0 or idx >= len(model.vertices):
            raise ValueError(f"Face references vertex index {idx} out of range")
    remap = {old: new for new, old in enumerate(unique_indices)}
    positions = [tuple(model.vertices[i].position) for i in unique_indices]
    faces = [(remap[a], remap[b], remap[c]) for a, b, c in selected_faces]
    return positions, faces


def metric(value, unit: str, method: str, confidence: str = "high") -> dict:
    return {
        "value": None if value is None else float(value),
        "unit": unit,
        "method": method,
        "confidence": confidence if value is not None else "unavailable",
    }


def bounds(vertices):
    if not vertices:
        return None
    positions = [v.position for v in vertices]
    return (
        tuple(min(p[axis] for p in positions) for axis in range(3)),
        tuple(max(p[axis] for p in positions) for axis in range(3)),
    )


def size_ratio(box, axis: int, denominator: float):
    if box is None or denominator is None or denominator <= 0:
        return None
    low, high = box
    return (high[axis] - low[axis]) / denominator


def side_bounds(vertices, center_x: float = 0.0):
    left = [v for v in vertices if v.position[0] < center_x]
    right = [v for v in vertices if v.position[0] >= center_x]
    return bounds(left), bounds(right)
