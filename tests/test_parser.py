from pathlib import Path
import struct
import tempfile
import unittest

from pmx_toolkit import PMXError, parse_pmx, parse_pmx_bytes

from _synth import DEFAULT_SIZES, _vertex_block, bone, box_geometry, make_pmx_bytes, material, vertex


def vertex_count_offset(data: bytes) -> int:
    off = 17
    for _ in range(4):
        size = struct.unpack_from("<i", data, off)[0]
        off += 4 + size
    return off


class ParserRoundTripTests(unittest.TestCase):
    def test_exact_roundtrip_utf8_all_weight_types_and_bone_flags(self):
        positions, box_faces = box_geometry(-2.0, 2.0, -3.0, 5.0, -1.5, 1.5)
        verts = [
            vertex(positions[0], (0,), 0, (1.0,), uv=(0.1, 0.2)),
            vertex(positions[1], (0, 1), 1, (0.35, 0.65), uv=(0.3, 0.4)),
            vertex(positions[2], (0, 1, 2, 3), 2, (0.1, 0.2, 0.3, 0.4), uv=(0.5, 0.6)),
            vertex(positions[3], (1, 2), 3, (0.6, 0.4), uv=(0.7, 0.8)),
            vertex(positions[4], (0, 1, 2, 4), 4, (0.25, 0.25, 0.25, 0.25), uv=(0.9, 1.0)),
            vertex(positions[5], (2,), 0, (1.0,), uv=(0.15, 0.85)),
            vertex(positions[6], (0, 3), 1, (0.5, 0.5)),
            vertex(positions[7], (4,), 0, (1.0,)),
        ]
        bones = [
            bone("root", (0.0, 0.0, 0.0), -1, 0x0001, tail_bone=1),
            bone("inherit", (1.0, 2.0, 3.0), 0, 0x0100 | 0x0200),
            bone("axes", (2.0, 4.0, -1.0), 0, 0x0400 | 0x0800 | 0x2000),
            bone("ik", (3.0, 5.0, 1.0), 0, 0x0020),
            bone("offset_tail", (-1.5, 6.25, 0.75), 1, 0),
        ]
        faces = box_faces[:4]
        mats = [
            material("部分甲", 1, toon_shared=0, texture_index=0),
            material("部分乙", 3, toon_shared=1, texture_index=1),
        ]
        data = make_pmx_bytes(
            verts, faces, bones, mats, textures=["tex_a.png", "tex_b.png"],
            encoding="utf-8", extra_uv=2, name="测试模型α", comment="备注XYZ",
        )
        model = parse_pmx_bytes(data)
        self.assertAlmostEqual(model.version, 2.0, places=6)
        self.assertEqual(model.encoding, "utf-8")
        self.assertEqual(model.name, "测试模型α")
        self.assertEqual(model.comment, "备注XYZ")
        self.assertEqual(len(model.vertices), len(verts))
        for got, expected in zip(model.vertices, verts):
            for a, b in zip(got.position, expected["position"]):
                self.assertAlmostEqual(a, b, places=6)
            for a, b in zip(got.uv, expected["uv"]):
                self.assertAlmostEqual(a, b, places=6)
            self.assertEqual(got.weight_type, expected["weight_type"])
            self.assertEqual(got.bone_indices, expected["bone_indices"])
            for a, b in zip(got.weights, expected["weights"]):
                self.assertAlmostEqual(a, b, places=6)
            self.assertAlmostEqual(sum(got.weights), 1.0, places=6)

        self.assertEqual(len(model.faces), 4)
        self.assertEqual(len(model.materials), 2)
        self.assertEqual(model.materials[0].triangle_start, 0)
        self.assertEqual(model.materials[0].triangle_count, 1)
        self.assertEqual(model.materials[1].triangle_start, 1)
        self.assertEqual(model.materials[1].triangle_count, 3)
        self.assertEqual(model.material_vertices(0), sorted(set(faces[0])))
        self.assertEqual(model.material_vertices(1), sorted({i for t in faces[1:] for i in t}))
        self.assertEqual(model.textures, ["tex_a.png", "tex_b.png"])

        self.assertEqual([b.name for b in model.bones], [b["name"] for b in bones])
        for got, expected in zip(model.bones, bones):
            self.assertEqual(got.parent, expected["parent"])
            self.assertEqual(got.flags, expected["flags"])
            for a, b in zip(got.position, expected["position"]):
                self.assertAlmostEqual(a, b, places=6)
        self.assertAlmostEqual(model.height, 8.0, places=5)

    def test_index_sizes_and_encodings_matrix(self):
        positions, faces = box_geometry(0.0, 1.0, 0.0, 2.0, 0.0, 1.0)
        for encoding in ("utf-8", "utf-16-le"):
            for vsize in (1, 2, 4):
                for bsize in (1, 2, 4):
                    with self.subTest(encoding=encoding, vsize=vsize, bsize=bsize):
                        sizes = {
                            "vertex": vsize, "bone": bsize, "texture": 2,
                            "material": 2, "morph": 2, "rigid": 2,
                        }
                        verts = [vertex(p, (1, 2), 1, (0.4, 0.6)) for p in positions]
                        bones = [
                            bone("骨A", (0.0, 1.0, 0.0), -1, 0),
                            bone("骨B", (1.0, 2.0, 3.0), 0, 0x0001, tail_bone=0),
                            bone("骨C", (2.0, 3.0, 4.0), 1, 0x0000),
                        ]
                        data = make_pmx_bytes(
                            verts, faces, bones, encoding=encoding, sizes=sizes,
                            name="名称テスト",
                        )
                        model = parse_pmx_bytes(data)
                        expected_enc = "utf-16-le" if encoding == "utf-16-le" else "utf-8"
                        self.assertEqual(model.encoding, expected_enc)
                        self.assertEqual(model.name, "名称テスト")
                        self.assertEqual(model.bones[1].name, "骨B")
                        self.assertEqual(model.bones[1].parent, 0)
                        self.assertEqual(len(model.faces), 12)
                        for got, expected in zip(model.vertices, verts):
                            for a, b in zip(got.position, expected["position"]):
                                self.assertAlmostEqual(a, b, places=6)

    def test_many_vertices_two_byte_vertex_index(self):
        positions = [(float(i) * 0.1, float(i % 7), 0.0) for i in range(300)]
        faces = [(i, i + 1, i + 2) for i in range(0, 297, 3)]
        verts = [vertex(p) for p in positions]
        data = make_pmx_bytes(verts, faces, sizes={"vertex": 2}, materials=[])
        model = parse_pmx_bytes(data)
        self.assertEqual(len(model.vertices), 300)
        self.assertEqual(model.faces[-1][2], 296)
        self.assertEqual(model.materials, [])
        self.assertAlmostEqual(model.height, max(p[1] for p in positions), places=5)

    def test_parse_pmx_from_tempfile_and_empty_mesh_height(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "synthetic_sample.pmx"
            path.write_bytes(make_pmx_bytes([], [], name="空模型"))
            model = parse_pmx(path)
            self.assertEqual(model.path, path)
            self.assertEqual(model.height, 0.0)
            self.assertEqual(model.vertices, [])
            self.assertEqual(model.faces, [])
            self.assertEqual(model.name, "空模型")
            self.assertEqual(list(Path(tmp).iterdir()), [path])


class ParserErrorTests(unittest.TestCase):
    def setUp(self):
        positions, faces = box_geometry()
        verts = [vertex(p) for p in positions]
        bones = [bone("b0", (0, 0, 0)), bone("b1", (1, 1, 1), 0, 0x0020)]
        self.valid = make_pmx_bytes(verts, faces, bones, encoding="utf-8")

    def test_rejects_wrong_magic_and_non_pmx_bytes(self):
        with self.assertRaises(PMXError):
            parse_pmx_bytes(b"NOPE" + self.valid[4:])
        with self.assertRaises(PMXError):
            parse_pmx_bytes(b"")

    def test_rejects_truncation_before_bones_end(self):
        bones_end = len(self.valid) - 16
        cuts = sorted({0, 1, 3, 4, 7, 8, 12, 17, 25, 60, bones_end // 2, bones_end - 5, bones_end - 1})
        for cut in cuts:
            with self.subTest(cut=cut):
                with self.assertRaises(PMXError):
                    parse_pmx_bytes(self.valid[:cut])

    def test_rejects_bad_header_fields(self):
        bad_header_len = bytearray(self.valid)
        bad_header_len[8] = 9
        with self.assertRaises(PMXError):
            parse_pmx_bytes(bytes(bad_header_len))

        bad_encoding = bytearray(self.valid)
        bad_encoding[9] = 3
        with self.assertRaises(PMXError):
            parse_pmx_bytes(bytes(bad_encoding))

        bad_index_size = bytearray(self.valid)
        bad_index_size[10] = 3
        with self.assertRaises(PMXError):
            parse_pmx_bytes(bytes(bad_index_size))

        bad_text_len = bytearray(self.valid)
        bad_text_len[17:21] = (-4).to_bytes(4, "little", signed=True)
        with self.assertRaises(PMXError):
            parse_pmx_bytes(bytes(bad_text_len))

    def test_rejects_bad_weight_face_and_material_layout(self):
        positions, faces = box_geometry()
        base_one = make_pmx_bytes([vertex((0, 0, 0))], [(0, 0, 0)])
        vcount_off = vertex_count_offset(base_one)
        wt_offset = vcount_off + 4 + 12 + 12 + 8
        mutated = bytearray(base_one)
        mutated[wt_offset] = 9
        with self.assertRaises(PMXError):
            parse_pmx_bytes(bytes(mutated))

        stride = len(_vertex_block(vertex((0, 0, 0)), DEFAULT_SIZES, 0))
        self.assertEqual(stride, 12 + 12 + 8 + 1 + 1 + 4)
        non_multiple = bytearray(self.valid)
        index_count_off = vertex_count_offset(self.valid) + 4 + len(positions) * stride
        non_multiple[index_count_off:index_count_off + 4] = (34).to_bytes(4, "little")
        with self.assertRaises(PMXError):
            parse_pmx_bytes(bytes(non_multiple))

        oob_index = bytearray(self.valid)
        first_index_off = index_count_off + 4
        oob_index[first_index_off:first_index_off + 2] = (999).to_bytes(2, "little")
        with self.assertRaises(PMXError):
            parse_pmx_bytes(bytes(oob_index))

        negative_vcount = bytearray(self.valid)
        negative_vcount[vcount_off:vcount_off + 4] = (-1).to_bytes(4, "little", signed=True)
        with self.assertRaises(PMXError):
            parse_pmx_bytes(bytes(negative_vcount))

        mats = [material("m", 2)]
        mismatched = make_pmx_bytes([vertex(p) for p in positions], faces, [], mats)
        with self.assertRaises(PMXError):
            parse_pmx_bytes(mismatched)


if __name__ == "__main__":
    unittest.main()
