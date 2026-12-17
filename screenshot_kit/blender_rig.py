"""Procedural headless Blender Cycles 3D iPhone 17 Pro hardware rig & batch pose renderer.

Builds an original, self-contained 3D presentation chassis (71.5 x 149.6 x 7.95 mm)
with beveled side buttons, glass surround, physical Dynamic Island mask, studio softbox/rim
lighting, and 1:1 planar emissive UVs for untouched simulator screenshots.
"""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import Any

from .presets import PRESET_DEVICELESS_PAGES, PRESET_RENDER_SPECS, preset_pose
from .schema import ProjectConfig, sha256_file

DEFAULT_RENDER_DIR = "review/blender-3d-renders"

# Parallel poses for `--design blender-3d`: pages 1-2 lean one way, pages 3-4 the other.
SPREAD_POSES = [[-4, -14, -9], [-4, -12, -6], [-4, 14, 9], [-4, 12, 6]]

MACOS_BLENDER_FALLBACK = Path("/Applications/Blender.app/Contents/MacOS/Blender")

BLENDER_WORKER_SCRIPT = r'''
import bpy
import hashlib
import json
import math
import sys
from pathlib import Path
from mathutils import Vector, Matrix
from bpy_extras.object_utils import world_to_camera_view

argv = sys.argv[sys.argv.index("--") + 1:]
spec_path = Path(argv[0])
spec = json.loads(spec_path.read_text(encoding="utf-8"))

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)

scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = int(spec.get("samples", 16))
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 4
scene.cycles.diffuse_bounces = 2
scene.cycles.glossy_bounces = 2

res_w, res_h = spec.get("resolution", [1200, 1800])
scene.render.resolution_x = int(res_w)
scene.render.resolution_y = int(res_h)
scene.render.resolution_percentage = 100
scene.render.film_transparent = True
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"
scene.view_settings.exposure = 0.0
scene.view_settings.gamma = 1.0
scene.world.color = (0.18, 0.19, 0.21)

root = bpy.data.objects.new("iPhone17ProRig", None)
scene.collection.objects.link(root)

def make_mat(name, color, metal=0.0, rough=0.3):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*color, 1.0)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Metallic"].default_value = metal
    bsdf.inputs["Roughness"].default_value = rough
    return m

metal_mat = make_mat("ChassisMetal", (0.64, 0.66, 0.68), 0.86, 0.24)
bezel_mat = make_mat("FrontGlassBezel", (0.012, 0.015, 0.019), 0.35, 0.14)
port_mat = make_mat("PortCavity", (0.002, 0.002, 0.003), 0.0, 0.22)
# The Dynamic Island is unlit black on real hardware. An emissive material ignores the softboxes,
# which would otherwise turn it grey on light screens.
island_mat = bpy.data.materials.new("DynamicIslandMask")
island_mat.use_nodes = True
island_mat.node_tree.nodes.clear()
island_em = island_mat.node_tree.nodes.new("ShaderNodeEmission")
island_em.inputs["Color"].default_value = (0.0, 0.0, 0.0, 1.0)
island_out = island_mat.node_tree.nodes.new("ShaderNodeOutputMaterial")
island_mat.node_tree.links.new(island_em.outputs[0], island_out.inputs["Surface"])
antenna_mat = make_mat("AntennaInlay", (0.76, 0.77, 0.78), 0.0, 0.42)

def perimeter(w, h, r, steps=20):
    pts = []
    for cx, cy, start in [(w/2-r, h/2-r, 0), (-w/2+r, h/2-r, 90), (-w/2+r, -h/2+r, 180), (w/2-r, -h/2+r, 270)]:
        for i in range(steps + 1):
            a = math.radians(start + i * 90.0 / steps)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts

def build_shell(name, rings, mat):
    verts = []
    for z, w, h, r in rings:
        verts.extend((x, y, z) for x, y in perimeter(w, h, r))
    n = len(verts) // len(rings)
    faces = [tuple(reversed(range(n)))]
    for k in range(len(rings) - 1):
        for j in range(n):
            faces.append((k*n + j, k*n + (j+1)%n, (k+1)*n + (j+1)%n, (k+1)*n + j))
    faces.append(tuple(range((len(rings)-1)*n, len(rings)*n)))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    obj = bpy.data.objects.new(name, me)
    scene.collection.objects.link(obj)
    obj.parent = root
    obj.data.materials.append(mat)
    for poly in me.polygons:
        poly.use_smooth = len(poly.vertices) == 4
    return obj

build_shell("AluminumChassis", [(-0.3975, 6.99, 14.80, 1.12), (-0.31, 7.15, 14.96, 1.20), (0.29, 7.15, 14.96, 1.20), (0.3975, 7.01, 14.82, 1.13)], metal_mat)
build_shell("FrontGlass", [(0.398, 7.00, 14.81, 1.12), (0.43, 6.98, 14.79, 1.10)], bezel_mat)

W, H = 6.66, 14.47
pts = perimeter(W, H, 0.91)
verts = [(0.0, 0.0, 0.436)] + [(x, y, 0.436) for x, y in pts]
faces = [(0, j + 1, (j + 1) % len(pts) + 1) for j in range(len(pts))]
disp_me = bpy.data.meshes.new("NativeDisplayUV")
disp_me.from_pydata(verts, [], faces)
disp_me.update()
disp_ob = bpy.data.objects.new("NativeDisplay", disp_me)
scene.collection.objects.link(disp_ob)
disp_ob.parent = root
uv_layer = disp_me.uv_layers.new(name="NativeUV")
for poly in disp_me.polygons:
    for li in poly.loop_indices:
        co = disp_me.vertices[disp_me.loops[li].vertex_index].co
        uv_layer.data[li].uv = (co.x / W + 0.5, co.y / H + 0.5)

disp_mat = bpy.data.materials.new("NativeScreenEmissive")
disp_mat.use_nodes = True
nodes = disp_mat.node_tree.nodes
nodes.clear()
tex_node = nodes.new("ShaderNodeTexImage")
tex_node.interpolation = "Linear"
em_node = nodes.new("ShaderNodeEmission")
em_node.inputs["Strength"].default_value = 1.0
out_node = nodes.new("ShaderNodeOutputMaterial")
disp_mat.node_tree.links.new(tex_node.outputs["Color"], em_node.inputs[0])
disp_mat.node_tree.links.new(em_node.outputs[0], out_node.inputs["Surface"])
disp_ob.data.materials.append(disp_mat)

island = build_shell("DynamicIsland", [(0.44, 1.91, 0.55, 0.274), (0.47, 1.91, 0.55, 0.274)], island_mat)
# Centre sits 32.5 pt below the top edge of a 956 pt screen, inside the status bar safe area (62 pt).
island.location.y = H / 2 - H * 32.5 / 956

def add_button(name, loc, dims, mat, bevel_w=0.06):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.name = name
    o.dimensions = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    o.parent = root
    o.data.materials.append(mat)
    mod = o.modifiers.new("Bevel", "BEVEL")
    mod.width = bevel_w
    mod.segments = 5
    return o

for bname, by, bh in [("Action", 4.55, 0.65), ("VolUp", 3.08, 1.08), ("VolDn", 1.58, 1.08)]:
    add_button(bname, (-3.599, by, -0.01), (0.13, bh, 0.31), metal_mat)
add_button("SideBtn", (3.599, 3.20, 0.0), (0.13, 1.63, 0.30), metal_mat)
add_button("CamCtrl", (3.592, -3.35, 0.0), (0.075, 1.42, 0.36), bezel_mat)
for ax in (-3.582, 3.582):
    for ay in (-5.25, 5.55):
        add_button("AntSide", (ax, ay, -0.005), (0.014, 0.095, 0.53), antenna_mat, 0.005)
add_button("USBC", (0.0, -7.48, -0.04), (0.89, 0.018, 0.25), port_mat, 0.06)

def add_light(name, loc, power, sx, color=(1.0, 1.0, 1.0), sy=None):
    bpy.ops.object.light_add(type="AREA", location=loc)
    o = bpy.context.object
    o.name = name
    o.data.energy = power
    o.data.shape = "RECTANGLE"
    o.data.size = sx
    o.data.size_y = sy or sx
    o.data.color = color
    o.rotation_euler = (Vector((0, 0, 0)) - o.location).to_track_quat("-Z", "Y").to_euler()
    return o

key_light = add_light("SoftKey", (-11, 12, 20), 2100, 12, (1.0, 0.96, 0.92), 18)
rim_light = add_light("RimLight", (13, 4, 8), 1600, 5, (0.86, 0.93, 1.0), 20)
top_light = add_light("TopSoft", (-1, 16, 6), 1200, 9, (1.0, 1.0, 1.0), 4)
fill_light = add_light("FrontFill", (0, -9, 18), 720, 11, (1.0, 1.0, 1.0), 11)

bpy.ops.object.camera_add()
cam = bpy.context.object
scene.camera = cam
cam.data.type = "PERSP"
cam.location = (0.0, 2.5, 60.0)
forward = (-cam.location).normalized()
right = forward.cross(Vector((0, 1, 0))).normalized()
up = right.cross(forward)
cam.rotation_euler = Matrix((right, up, -forward)).transposed().to_euler()
cam.data.lens = 65.0
root.rotation_euler = (0.0, 0.0, 0.0)
bpy.context.view_layer.update()
pts_cam = [world_to_camera_view(scene, cam, o.matrix_world @ v.co) for o in root.children if o.type == "MESH" for v in o.data.vertices]
span_y = max(p.y for p in pts_cam) - min(p.y for p in pts_cam)
cam.data.lens *= 0.84 / span_y

FINISHES = {
    "silver-titanium": ((0.68, 0.70, 0.72), 0.86, 0.23, (0.78, 0.79, 0.80)),
    "black-titanium": ((0.065, 0.072, 0.085), 0.88, 0.25, (0.14, 0.15, 0.18)),
    "warm-titanium": ((0.62, 0.58, 0.54), 0.85, 0.24, (0.72, 0.69, 0.65)),
}

records = []
for job in spec["jobs"]:
    finish_key = job.get("finish", "silver-titanium")
    col, met, rough, ant_col = FINISHES.get(finish_key, FINISHES["silver-titanium"])
    bsdf = metal_mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*col, 1.0)
    bsdf.inputs["Metallic"].default_value = met
    bsdf.inputs["Roughness"].default_value = rough
    ant_bsdf = antenna_mat.node_tree.nodes.get("Principled BSDF")
    ant_bsdf.inputs["Base Color"].default_value = (*ant_col, 1.0)

    rim_rgb = job.get("rim_color", [0.88, 0.94, 1.0])
    rim_light.data.color = tuple(rim_rgb)
    rim_light.data.energy = float(job.get("rim_energy", 1700))

    angles = job["xyz"]
    root.rotation_euler = tuple(math.radians(v) for v in angles)
    raw_path = Path(job["raw_path"])
    tex_node.image = bpy.data.images.load(str(raw_path), check_existing=False)
    bpy.context.view_layer.update()

    quad = []
    for pt in [(-W/2, H/2, 0.436), (W/2, H/2, 0.436), (W/2, -H/2, 0.436), (-W/2, -H/2, 0.436)]:
        pv = world_to_camera_view(scene, cam, root.matrix_world @ Vector(pt))
        quad.append([round(pv.x * res_w, 2), round((1.0 - pv.y) * res_h, 2)])

    out_path = Path(job["out_path"])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = str(out_path)
    bpy.ops.render.render(write_still=True)

    records.append({
        **{k: job[k] for k in ("index", "slug", "locale") if k in job},
        "id": job["id"],
        "finish": finish_key,
        "xyz": angles,
        "raw_path": str(raw_path),
        "raw_sha256": hashlib.sha256(raw_path.read_bytes()).hexdigest(),
        "asset": str(out_path),
        "asset_sha256": hashlib.sha256(out_path.read_bytes()).hexdigest(),
        "quad": quad,
        "camera_lens": round(float(cam.data.lens), 3),
        "render_size": [res_w, res_h],
    })

manifest_out = Path(spec["manifest_out"])
manifest_out.parent.mkdir(parents=True, exist_ok=True)
manifest_out.write_text(json.dumps({"records": records}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
'''


