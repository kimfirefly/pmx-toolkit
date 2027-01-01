"""Read-only PMX 2.0/2.1 header-to-bone parser using only the standard library."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import struct

from .reader import ByteReader, PMXError


@dataclass(frozen=True)
class Vertex:
    position: tuple[float, float, float]
    uv: tuple[float, float]
    bone_indices: tuple[int, ...]
    weights: tuple[float, ...]
    weight_type: int


@dataclass(frozen=True)
class Material:
    name: str
    texture_index: int
    triangle_start: int
    triangle_count: int


@dataclass(frozen=True)
class Bone:
    name: str
    position: tuple[float, float, float]
    parent: int
    flags: int


@dataclass
class PMXModel:
    path: Path | None
    vertices: list[Vertex]
    faces: list[tuple[int, int, int]]
    textures: list[str]
    materials: list[Material]
    bones: list[Bone]
    version: float = 2.0
    encoding: str = "utf-8"
    name: str = ""
    name_en: str = ""
    comment: str = ""
    comment_en: str = ""
    extra: dict = field(default_factory=dict)

    @property
    def height(self) -> float:
        if not self.vertices:
            return 0.0
        ys = [v.position[1] for v in self.vertices]
        return max(ys) - min(ys)

    def material_vertices(self, material_index: int) -> list[int]:
        material = self.materials[material_index]
        start = material.triangle_start
        stop = start + material.triangle_count
        if start < 0 or stop > len(self.faces):
            raise PMXError(
                f"Material {material_index} face slice [{start}:{stop}] "
                f"exceeds total triangle count {len(self.faces)}"
            )
        unique = set()
        for tri in self.faces[start:stop]:
            unique.update(tri)
        return sorted(unique)


def _require_count(value: int, label: str) -> int:
    if value < 0:
        raise PMXError(f"Negative {label} count {value}")
    return value


def _parse_material(reader: ByteReader, encoding: str, texture_size: int,
                    total_triangles: int, triangle_start: int) -> Material:
    name = reader.text(encoding)
    reader.text(encoding)
    reader.skip(65)
    texture_index = reader.index(texture_size)
    reader.index(texture_size)
    reader.skip(1)
    toon_shared = reader.number("<B")
    if toon_shared == 0:
        reader.index(texture_size)
    else:
        reader.skip(1)
    reader.text(encoding)
    index_count = reader.number("<i")
    if index_count < 0 or index_count % 3 != 0:
        raise PMXError(f"Material face index count {index_count} is not a non-negative multiple of 3")
    triangle_count = index_count // 3
    if triangle_start + triangle_count > total_triangles:
        raise PMXError("Material triangle ranges exceed total face index buffer")
    return Material(name, texture_index, triangle_start, triangle_count)


def _parse_bone(reader: ByteReader, encoding: str, bone_size: int) -> Bone:
    name = reader.text(encoding)
    reader.text(encoding)
    position = struct.unpack("<3f", reader.take(12))
    parent = reader.index(bone_size)
    reader.skip(4)
    flags = reader.number("<H")
    if flags & 0x0001:
        reader.index(bone_size)
    else:
        reader.skip(12)
    if flags & 0x0100 or flags & 0x0200:
        reader.index(bone_size)
        reader.skip(4)
    if flags & 0x0400:
        reader.skip(12)
    if flags & 0x0800:
        reader.skip(24)
    if flags & 0x2000:
        reader.skip(4)
    if flags & 0x0020:
        reader.index(bone_size)
        reader.skip(8)
        link_count = _require_count(reader.number("<i"), "IK link")
        for _ in range(link_count):
            reader.index(bone_size)
            if reader.number("<B"):
                reader.skip(24)
    return Bone(name, position, parent, flags)


def parse_pmx_bytes(data: bytes, path: str | Path | None = None) -> PMXModel:
    reader = ByteReader(data)
    if reader.take(4) != b"PMX ":
        raise PMXError("Invalid PMX magic (expected b'PMX ')")
    version = reader.number("<f")
    if reader.number("<B") != 8:
        raise PMXError("Invalid PMX header length byte (expected 8)")
    encoding_flag = reader.number("<B")
    if encoding_flag == 0:
        encoding = "utf-16-le"
    elif encoding_flag == 1:
        encoding = "utf-8"
    else:
        raise PMXError(f"Unsupported PMX text encoding flag {encoding_flag}")
    extra_uv = reader.number("<B")
    vertex_size, texture_size, material_size, bone_size, morph_size, rigid_size = [
        reader.number("<B") for _ in range(6)
    ]
    for label, size in (
        ("vertex", vertex_size),
        ("texture", texture_size),
        ("material", material_size),
        ("bone", bone_size),
        ("morph", morph_size),
        ("rigid-body", rigid_size),
    ):
        if size not in (1, 2, 4):
            raise PMXError(f"Invalid {label} index size {size}")

    name = reader.text(encoding)
    name_en = reader.text(encoding)
    comment = reader.text(encoding)
    comment_en = reader.text(encoding)

    vertex_count = _require_count(reader.number("<i"), "vertex")
    vertices: list[Vertex] = []
    for _ in range(vertex_count):
        position = struct.unpack("<3f", reader.take(12))
        reader.skip(12)
        uv = struct.unpack("<2f", reader.take(8))
        reader.skip(16 * extra_uv)
        weight_type = reader.number("<B")
        if weight_type == 0:
            bones = (reader.index(bone_size),)
            weights = (1.0,)
        elif weight_type == 1:
            bones = (reader.index(bone_size), reader.index(bone_size))
            first_weight = reader.number("<f")
            weights = (first_weight, 1.0 - first_weight)
        elif weight_type in (2, 4):
            bones = tuple(reader.index(bone_size) for _ in range(4))
            weights = tuple(reader.number("<f") for _ in range(4))
        elif weight_type == 3:
            bones = (reader.index(bone_size), reader.index(bone_size))
            first_weight = reader.number("<f")
            weights = (first_weight, 1.0 - first_weight)
            reader.skip(36)
        else:
            raise PMXError(f"Unsupported vertex weight type {weight_type}")
        reader.skip(4)
        vertices.append(Vertex(position, uv, bones, weights, weight_type))

    index_count = _require_count(reader.number("<i"), "face index")
    if index_count % 3 != 0:
        raise PMXError(f"Face index count {index_count} is not a multiple of 3")
    flat_indices = [reader.index(vertex_size, signed=False) for _ in range(index_count)]
    for idx in flat_indices:
        if idx >= len(vertices):
            raise PMXError(f"Face vertex index {idx} out of range for {len(vertices)} vertices")
    faces = [
        (flat_indices[i], flat_indices[i + 1], flat_indices[i + 2])
        for i in range(0, index_count, 3)
    ]

    texture_count = _require_count(reader.number("<i"), "texture")
    textures = [reader.text(encoding) for _ in range(texture_count)]

    material_count = _require_count(reader.number("<i"), "material")
    materials: list[Material] = []
    triangle_start = 0
    for _ in range(material_count):
        material = _parse_material(
            reader, encoding, texture_size, len(faces), triangle_start
        )
        materials.append(material)
        triangle_start += material.triangle_count
    if materials and triangle_start != len(faces):
        raise PMXError(
            f"Materials cover {triangle_start} triangles but mesh has {len(faces)}"
        )

    bone_count = _require_count(reader.number("<i"), "bone")
    bones = [_parse_bone(reader, encoding, bone_size) for _ in range(bone_count)]

    return PMXModel(
        path=Path(path) if path is not None else None,
        vertices=vertices,
        faces=faces,
        textures=textures,
        materials=materials,
        bones=bones,
        version=version,
        encoding=encoding,
        name=name,
        name_en=name_en,
        comment=comment,
        comment_en=comment_en,
        extra={
            "index_sizes": {
                "vertex": vertex_size,
                "texture": texture_size,
                "material": material_size,
                "bone": bone_size,
                "morph": morph_size,
                "rigid": rigid_size,
            }
        },
    )


def parse_pmx(path: str | Path) -> PMXModel:
    source = Path(path)
    return parse_pmx_bytes(source.read_bytes(), path=source)
