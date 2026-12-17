"""Bring your own device model to `compose --design blender-3d`.

`render-3d` already builds an iPhone, so use this only for another device, such as an iPad, that you have as a
.blend file with a rig object, a screen material holding one image texture, and an active camera.

Usage:
  blender --background device.blend --python templates/blender/pose_bank_runner.py -- \\
    --config fastlane/screenshot-copy.json --locale ko --family ipad --out review/blender-poses/ko
  python3 kit.py compose --device-family ipad --design blender-3d --render-dir review/blender-poses

Exports `final-poses.json` containing deterministic SHA-256 hashes of raw screens, rendered PNGs,
camera focal length, Euler XYZ pose angles, and projected 2D screen UV corner coordinates (`quad`).
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--locale", required=True)
    ap.add_argument("--family", choices=["iphone", "ipad"], default="iphone")
    ap.add_argument("--out", required=True)
    ap.add_argument("--screen-material", default="ScreenDisplay")
    ap.add_argument("--device-object", default="DeviceRig")
    return ap.parse_args(argv)


def main() -> int:
    try:
        import bpy  # type: ignore
        from bpy_extras.object_utils import world_to_camera_view  # type: ignore
        import mathutils  # type: ignore
    except ImportError as exc:
        raise SystemExit("This script must be invoked inside Blender (`blender --background ... --python ...`).") from exc

    args = parse_args()
    cfg_path = Path(args.config).resolve()
    root = cfg_path.parent.parent if cfg_path.parent.name == "fastlane" else cfg_path.parent
    doc = json.loads(cfg_path.read_text(encoding="utf-8"))
    out_dir = Path(args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    scene = bpy.context.scene
    camera = scene.camera
    rig = bpy.data.objects[args.device_object]
    mat = bpy.data.materials[args.screen_material]
    tex_node = next(n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE")

    records = []
    for idx, page in enumerate(doc["pages"]):
        raw_path = root / "fastlane/screenshots" / args.locale / "raw" / args.family / f"{page['slug']}-raw.png"
        tex_node.image = bpy.data.images.load(str(raw_path), check_existing=False)
        yaw = -12 if idx < 2 else 12
        roll = -8 if idx < 2 else 8
        rig.rotation_euler = mathutils.Euler((0.0, yaw * 3.14159265 / 180.0, roll * 3.14159265 / 180.0), "XYZ")

        render_path = out_dir / f"{idx:02d}-{page['slug']}.png"
        scene.render.filepath = str(render_path)
        bpy.ops.render.render(write_still=True)

        rw = scene.render.resolution_x
        rh = scene.render.resolution_y
        corners = [rig.matrix_world @ mathutils.Vector(c) for c in rig.bound_box[:4]]
        quad = []
        for corner in corners:
            co = world_to_camera_view(scene, camera, corner)
            quad.append([round(co.x * rw, 2), round((1.0 - co.y) * rh, 2)])

        records.append(
            {
                "index": idx,
                "key": "P",
                "name": "opposing-spread",
                "raw_path": str(raw_path.relative_to(root)),
                "raw_sha256": sha256_file(raw_path),
                "asset": str(render_path.relative_to(root)),
                "asset_sha256": sha256_file(render_path),
                "xyz": [0, yaw, roll],
                "camera_lens": float(camera.data.lens),
                "quad": quad,
            }
        )

    manifest = {"locale": args.locale, "family": args.family, "records": records}
    (out_dir / "final-poses.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
