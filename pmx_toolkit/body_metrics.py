"""Bone-pair distances and torso depth ratios normalized by mesh height."""

from __future__ import annotations

import math

from .geometry import metric

DEFAULT_BONE_NAMES = {
    "torso": ("上半身", "上半身2"),
    "shoulder_left": "左肩",
    "shoulder_right": "右肩",
    "waist_left": "左腰",
    "waist_right": "右腰",
    "stance_left": "左足",
    "stance_right": "右足",
    "upper_arm_left": "左腕",
    "elbow_left": "左ひじ",
    "wrist_left": "左手首",
    "foot_left": "左足",
    "knee_left": "左ひざ",
    "ankle_left": "左足首",
}


def bone_map(model) -> dict:
    return {bone.name: bone for bone in model.bones}


def distance(bones: dict, left: str, right: str):
    if left not in bones or right not in bones:
        return None
    a = bones[left].position
    b = bones[right].position
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))


def pair_distance(bones: dict, left: str, right: str):
    return distance(bones, left, right)


def body_metrics(model, bone_names: dict | None = None) -> dict:
    names = {**DEFAULT_BONE_NAMES, **(bone_names or {})}
    bones = bone_map(model)
    h = model.height

    def ratio(value, label):
        return metric(value / h if value is not None and h > 0 else None, "ratio", label)

    torso_vertices = []
    torso_names = set(names["torso"])
    for vertex in model.vertices:
        if vertex.bone_indices and vertex.weights:
            pairs = list(zip(vertex.weights, vertex.bone_indices))
            dominant = max(pairs, key=lambda pair: pair[0])[1]
            if 0 <= dominant < len(model.bones) and model.bones[dominant].name in torso_names:
                torso_vertices.append(vertex.position)
    shoulder_width = pair_distance(bones, names["shoulder_left"], names["shoulder_right"])
    torso_depth = None
    if torso_vertices and shoulder_width:
        zs = [p[2] for p in torso_vertices]
        torso_depth = (max(zs) - min(zs)) / shoulder_width
    return {
        "shoulder_width_over_H": ratio(
            shoulder_width, "Left-right shoulder bone distance / mesh height"
        ),
        "hip_width_over_H": ratio(
            pair_distance(bones, names["waist_left"], names["waist_right"]),
            "Left-right waist bone distance / mesh height; unavailable if waist bones missing",
        ),
        "stance_width_over_H": ratio(
            pair_distance(bones, names["stance_left"], names["stance_right"]),
            "Left-right foot root bone distance / mesh height (stance width, not hip width)",
        ),
        "upper_arm_over_H": ratio(
            distance(bones, names["upper_arm_left"], names["elbow_left"]),
            "Left upper arm bone length (upper-arm bone to elbow bone) / mesh height",
        ),
        "forearm_over_H": ratio(
            distance(bones, names["elbow_left"], names["wrist_left"]),
            "Left forearm bone length (elbow bone to wrist bone) / mesh height",
        ),
        "thigh_over_H": ratio(
            distance(bones, names["foot_left"], names["knee_left"]),
            "Left thigh bone length (upper-leg root bone to knee bone) / mesh height",
        ),
        "shin_over_H": ratio(
            distance(bones, names["knee_left"], names["ankle_left"]),
            "Left shin bone length (knee bone to ankle bone) / mesh height",
        ),
        "torso_depth_over_shoulder_width": metric(
            torso_depth,
            "ratio",
            "Z extent of torso-dominant vertices / shoulder bone distance",
            "medium",
        ),
    }
