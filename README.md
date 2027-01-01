# pmx-toolkit

A dependency-free, pure-Python library for reading PMX model containers and running deterministic geometric measurements (cross-sections, boundary loops, contour resampling, bone/mesh ratios, and robust curve aggregation).

- **Zero third-party runtime dependencies**: uses only the Python standard library (`struct`, `math`, `json`, `bisect`, `dataclasses`).
- **Read-only**: never modifies, exports, or converts PMX assets; ships with **no** `.pmx` files, textures, or model-derived data.
- **Pure-Python data types**: meshes, positions, and faces are ordinary lists and tuples of floats/ints, not framework arrays.

## Features

- **PMX 2.0/2.1 binary parsing (header through bones)**
  - Validates magic `PMX `, header byte length (`8`), text encoding flag (UTF-16-LE or UTF-8), and index sizes (`1`, `2`, `4`).
  - Reads model names/comments, vertices (BDEF1, BDEF2, BDEF4, SDEF, and QDEF weight types, additional UV vectors), face indices, texture paths, materials (with toon/sphere/memo layout and per-material triangle ranges), and bones (tail offset or tail bone, inherit flags, fixed/local axes, external parent key, and IK chains with link limits).
  - Returns `PMXModel` with `vertices`, `faces` (`list` of `(i0, i1, i2)` tuples), `textures`, `materials`, `bones`, `height`, and `material_vertices(index)`.
  - Raises `PMXError` (a `ValueError` subclass) with a specific message on bad magic, truncated streams, negative counts or text lengths, non-triangle face index counts, out-of-range vertex indices, inconsistent material triangle totals, or unknown weight types.
- **Mesh views and file helpers** (`pmx_toolkit.geometry`)
  - `mesh_view(model, names)` extracts triangles belonging to named materials and remaps face indices to a compact local vertex list.
  - `resolve_reference(path, root)` resolves a `.pmx` path and rejects paths escaping `root` or non-PMX suffixes; `sha256(path)` computes a streaming file digest.
- **Cross-section and contour kernel** (`pmx_toolkit.section`)
  - `triangle_plane(positions, faces, axis, value)` returns 3D intersection segments where triangles cross an axis-aligned plane (coplanar triangles are skipped).
  - `boundary_loops(faces)` finds simple closed boundary loops and raises `ValueError` on branched/non-manifold boundaries.
  - `resample_closed(points, count)` resamples a closed loop uniformly by arc length, rotates sample 0 to the maximum-X position, and enforces counter-clockwise winding in XY.
  - `p95(values)` and `percentile(values, q)` use linear interpolation (matching the standard default percentile definition).
- **Normalized body, rig, and face summaries**
  - `body_metrics(model, bone_names=None)` computes bone-pair 3D distances (shoulder, waist, stance, upper arm, forearm, thigh, shin) divided by mesh height, plus the Z extent of torso-dominant vertices divided by shoulder bone distance. Missing bones yield `value: None` with `confidence: "unavailable"` rather than guessed substitutes.
  - `rig_metrics(model, joints=None, radius_ratio=0.03)` reports vertex weight-type fractions and aggregate statistics (normalized child-bone-head position, nearby vertex fraction, mean maximum vertex weight) within `radius_ratio * H` of each joint.
  - `face_geometry(model, material_classes=None, center_x=0.0)` and `material_review(...)` compute bounding-box ratios for explicitly named face-skin, eye-white, iris, highlight, and lash material classes. Default material and bone name sets follow standard MMD naming conventions and are fully overridable for English or custom rigs.
- **Robust curve aggregation** (`pmx_toolkit.aggregate.aggregate`)
  - Aggregates synthetic or caller-supplied curve records (`horizontal` rows with `v`, `t`, `x`, `front_z` and optional `lid_edge` `L`/`R` curves) into median curves and quartile ranges (`[p25, p75]`) on a common interpolated `v` grid.
  - Filters by optional `group` and `status`, enforces a configurable `min_samples` for total records, per-`v` coverage, and `lid_edge` curve counts, accepts any shared `lid_edge` point count `N >= 1`, and is a pure function that writes nothing to disk by itself.

## Installation and usage

Requires Python 3.10 or newer. No third-party packages are needed.

From a checkout (run directly from the repository root):

```bash
python -c "import pmx_toolkit; print(pmx_toolkit.__version__)"
```

Or install in editable mode into your own environment:

```bash
python -m pip install -e .
```

### Library API

```python
from pmx_toolkit import (
    parse_pmx, body_metrics, rig_metrics, face_geometry,
    mesh_view, triangle_plane, boundary_loops, resample_closed, aggregate,
)

model = parse_pmx("path/to/model.pmx")
print(model.name, len(model.vertices), len(model.faces), model.height)

body = body_metrics(model)
rig = rig_metrics(model)
face = face_geometry(model, material_classes={"face_skin": {"face"}})

positions, faces = mesh_view(model, {"face"})
segments = triangle_plane(positions, faces, axis=1, value=1.2)  # list of (p0, p1)

# Resample a horizontal cross-section in XY (map X -> X and Z -> Y):
xy_loop = [(p[0], p[2], 0.0) for p in [(0, 0, 0), (2, 0, 0), (2, 0, 2), (0, 0, 2)]]
loop = resample_closed(xy_loop, count=64)

records = [
    {
        "group": "sample_set",
        "status": "ok",
        "horizontal": [{"v": 0.5, "t": [0.5], "x": [-0.5, 0.0, 0.5], "front_z": [0.3, 0.4, 0.3]}],
        "lid_edge": {"L": None, "R": None},
    }
    for _ in range(3)
]
summary = aggregate(records, group="sample_set", v_values=[0.5])
```

