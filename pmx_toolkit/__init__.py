"""pmx-toolkit: dependency-free PMX binary parser and geometric measurement tools."""

from .aggregate import SCHEMA, aggregate
from .body_metrics import body_metrics, bone_map, distance, pair_distance
from .face_geometry import face_geometry, material_review
from .geometry import bounds, mesh_view, metric, resolve_reference, sha256, side_bounds, size_ratio
from .parser import Bone, Material, PMXModel, Vertex, parse_pmx, parse_pmx_bytes
from .reader import PMXError
from .rig_metrics import rig_metrics
from .section import boundary_loops, p95, percentile, resample_closed, triangle_plane

__version__ = "0.1.0"

__all__ = [
    "Bone",
    "Material",
    "PMXError",
    "PMXModel",
    "SCHEMA",
    "Vertex",
    "aggregate",
    "body_metrics",
    "bone_map",
    "boundary_loops",
    "bounds",
    "distance",
    "face_geometry",
    "material_review",
    "mesh_view",
    "metric",
    "p95",
    "pair_distance",
    "parse_pmx",
    "parse_pmx_bytes",
    "percentile",
    "resolve_reference",
    "resample_closed",
    "rig_metrics",
    "sha256",
    "side_bounds",
    "size_ratio",
    "triangle_plane",
]
