"""Pure-code PMX 2.0 binary synthesizer for deterministic unit tests."""

from __future__ import annotations

import struct

_INDEX_FMT = {
    (1, True): "<b",
    (2, True): "<h",
    (4, True): "<i",
    (1, False): "<B",
    (2, False): "<H",
    (4, False): "<I",
}

DEFAULT_SIZES = {
    "vertex": 2,
    "texture": 1,
    "material": 1,
    "bone": 1,
    "morph": 1,
    "rigid": 1,
}


def pack_index(value: int, size: int, signed: bool = True) -> bytes:
    return struct.pack(_INDEX_FMT[(size, signed)], value)


def vertex(pos, bone_indices=(0,), weight_type=0, weights=None, uv=(0.25, 0.75)):
    if weights is None:
        if weight_type == 0:
            weights = (1.0,)
        elif weight_type in (1, 3):
            weights = (0.3, 0.7)
        else:
            weights = (0.1, 0.2, 0.3, 0.4)
    return {
        "position": tuple(float(c) for c in pos),
        "uv": tuple(float(c) for c in uv),
        "weight_type": weight_type,
        "bone_indices": tuple(bone_indices),
        "weights": tuple(weights),
    }


def bone(name, pos, parent=-1, flags=0, tail_bone=0):
    return {
        "name": name,
        "position": tuple(float(c) for c in pos),
        "parent": parent,
        "flags": flags,
        "tail_bone": tail_bone,
    }


def material(name, triangle_count, toon_shared=1, texture_index=-1):
    return {
        "name": name,
        "triangle_count": triangle_count,
        "toon_shared": toon_shared,
        "texture_index": texture_index,
    }