def find_blender_executable(explicit: str | None = None) -> Path:
    """Locate Blender binary on PATH or macOS /Applications/Blender.app."""
    if explicit:
        p = Path(explicit)
        if p.is_file():
            return p
        raise FileNotFoundError(f"Blender binary not found at {explicit}")
    on_path = shutil.which("blender")
    if on_path:
        return Path(on_path)
    if MACOS_BLENDER_FALLBACK.is_file():
        return MACOS_BLENDER_FALLBACK
    raise FileNotFoundError(
        "Blender executable not found. Install Blender (https://www.blender.org/) or pass --blender-bin."
    )


def render_3d_device_batch(
    jobs: list[dict[str, Any]],
    manifest_out: Path,
    *,
    resolution: tuple[int, int] = (1200, 1800),
    samples: int = 20,
    blender_bin: str | None = None,
    timeout: int | None = None,
) -> dict[str, Any]:
    """Render a batch of 3D Cycles iPhone 17 Pro poses in a single headless Blender session."""
    missing = [job["raw_path"] for job in jobs if not Path(job["raw_path"]).is_file()]
    if missing:
        raise FileNotFoundError(f"Cannot render 3D devices without raw captures: {missing[:3]}")
    exe = find_blender_executable(blender_bin)
    # A manifest left by an earlier run must never be mistaken for this run's output.
    manifest_out.unlink(missing_ok=True)
    with tempfile.TemporaryDirectory() as td:
        worker_py = Path(td) / "blender_rig_worker.py"
        spec_json = Path(td) / "render_spec.json"
        worker_py.write_text(BLENDER_WORKER_SCRIPT, encoding="utf-8")
        spec = {
            "resolution": [int(resolution[0]), int(resolution[1])],
            "samples": int(samples),
            "manifest_out": str(manifest_out.resolve()),
            "jobs": jobs,
        }
        spec_json.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
        # Blender exits 0 after a Python traceback unless --python-exit-code is set.
        cmd = [str(exe), "--background", "--factory-startup", "--python-exit-code", "1"]
        cmd += ["--python", str(worker_py), "--", str(spec_json)]
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=timeout or 120 + 60 * len(jobs),
            check=False,
        )
        if proc.returncode != 0 or not manifest_out.is_file():
            raise RuntimeError(f"Blender 3D render failed (exit {proc.returncode}): {proc.stdout[-1500:]}")
    return json.loads(manifest_out.read_text(encoding="utf-8"))


