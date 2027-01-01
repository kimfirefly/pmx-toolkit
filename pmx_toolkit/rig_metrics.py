"""Aggregate summaries of joint neighborhoods and vertex weight types."""

from __future__ import annotations

from collections import Counter
import math

DEFAULT_JOINTS = {
    "left_shoulder": ("左肩", "左腕"),
    "left_elbow": ("左腕", "左ひじ"),
    "left_wrist": ("左ひじ", "左手首"),
    "left_hip": ("下半身", "左足"),
    "left_knee": ("左足", "左ひざ"),
    "left_ankle": ("左ひざ", "左足首"),
}


def _norm3(vec) -> float:
    return math.sqrt(sum(component * component for component in vec))


def rig_metrics(model, joints: dict | None = None, radius_ratio: float = 0.03) -> dict:
    if radius_ratio < 0:
        raise ValueError("radius_ratio must be non-negative")
    joint_defs = DEFAULT_JOINTS if joints is None else joints
    bone_by_name = {bone.name: bone for bone in model.bones}
    counts = Counter(v.weight_type for v in model.vertices)
    total = len(model.vertices)
    fractions = {str(key): value / total for key, value in sorted(counts.items())} if total else {}

    if total:
        positions = [vertex.position for vertex in model.vertices]
        low = [min(p[axis] for p in positions) for axis in range(3)]
        high = [max(p[axis] for p in positions) for axis in range(3)]
        origin = [(low[0] + high[0]) / 2, low[1], (low[2] + high[2]) / 2]
    else:
        origin = [0.0, 0.0, 0.0]
    height = model.height

    result_joints = {}
    for label, pair in joint_defs.items():
        parent_name, child_name = pair
        if parent_name not in bone_by_name or child_name not in bone_by_name:
            result_joints[label] = {"available": False}
            continue
        child = bone_by_name[child_name].position
        if total == 0 or height <= 0:
            result_joints[label] = {
                "available": True,
                "position_over_H": None,
                "blend_vertex_fraction": 0.0 if total == 0 else None,
                "mean_dominant_weight_near_joint": None,
                "method": "Degenerate bounding box (empty mesh or zero height)",
            }
            continue
        radius = height * radius_ratio
        nearby = []
        for vertex in model.vertices:
            delta = [vertex.position[axis] - child[axis] for axis in range(3)]
            if _norm3(delta) <= radius:
                nearby.append(max(vertex.weights) if vertex.weights else 1.0)
        result_joints[label] = {
            "available": True,
            "position_over_H": [(child[i] - origin[i]) / height for i in range(3)],
            "blend_vertex_fraction": len(nearby) / total,
            "mean_dominant_weight_near_joint": (
                sum(nearby) / len(nearby) if nearby else None
            ),
            "method": (
                f"Aggregate over vertices within {radius_ratio}H of the child bone head; "
                "dominant weight is a locality statistic, not a skinning quality score"
            ),
        }
    return {"weight_type_fraction": fractions, "joints": result_joints}