### Command line

The module entry point uses subcommands:

```bash
# Structure summary as JSON
python -B -m pmx_toolkit info path/to/model.pmx

# Normalized body/rig/face summaries (--group body|rig|face is repeatable)
python -B -m pmx_toolkit metrics path/to/model.pmx --group body

# Cross-section at Y = 1.2 (optionally filtered by --material NAME)
python -B -m pmx_toolkit section path/to/model.pmx --axis 1 --value 1.2

# Aggregate a JSON list of curve records (writes to stdout unless --output is given)
python -B -m pmx_toolkit aggregate records.json --group sample_set --min-samples 3 --output out.json
```

## Testing

Run the offline unit test suite from the repository root:

```bash
python -B -m unittest discover -s tests -v
```

The suite contains 26 tests and 0 skips. It builds PMX 2.0 binaries entirely in code (`tests/_synth.py`) and writes temporary `.pmx` files only inside `tempfile.TemporaryDirectory()` contexts, which are cleaned up automatically. Temporary test fixtures are never written into the repository.

### CI template

`ci/test.yml` is a ready-to-use GitHub Actions workflow (Python 3.10–3.13 matrix, `permissions: contents: read`, running the `unittest` command above). It is stored under `ci/` so it does not activate by itself; copy it into `.github/workflows/` in your own repository to enable it.

## Bug fixes and generalization relative to the original scripts

- **Decoupling and zero dependencies**: removed cross-directory `sys.path` injection and implicit sibling-module imports (`Reader`, `metric`, `bounds`, etc.) by providing an internal bounds-checked `ByteReader` and shared geometry helpers. Replaced NumPy operations with pure-Python math so the package runs on standard Python alone.
- **Parser hardening**: the original reader accepted negative text lengths silently through Python slicing, did not validate index byte sizes outside struct unpacking, raised generic reshape errors for non-multiple-of-3 face counts, and did not check face vertex indices or material triangle coverage. All are now checked explicitly and reported as `PMXError`.
- **Empty and degenerate meshes**: `PMXModel.height` previously raised `ValueError` on an empty vertex list and now returns `0.0`; `rig_metrics` previously crashed on `min(axis=0)` for empty meshes and divided by zero when height was `0` — both now return well-defined degenerate outputs. Also fixed a coordinate indexing typo in the joint proximity distance calculation.
- **Silent range clipping and duplicate vertices**: `material_vertices` and `mesh_view` now validate material triangle slices explicitly instead of relying on silent slice clipping. `vertices_for` deduplicates vertices shared between multiple matched materials.
- **Configurable naming and honest semantics**: bone pairs, joint definitions, and face material classes are injectable parameters instead of hardcoded module globals. `rig_metrics` labels its output as a locality statistic (maximum per-vertex weight near the child bone head) rather than a skinning-quality score. Bone pair lengths use 3D Euclidean distance.
- **Generalized aggregation**: replaced hardcoded group filtering, hardcoded minimum sample counts, fixed 128-point `lid_edge` shape checks, unsorted `horizontal[0]` `t` lookup, hardcoded identity offsets, and implicit JSON file output with parameterized pure-function behavior (`min_samples`, `group`, `status`, `v_values`, nearest-row `t`, arbitrary common curve length `N`, schema `curve-aggregate/v1`).

## Testing scope & limitations

- **Synthetic-only verification**: all automated tests run exclusively on code-synthesized minimal PMX 2.0 fixtures and analytic geometry (rectangular boxes with known dimensions/perimeters, exact square contours, known 3D bone coordinates, and synthetic JSON curve records). No commercial or third-party models were used for testing, and the package includes no model assets or measured model statistics.
- **Float32 storage precision**: PMX positions and weights are stored as IEEE-754 `float32` on disk. Analytic assertions on parsed geometry therefore use an error tolerance below `1e-5` (typically around `1e-6` to `1e-5` depending on coordinate magnitude).
- **Parser scope**: `parse_pmx` reads and validates the header, model texts, vertices, faces, textures, materials, and bones. It stops after the bone section and intentionally does not parse morphs, display frames, rigid bodies, joints, soft bodies, or texture image contents. Text strings with malformed byte sequences are decoded with replacement characters.
- **Cross-section kernel**: `triangle_plane` intersects axis-aligned planes only and skips coplanar triangles; section segments are returned unordered (perimeters can be summed by segment lengths, while ordered loops must be assembled by the caller). `resample_closed` canonicalizes orientation and start point using the XY projection, so non-XY sections should be projected into XY first.
- **Semantic material and bone matching**: `face_geometry` and `material_review` match material names from configurable sets; automatic name matching is reported as `pending_manual_review` and is not a visual or texture-based verification. Left/right splitting uses `x < center_x` versus `x >= center_x` (default `center_x=0.0`), assuming a roughly X-centered layout. `body_metrics` ratios use 3D bone-pair Euclidean distances, and `stance_width_over_H` measures foot-root bone stance width rather than hip width.

## License and asset rights

This code is released under the MIT License (see `LICENSE`).

- You supply your own PMX model files; copyright and usage terms of any PMX model file belong to its respective model author and distribution terms. You are responsible for complying with those terms when running this tool on a model.
- This package contains **no** third-party model files, textures, screenshots, or model-derived measurement datasets.
- The PMX format belongs to its original specification authors. This project is an independent parser written from format structure knowledge and is not affiliated with or endorsed by the format authors.