def pose_manifest_path(render_root: Path, locale: str, preset: str | None = None) -> Path:
    """Where `render-3d` writes, and `compose` looks for, one locale's device renders."""
    return (render_root / preset if preset else render_root) / locale / "final-poses.json"


def load_device_renders(
    root: Path,
    config: ProjectConfig,
    locale: str,
    render_root: Path,
    *,
    raw_root: Path | None = None,
    preset: str | None = None,
) -> dict[int, Path]:
    """Load one locale's `render-3d` output, rejecting renders of screens that have since changed."""
    manifest = pose_manifest_path(render_root, locale, preset)
    if not manifest.is_file():
        return {}
    raw_root = raw_root or root / config.raw_dir
    again = f"Run `render-3d {f'--preset {preset} ' if preset else ''}--locales {locale}` again."
    renders: dict[int, Path] = {}
    for rec in json.loads(manifest.read_text(encoding="utf-8"))["records"]:
        idx = int(rec["index"])
        asset = Path(rec["asset"])
        asset = asset if asset.is_absolute() else root / asset
        if idx >= len(config.pages) or rec.get("slug", config.pages[idx].slug) != config.pages[idx].slug:
            raise ValueError(f"3D renders no longer match the page order for {locale}. {again}")
        slug = config.pages[idx].slug
        if rec["raw_sha256"] != sha256_file(raw_root / locale / "raw/iphone" / f"{slug}-raw.png"):
            raise ValueError(f"3D render of {locale}/{slug} shows an older capture. {again}")
        if not asset.is_file() or rec["asset_sha256"] != sha256_file(asset):
            raise ValueError(f"3D render file changed or is missing: {asset}. {again}")
        renders[idx] = asset
    return renders


