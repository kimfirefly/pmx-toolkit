import contextlib
import hashlib
import io
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest

from pmx_toolkit import (
    body_metrics,
    bounds,
    face_geometry,
    material_review,
    mesh_view,
    metric,
    parse_pmx,
    resolve_reference,
    rig_metrics,
    sha256,
    side_bounds,
    size_ratio,
)
from pmx_toolkit.cli import main as cli_main

from _synth import bone, box_geometry, make_pmx_bytes, material, vertex


def make_vertex_obj(pos):
    return SimpleNamespace(position=tuple(pos))


class GeometryHelpersTests(unittest.TestCase):
    def test_mesh_view_material_selection_and_remap(self):
        model = SimpleNamespace(
            vertices=[make_vertex_obj((float(i), float(i + 1), float(i + 2))) for i in range(6)],
            faces=[(0, 1, 2), (2, 3, 4), (4, 5, 0)],
            materials=[
                SimpleNamespace(name="first", triangle_start=0, triangle_count=1),
                SimpleNamespace(name="target", triangle_start=1, triangle_count=1),
                SimpleNamespace(name="last", triangle_start=2, triangle_count=1),
            ],
        )
        positions, faces = mesh_view(model, {"target", "last"})
        self.assertEqual(positions, [
            (0.0, 1.0, 2.0), (2.0, 3.0, 4.0), (3.0, 4.0, 5.0),
            (4.0, 5.0, 6.0), (5.0, 6.0, 7.0),
        ])
        self.assertEqual(faces, [(1, 2, 3), (3, 4, 0)])
        empty_pos, empty_faces = mesh_view(model, {"absent"})
        self.assertEqual(empty_pos, [])
        self.assertEqual(empty_faces, [])

        model.materials[1] = SimpleNamespace(name="target", triangle_start=2, triangle_count=5)
        with self.assertRaises(ValueError):
            mesh_view(model, {"target"})

    def test_resolve_reference_and_sha256_in_tempdir(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            root.mkdir()
            inside = root / "sub" / "ok.pmx"
            inside.parent.mkdir()
            payload = b"synthetic-pmx-payload-for-hash-check"
            inside.write_bytes(payload)
            self.assertEqual(resolve_reference("sub/ok.pmx", root), inside.resolve())
            self.assertEqual(sha256(inside), hashlib.sha256(payload).hexdigest())

            outside = Path(tmp) / "outside.pmx"
            outside.write_bytes(b"x")
            with self.assertRaises(ValueError):
                resolve_reference(outside, root)
            with self.assertRaises(ValueError):
                resolve_reference("../outside.pmx", root)
            txt = root / "notes.txt"
            txt.write_text("hello", encoding="utf-8")
            with self.assertRaises(ValueError):
                resolve_reference(txt, root)
            with self.assertRaises(FileNotFoundError):
                resolve_reference(root / "missing.pmx", root)

    def test_metric_bounds_and_side_bounds(self):
        verts = [make_vertex_obj((-2.0, 1.0, 0.0)), make_vertex_obj((2.0, 3.0, 4.0))]
        box = bounds(verts)
        self.assertEqual(box, ((-2.0, 1.0, 0.0), (2.0, 3.0, 4.0)))
        self.assertAlmostEqual(size_ratio(box, 0, 8.0), 0.5, places=12)
        self.assertIsNone(size_ratio(box, 0, 0.0))
        self.assertIsNone(bounds([]))
        left, right = side_bounds(verts)
        self.assertEqual(left[0][0], -2.0)
        self.assertEqual(right[1][0], 2.0)
        m = metric(None, "ratio", "test")
        self.assertEqual(m["confidence"], "unavailable")
        self.assertIsNone(m["value"])


class BodyRigFaceMetricsTests(unittest.TestCase):
    def test_body_metrics_exact_bone_distances_and_custom_names(self):
        bones = [
            bone("上半身", (0.0, 5.0, 0.0)),
            bone("左肩", (1.0, 10.0, 0.0)),
            bone("右肩", (-1.0, 10.0, 0.0)),
            bone("左腰", (0.5, 6.0, 0.0)),
            bone("右腰", (-0.5, 6.0, 0.0)),
            bone("左足", (0.8, 8.0, 0.0)),
            bone("右足", (-0.8, 8.0, 0.0)),
            bone("左腕", (1.5, 10.0, 0.0)),
            bone("左ひじ", (2.5, 10.0, 0.0)),
            bone("左手首", (3.5, 10.0, 0.0)),
            bone("左ひざ", (0.8, 4.0, 0.0)),
            bone("左足首", (0.8, 1.0, 0.0)),
        ]
        torso_pts = [
            (-0.5, 5.0, -0.6), (0.5, 5.0, -0.6), (0.0, 5.0, 0.6),
            (-0.5, 5.0, -0.6), (0.0, 5.0, 0.6), (0.5, 5.0, -0.6),
        ]
        extra = [(0.0, 0.0, 0.0), (0.0, 20.0, 0.0), (0.0, 5.0, 0.0)]
        verts = [
            vertex(torso_pts[0], (0,), 0),
            vertex(torso_pts[1], (0,), 0),
            vertex(torso_pts[2], (0,), 0),
            vertex(extra[0], (2,), 0),
            vertex(extra[1], (2,), 0),
            vertex(extra[2], (2,), 0),
        ]
        # Two torso vertices give z in [-0.6, 0.6]; add middle torso vertex too.
        verts.insert(3, vertex(torso_pts[2], (0,), 0))
        model = parse_data(make_pmx_bytes(verts, [(0, 1, 2)], bones, [material("body", 1)]))
        self.assertAlmostEqual(model.height, 20.0, places=6)
        result = body_metrics(model)
        self.assertAlmostEqual(result["shoulder_width_over_H"]["value"], 2.0 / 20.0, delta=1e-6)
        self.assertAlmostEqual(result["hip_width_over_H"]["value"], 1.0 / 20.0, delta=1e-6)
        self.assertAlmostEqual(result["stance_width_over_H"]["value"], 1.6 / 20.0, delta=1e-6)
        self.assertAlmostEqual(result["upper_arm_over_H"]["value"], 1.0 / 20.0, delta=1e-6)
        self.assertAlmostEqual(result["forearm_over_H"]["value"], 1.0 / 20.0, delta=1e-6)
        self.assertAlmostEqual(result["thigh_over_H"]["value"], 4.0 / 20.0, delta=1e-6)
        self.assertAlmostEqual(result["shin_over_H"]["value"], 3.0 / 20.0, delta=1e-6)
        self.assertAlmostEqual(
            result["torso_depth_over_shoulder_width"]["value"], 1.2 / 2.0, delta=1e-6
        )

        missing = body_metrics(SimpleNamespace(
            bones=[b for b in model.bones if b.name not in ("左腰", "右腰")],
            vertices=model.vertices, height=model.height,
        ))
        self.assertIsNone(missing["hip_width_over_H"]["value"])
        self.assertEqual(missing["hip_width_over_H"]["confidence"], "unavailable")

        custom_bones = [SimpleNamespace(name="Upper.L", position=(0.0, 2.0, 0.0)),
                        SimpleNamespace(name="Lower.L", position=(0.0, 2.0, -3.0))]
        custom = body_metrics(
            SimpleNamespace(bones=custom_bones, vertices=[], height=10.0),
            bone_names={"upper_arm_left": "Upper.L", "elbow_left": "Lower.L"},
        )
        self.assertAlmostEqual(custom["upper_arm_over_H"]["value"], 0.3, places=9)

    def test_rig_metrics_joint_neighborhood_and_degenerate_meshes(self):
        bones = [bone("左肩", (0.0, 10.0, 0.0)), bone("左腕", (2.0, 10.0, 0.0))]
        near_a = vertex((2.1, 10.0, 0.0), (0, 1), 1, (0.8, 0.2))
        near_b = vertex((1.9, 10.0, 0.0), (1,), 0, (1.0,))
        far_verts = [vertex((10.0 + i, 0.0 if i % 2 == 0 else 20.0, 0.0), (1,), 0) for i in range(6)]
        verts = [near_a, near_b] + far_verts
        model = parse_data(make_pmx_bytes(verts, [(0, 1, 2)], bones, []))
        out = rig_metrics(model)
        self.assertAlmostEqual(out["weight_type_fraction"]["0"], 7 / 8, places=12)
        self.assertAlmostEqual(out["weight_type_fraction"]["1"], 1 / 8, places=12)
        shoulder = out["joints"]["left_shoulder"]
        self.assertTrue(shoulder["available"])
        xs = [v["position"][0] for v in verts]
        origin = [(min(xs) + max(xs)) / 2, 0.0, 0.0]
        expected_pos = [(2.0 - origin[0]) / 20.0, (10.0 - origin[1]) / 20.0, 0.0]
        for got, exp in zip(shoulder["position_over_H"], expected_pos):
            self.assertAlmostEqual(got, exp, delta=1e-6)
        self.assertAlmostEqual(shoulder["blend_vertex_fraction"], 2 / 8, places=12)
        self.assertAlmostEqual(shoulder["mean_dominant_weight_near_joint"], 0.9, delta=1e-6)
        self.assertFalse(out["joints"]["left_elbow"]["available"])

        empty_model = parse_data(make_pmx_bytes([], [], bones, []))
        empty_out = rig_metrics(empty_model)
        self.assertEqual(empty_out["weight_type_fraction"], {})
        self.assertIsNone(empty_out["joints"]["left_shoulder"]["position_over_H"])

        flat_verts = [vertex((0, 5, 0)), vertex((2, 5, 0)), vertex((0, 5, 2))]
        flat_model = parse_data(make_pmx_bytes(flat_verts, [(0, 1, 2)], bones, []))
        self.assertEqual(flat_model.height, 0.0)
        flat_out = rig_metrics(flat_model)
        self.assertIsNone(flat_out["joints"]["left_shoulder"]["position_over_H"])
        self.assertIsNone(body_metrics(flat_model)["shoulder_width_over_H"]["value"])

    def test_face_geometry_exact_ratios_and_material_review(self):
        def box_pts(cx, cy, z0, w, h, d):
            xs = (cx - w / 2, cx + w / 2)
            ys = (cy - h / 2, cy + h / 2)
            zs = (z0, z0 + d)
            return [
                (xs[0], ys[0], zs[0]), (xs[1], ys[0], zs[0]), (xs[1], ys[1], zs[0]),
                (xs[0], ys[1], zs[1]), (xs[0], ys[0], zs[1]), (xs[1], ys[1], zs[1]),
            ]

        groups = {
            "颜": box_pts(0.0, 11.0, 0.0, 2.0, 2.0, 0.5),
            "白目": box_pts(-0.6, 11.0, 0.2, 0.4, 0.2, 0.05) + box_pts(0.6, 11.0, 0.2, 0.4, 0.2, 0.05),
            "目": box_pts(-0.5, 11.0, 0.25, 0.2, 0.2, 0.05) + box_pts(0.5, 11.0, 0.25, 0.2, 0.2, 0.05),
            "目光": box_pts(-0.5, 11.05, 0.3, 0.05, 0.05, 0.01),
            "目光2": box_pts(0.5, 11.05, 0.3, 0.05, 0.05, 0.01),
            "体": [(0.0, 0.0, -3.0), (0.0, 20.0, 3.0), (1.0, 10.0, 0.0)],
        }
        positions = []
        faces = []
        mats = []
        for name, pts in groups.items():
            base = len(positions)
            positions.extend(pts)
            for i in range(0, len(pts) - 2, 3):
                faces.append((base + i, base + i + 1, base + i + 2))
            mats.append(material(name, sum(1 for _ in faces) - sum(m["triangle_count"] for m in mats)))
        # Include a bottom-level vertex at y=0 to set height exactly to 20.
        positions.append((0.0, 0.0, 0.0))
        base = len(positions) - 1
        faces.append((base, base - 1, base - 2))
        mats[-1]["triangle_count"] += 1
        verts = [vertex(p) for p in positions]
        model = parse_data(make_pmx_bytes(verts, faces, [], mats))
        out = face_geometry(model)
        self.assertEqual(out["status"], "ok")
        self.assertAlmostEqual(out["face_width_over_H"]["value"], 2.0 / 20.0, delta=1e-6)
        self.assertAlmostEqual(out["face_height_over_H"]["value"], 2.0 / 20.0, delta=1e-6)
        self.assertAlmostEqual(out["face_depth_over_width"]["value"], 0.5 / 2.0, delta=1e-6)
        self.assertAlmostEqual(out["iris_spacing_over_face_width"]["value"], 1.0 / 2.0, delta=1e-6)
        self.assertAlmostEqual(out["eye_white_width_height_ratio"]["value"], 2.0, delta=1e-5)
        self.assertAlmostEqual(out["eye_center_height_in_face"]["value"], 0.5, delta=1e-6)
        self.assertEqual(out["highlight_material_layers"]["value"], 2.0)

        review = material_review(model)
        self.assertEqual(review["review_state"], "pending_manual_review")
        self.assertEqual(review["matched_materials"]["face_skin"], ["颜"])
        self.assertEqual(review["matched_materials"]["highlight"], ["目光", "目光2"])


def parse_data(data: bytes):
    from pmx_toolkit import parse_pmx_bytes
    return parse_pmx_bytes(data)


class CliTests(unittest.TestCase):
    def test_cli_info_metrics_section_and_aggregate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            positions, faces = box_geometry(0.0, 4.0, 0.0, 10.0, 0.0, 2.0)
            pmx_path = root / "cube.pmx"
            pmx_path.write_bytes(
                make_pmx_bytes([vertex(p) for p in positions], faces, [bone("b", (0, 1, 0))])
            )

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = cli_main(["info", str(pmx_path)])
            self.assertEqual(rc, 0)
            info = json.loads(buf.getvalue())
            self.assertEqual(info["vertex_count"], 8)
            self.assertEqual(info["triangle_count"], 12)
            self.assertAlmostEqual(info["height"], 10.0, places=6)

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                self.assertEqual(cli_main(["metrics", str(pmx_path), "--group", "body"]), 0)
            body_out = json.loads(buf.getvalue())
            self.assertIn("body", body_out)
            self.assertNotIn("face", body_out)

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                self.assertEqual(
                    cli_main(["section", str(pmx_path), "--axis", "1", "--value", "5"]), 0
                )
            sec_out = json.loads(buf.getvalue())
            self.assertEqual(sec_out["segment_count"], 8)
            import math
            perim = sum(math.dist(seg[0], seg[1]) for seg in sec_out["segments"])
            self.assertAlmostEqual(perim, 2.0 * (4.0 + 2.0), places=5)

            records = []
            for val in (0.2, 0.4, 0.6):
                records.append({
                    "group": "demo",
                    "status": "ok",
                    "horizontal": [
                        {"v": 0.5, "t": [0.5], "x": [-0.5, 0.0, 0.5], "front_z": [val, val, val]}
                    ],
                    "lid_edge": {"L": None, "R": None},
                })
            json_in = root / "records.json"
            json_in.write_text(json.dumps(records), encoding="utf-8")
            json_out = root / "target.json"
            self.assertEqual(
                cli_main([
                    "aggregate", str(json_in), "--group", "demo",
                    "--min-samples", "3", "--output", str(json_out),
                ]),
                0,
            )
            saved = json.loads(json_out.read_text(encoding="utf-8"))
            self.assertEqual(saved["schema"], "curve-aggregate/v1")
            self.assertEqual(saved["sample_count"], 3)
            self.assertAlmostEqual(saved["horizontal"][0]["front_z"][0], 0.4, places=12)
            self.assertEqual(sorted(p.name for p in root.iterdir()), [
                "cube.pmx", "records.json", "target.json"
            ])


if __name__ == "__main__":
    unittest.main()