def box_geometry(x0=0.0, x1=2.0, y0=0.0, y1=4.0, z0=-1.0, z1=1.0):
    positions = [
        (x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
        (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1),
    ]
    faces = [
        (0, 1, 5), (0, 5, 4),
        (3, 7, 6), (3, 6, 2),
        (0, 3, 2), (0, 2, 1),
        (4, 5, 6), (4, 6, 7),
        (0, 4, 7), (0, 7, 3),
        (1, 2, 6), (1, 6, 5),
    ]
    return positions, faces


def _text(value: str, encoding: str) -> bytes:
    raw = value.encode(encoding)
    return struct.pack("<i", len(raw)) + raw


def _vertex_block(v: dict, sizes: dict, extra_uv: int) -> bytes:
    out = bytearray()
    out += struct.pack("<3f", *v["position"])
    out += struct.pack("<3f", 0.0, 1.0, 0.0)
    out += struct.pack("<2f", *v["uv"])
    for k in range(extra_uv):
        out += struct.pack("<4f", 0.1 * (k + 1), 0.2, 0.3, 0.4)
    wt = v["weight_type"]
    bi = v["bone_indices"]
    out.append(wt)
    bs = sizes["bone"]
    if wt == 0:
        out += pack_index(bi[0], bs)
    elif wt in (1, 3):
        out += pack_index(bi[0], bs) + pack_index(bi[1], bs)
        out += struct.pack("<f", v["weights"][0])
        if wt == 3:
            out += struct.pack("<9f", *([0.25] * 9))
    elif wt in (2, 4):
        for k in range(4):
            out += pack_index(bi[k], bs)
        out += struct.pack("<4f", *v["weights"][:4])
    else:
        raise ValueError(f"Unsupported synth weight type {wt}")
    out += struct.pack("<f", 1.0)
    return bytes(out)


def _bone_block(b: dict, sizes: dict) -> bytes:
    flags = b["flags"]
    bs = sizes["bone"]
    out = bytearray()
    out += _text(b["name"], b.get("_encoding", "utf-8"))
    out += _text(b.get("name_en", b["name"] + " EN"), b.get("_encoding", "utf-8"))
    out += struct.pack("<3f", *b["position"])
    out += pack_index(b["parent"], bs)
    out += struct.pack("<i", b.get("layer", 0))
    out += struct.pack("<H", flags)
    if flags & 0x0001:
        out += pack_index(b["tail_bone"], bs)
    else:
        out += struct.pack("<3f", 0.0, 1.25, 0.0)
    if flags & 0x0100 or flags & 0x0200:
        out += pack_index(b.get("inherit_bone", 0), bs)
        out += struct.pack("<f", 0.75)
    if flags & 0x0400:
        out += struct.pack("<3f", 1.0, 0.0, 0.0)
    if flags & 0x0800:
        out += struct.pack("<6f", 1.0, 0.0, 0.0, 0.0, 0.0, 1.0)
    if flags & 0x2000:
        out += struct.pack("<i", 7)
    if flags & 0x0020:
        out += pack_index(b.get("ik_target", 0), bs)
        out += struct.pack("<i", 8)
        out += struct.pack("<f", 2.5)
        links = b.get("ik_links", [(0, False), (1, True)])
        out += struct.pack("<i", len(links))
        for link_bone, limited in links:
            out += pack_index(link_bone, bs)
            out.append(1 if limited else 0)
            if limited:
                out += struct.pack("<6f", -0.5, -0.25, -0.75, 0.5, 0.25, 0.75)
    return bytes(out)


def make_pmx_bytes(
    vertices,
    faces,
    bones=(),
    materials=None,
    textures=(),
    *,
    encoding: str = "utf-8",
    sizes: dict | None = None,
    extra_uv: int = 0,
    name: str = "合成测试模型",
    name_en: str = "SyntheticTestModel",
    comment: str = "纯代码合成夹具",
    comment_en: str = "Synthetic fixture",
    version: float = 2.0,
) -> bytes:
    sz = {**DEFAULT_SIZES, **(sizes or {})}
    enc_flag = 1 if encoding == "utf-8" else 0
    if materials is None:
        materials = [material("默认材质", len(faces))] if faces else []

    out = bytearray()
    out += b"PMX "
    out += struct.pack("<f", version)
    out += struct.pack(
        "<B",
        8,
    )
    out += bytes([
        enc_flag, extra_uv, sz["vertex"], sz["texture"],
        sz["material"], sz["bone"], sz["morph"], sz["rigid"],
    ])
    for text_value in (name, name_en, comment, comment_en):
        out += _text(text_value, encoding)

    out += struct.pack("<i", len(vertices))
    for v in vertices:
        out += _vertex_block(v, sz, extra_uv)

    flat = [idx for tri in faces for idx in tri]
    out += struct.pack("<i", len(flat))
    for idx in flat:
        out += pack_index(idx, sz["vertex"], signed=False)

    out += struct.pack("<i", len(textures))
    for tex in textures:
        out += _text(tex, encoding)

    out += struct.pack("<i", len(materials))
    for m in materials:
        out += _text(m["name"], encoding)
        out += _text(m.get("name_en", m["name"] + " EN"), encoding)
        out += struct.pack(
            "<4f3ff3fB4ff",
            0.8, 0.7, 0.6, 1.0,
            0.1, 0.2, 0.3, 4.0,
            0.2, 0.3, 0.4, 0,
            0.0, 0.0, 0.0, 1.0,
            1.5,
        )
        out += pack_index(m.get("texture_index", -1), sz["texture"])
        out += pack_index(-1, sz["texture"])
        out.append(0)
        toon_shared = m.get("toon_shared", 1)
        out.append(toon_shared)
        if toon_shared == 0:
            out += pack_index(0, sz["texture"])
        else:
            out.append(0)
        out += _text("", encoding)
        out += struct.pack("<i", m["triangle_count"] * 3)

    out += struct.pack("<i", len(bones))
    for b in bones:
        enriched = dict(b)
        enriched["_encoding"] = encoding
        out += _bone_block(enriched, sz)

    out += struct.pack("<i", 0)  # morphs
    out += struct.pack("<i", 0)  # display frames
    out += struct.pack("<i", 0)  # rigid bodies
    out += struct.pack("<i", 0)  # joints
    return bytes(out)