def pages_needing_devices(config: ProjectConfig, preset: str | None = None) -> list[int]:
    """Page indices whose layout shows 3D hardware."""
    skip = PRESET_DEVICELESS_PAGES.get(preset or "", frozenset())
    return [i for i in range(len(config.pages)) if i not in skip]


def render_project_devices(
    root: Path,
    config: ProjectConfig,
    *,
    preset: str | None = None,
    locales: list[str] | None = None,
    render_root: Path | None = None,
    finish: str | None = None,
    samples: int = 20,
    blender_bin: str | None = None,
) -> dict[str, Any]:
    """Render every page's raw iPhone capture onto 3D hardware and write one pose manifest per locale.

    With `preset`, poses and finish come from `PRESET_RENDER_SPECS`; otherwise the renders feed
    `compose --design blender-3d`.
    """
    render_root = render_root or root / DEFAULT_RENDER_DIR
    spec = PRESET_RENDER_SPECS[preset] if preset else {"finish": "silver-titanium"}
    _, selected = config.select_scope(["iphone"], locales)
    jobs: list[dict[str, Any]] = []
    for locale in selected:
        for idx in pages_needing_devices(config, preset):
            page = config.pages[idx]
            job = {
                "id": f"{locale}-{idx:02d}-{page.slug}",
                "locale": locale,
                "index": idx,
                "slug": page.slug,
                "finish": finish or spec["finish"],
                "xyz": preset_pose(preset, idx) if preset else SPREAD_POSES[idx % len(SPREAD_POSES)],
                "raw_path": str((root / config.raw_dir / locale / "raw/iphone" / f"{page.slug}-raw.png").resolve()),
                "out_path": str(
                    (pose_manifest_path(render_root, locale, preset).parent / f"{idx:02d}-{page.slug}.png").resolve()
                ),
            }
            job.update({k: spec[k] for k in ("rim_color", "rim_energy") if k in spec})
            jobs.append(job)

    for locale in selected:
        pose_manifest_path(render_root, locale, preset).unlink(missing_ok=True)
    batch_manifest = render_root / "_batch.json"
    records = render_3d_device_batch(jobs, batch_manifest, samples=samples, blender_bin=blender_bin)["records"]
    batch_manifest.unlink(missing_ok=True)

    resolved_root = root.resolve()
    for rec in records:
        for key in ("raw_path", "asset"):
            path = Path(rec[key])
            rec[key] = str(path.relative_to(resolved_root)) if path.is_relative_to(resolved_root) else str(path)
    manifests: list[str] = []
    for locale in selected:
        path = pose_manifest_path(render_root, locale, preset)
        doc = {"locale": locale, "family": "iphone", "preset": preset, "samples": samples}
        doc["records"] = [r for r in records if r["locale"] == locale]
        path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        manifests.append(str(path))
    return {"status": "passed", "preset": preset, "renders": len(records), "manifests": manifests}
