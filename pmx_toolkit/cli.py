"""Command-line interface for inspecting PMX geometry and aggregating JSON records."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from .aggregate import aggregate
from .body_metrics import body_metrics
from .face_geometry import face_geometry
from .geometry import mesh_view
from .parser import parse_pmx
from .rig_metrics import rig_metrics
from .section import triangle_plane


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pmx-toolkit")
    sub = parser.add_subparsers(dest="command", required=True)

    info = sub.add_parser("info", help="Print model structure summary as JSON")
    info.add_argument("model", type=Path)

    metrics = sub.add_parser("metrics", help="Compute normalized body/rig/face summaries")
    metrics.add_argument("model", type=Path)
    metrics.add_argument("--group", choices=("body", "rig", "face"), action="append")

    section = sub.add_parser("section", help="Intersect mesh with an axis-aligned plane")
    section.add_argument("model", type=Path)
    section.add_argument("--axis", type=int, choices=(0, 1, 2), required=True)
    section.add_argument("--value", type=float, required=True)
    section.add_argument("--material", action="append", default=None,
                         help="Restrict section to material name(s); repeatable")

    agg = sub.add_parser("aggregate", help="Aggregate curve-measurement JSON records")
    agg.add_argument("records", type=Path, help="UTF-8 JSON file containing a list of records")
    agg.add_argument("--group", default=None)
    agg.add_argument("--status", default="ok")
    agg.add_argument("--min-samples", type=int, default=3)
    agg.add_argument("--output", type=Path, default=None)
    return parser


def main(argv=None) -> int:
    args = _build_parser().parse_args(argv)

    if args.command == "info":
        model = parse_pmx(args.model)
        result = {
            "path": str(model.path) if model.path is not None else None,
            "name": model.name,
            "name_en": model.name_en,
            "version": model.version,
            "encoding": model.encoding,
            "vertex_count": len(model.vertices),
            "triangle_count": len(model.faces),
            "material_count": len(model.materials),
            "bone_count": len(model.bones),
            "texture_count": len(model.textures),
            "height": model.height,
        }
    elif args.command == "metrics":
        model = parse_pmx(args.model)
        groups = args.group or ["body", "rig", "face"]
        result = {}
        if "body" in groups:
            result["body"] = body_metrics(model)
        if "rig" in groups:
            result["rig"] = rig_metrics(model)
        if "face" in groups:
            result["face"] = face_geometry(model)
    elif args.command == "section":
        model = parse_pmx(args.model)
        if args.material:
            positions, faces = mesh_view(model, set(args.material))
        else:
            positions = [v.position for v in model.vertices]
            faces = model.faces
        segments = triangle_plane(positions, faces, args.axis, args.value)
        result = {
            "axis": args.axis,
            "value": args.value,
            "segment_count": len(segments),
            "segments": segments,
        }
    else:
        records = json.loads(args.records.read_text(encoding="utf-8"))
        result = aggregate(
            records,
            group=args.group,
            status=args.status,
            min_samples=args.min_samples,
        )
        if args.output is not None:
            args.output.write_text(
                json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            return 0

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
