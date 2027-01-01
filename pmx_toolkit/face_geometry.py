"""Face and eye-region bounding-box summaries from explicit material classes."""

from __future__ import annotations

from .geometry import bounds, metric, side_bounds, size_ratio

FACE_SKIN = {"颜", "顔", "顏", "脸", "面", "面1"}
EYE_WHITE = {"白目", "目白", "眼白"}
IRIS = {"目", "眼睛"}
HIGHLIGHT = {"目光", "目光2", "星目", "目星"}
LASH = {"睫", "睫眉", "睫毛"}
UNCLASSIFIED_EYE_LAYERS = {"瞳", "目2", "眼睛1"}

DEFAULT_MATERIAL_CLASSES = {
    "face_skin": FACE_SKIN,
    "eye_white": EYE_WHITE,
    "iris": IRIS,
    "highlight": HIGHLIGHT,
    "lash": LASH,
}


def vertices_for(model, names: set[str]) -> list:
    indices = set()
    for index, material in enumerate(model.materials):
        if material.name in names:
            indices.update(model.material_vertices(index))
    return [model.vertices[i] for i in sorted(indices)]


def mean_side_ratio(vertices, center_x: float = 0.0):
    ratios = []
    for side in side_bounds(vertices, center_x=center_x):
        if side is None:
            continue
        low, high = side
        height = high[1] - low[1]
        if height > 0:
            ratios.append((high[0] - low[0]) / height)
    return sum(ratios) / len(ratios) if ratios else None


def material_review(model, material_classes: dict | None = None,
                    unclassified: set | None = None) -> dict:
    classes = DEFAULT_MATERIAL_CLASSES if material_classes is None else material_classes
    extra_names = UNCLASSIFIED_EYE_LAYERS if unclassified is None else unclassified
    return {
        "review_state": "pending_manual_review",
        "matched_materials": {
            label: [material.name for material in model.materials if material.name in names]
            for label, names in classes.items()
        },
        "unclassified_eye_layers": [
            material.name for material in model.materials if material.name in extra_names
        ],
        "note": (
            "Only explicitly named skin, eye-white, iris, highlight, and lash material "
            "classes are matched; automatic name matching is not a visual review."
        ),
    }


def face_geometry(model, material_classes: dict | None = None,
                  center_x: float = 0.0) -> dict:
    classes = {**DEFAULT_MATERIAL_CLASSES, **(material_classes or {})}
    face = vertices_for(model, set(classes["face_skin"]))
    white = vertices_for(model, set(classes["eye_white"]))
    iris = vertices_for(model, set(classes["iris"]))
    highlight_layers = sum(
        1 for material in model.materials if material.name in classes["highlight"]
    )
    face_box = bounds(face)
    iris_box = bounds(iris)
    h = model.height
    status = "ok" if face_box and iris_box and white else "partial"
    face_width = size_ratio(face_box, 0, 1.0)
    iris_center_y = None
    iris_spacing = None
    if face_box and iris_box:
        iris_center_y = (iris_box[0][1] + iris_box[1][1]) / 2
        centers = []
        for side in side_bounds(iris, center_x=center_x):
            if side is not None:
                centers.append((side[0][0] + side[1][0]) / 2)
        if len(centers) == 2:
            iris_spacing = abs(centers[1] - centers[0])
    eye_height = None
    if face_box and iris_center_y is not None:
        face_height = face_box[1][1] - face_box[0][1]
        if face_height > 0:
            eye_height = (iris_center_y - face_box[0][1]) / face_height
    return {
        "status": status,
        "face_width_over_H": metric(
            size_ratio(face_box, 0, h), "ratio", "Face-skin bounding box width / mesh height"
        ),
        "face_height_over_H": metric(
            size_ratio(face_box, 1, h), "ratio", "Face-skin bounding box height / mesh height"
        ),
        "face_depth_over_width": metric(
            size_ratio(face_box, 2, face_width) if face_width else None,
            "ratio",
            "Face-skin bounding box depth / face width",
        ),
        "iris_spacing_over_face_width": metric(
            iris_spacing / face_width if iris_spacing is not None and face_width else None,
            "ratio",
            "Distance between left and right iris bounding-box centers / face width",
        ),
        "eye_white_width_height_ratio": metric(
            mean_side_ratio(white, center_x=center_x),
            "ratio",
            "Mean of per-side eye-white bounding-box width/height ratios",
        ),
        "eye_center_height_in_face": metric(
            eye_height,
            "ratio",
            "Iris bounding-box center Y position normalized within face bounding box",
        ),
        "highlight_material_layers": metric(
            highlight_layers,
            "count",
            "Number of matched highlight material slots (not a count of painted spots)",
        ),
    }
