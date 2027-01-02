"""Head review renders: front / profile / three-quarter.

Reproducible visual gate for the board head (v25 shape taper; v24 anatomical
volumes). Run INSIDE Blender from the repo root:

    blender --background --factory-startup \
        --python character_factory/review_head.py

Builds the board_man preset, then renders three head
close-ups (Eevee, 720x720) to build_output/head_review/:
head_front.png, head_profile.png, head_three_quarter.png.
Old PNGs in that folder are deleted first (so a stale
render can never be mistaken for a fresh one), each
render is written to its explicit filename above (no
frame-number suffix), and the full path, file size and
modification timestamp are printed after each render.
Optional args after ``--``: ``--preset NAME --out DIR``.

No GitHub Actions workflow exists in this repo, so these
renders are produced on Bruk's machine; until he reviews
them, whether the head matches the customization board is
UNVERIFIED.
"""

from __future__ import annotations

import datetime
import glob
import math
import os
import sys

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402

from character_factory import blender_build  # noqa: E402
from character_factory.measurements import measure  # noqa: E402
from character_factory.presets import compose_spec  # noqa: E402


def _look_at(obj, target):
    direction = Vector(target) - obj.location
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def _clear_old_pngs(out_dir):
    """Delete stale review PNGs so old renders (same names)
    can never be mistaken for fresh ones. Top level only;
    the build/ subfolder is left alone."""
    removed = []
    for path in sorted(glob.glob(os.path.join(out_dir, "*.png"))):
        os.remove(path)
        removed.append(os.path.abspath(path))
    print(f"REVIEW CLEAR removed {len(removed)} old PNG(s) "
          f"from {os.path.abspath(out_dir)}")
    for path in removed:
        print(f"REVIEW CLEAR deleted {path}")
    return removed


def _report_fresh(path):
    """Print full path + size + timestamp proving freshness,
    and fail loud if the explicit file was not written."""
    path = os.path.abspath(path)
    if not os.path.isfile(path):
        raise RuntimeError(
            f"review render missing, expected explicit file: {path}")
    stat = os.stat(path)
    stamp = datetime.datetime.fromtimestamp(
        stat.st_mtime).isoformat(timespec="seconds")
    print(f"REVIEW RENDER {path} size={stat.st_size} bytes "
          f"modified={stamp}")
    return path


def main(argv):
    preset, out_dir = "board_man", os.path.join(
        _REPO_ROOT, "build_output", "head_review")
    it = iter(argv)
    for arg in it:
        if arg == "--preset":
            preset = next(it)
        elif arg == "--out":
            out_dir = next(it)
    out_dir = os.path.abspath(out_dir)
    os.makedirs(out_dir, exist_ok=True)
    _clear_old_pngs(out_dir)

    build_out = os.path.join(out_dir, "build")
    blender_build.main(["--preset", preset, "--out", build_out])

    m = measure(compose_spec(preset, {}))
    head_c = Vector((0.0, 0.0, (m.z_chin + m.z_crown) / 2))
    dist = m.head_height * 2.6

    scene = bpy.context.scene
    # Blender 5.1 enum is BLENDER_EEVEE; 4.2-5.0 used
    # BLENDER_EEVEE_NEXT. Try both, never assume.
    for engine in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
        try:
            scene.render.engine = engine
            break
        except TypeError:
            continue
    scene.render.resolution_x = 720
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    # Explicit .png filenames below are written as-is,
    # never with a frame-number suffix appended.
    scene.render.use_file_extension = True
    scene.render.film_transparent = False
    if scene.world is None:
        scene.world = bpy.data.worlds.new("World")
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (0.16, 0.17, 0.20, 1.0)
        bg.inputs[1].default_value = 0.35  # v36 less wash

    # v36 pale-skin root cause: blender_build step 11
    # already added the preset studio rig (650+180+420W
    # warm_key); review then added MORE lights on top,
    # washing tan albedo pale pink. Disable every built
    # light; review owns exactly two lights below.
    for obj in list(bpy.data.objects):
        if obj.type == "LIGHT":
            obj.hide_render = True
            obj.hide_viewport = True
    # Warm key + cool rim, board studio direction.
    for name, loc, energy, color in (
            ("ReviewKey", (1.2, -1.6, head_c.z + 0.7), 55,
             (1.0, 0.88, 0.76)),
            ("ReviewRim", (-1.4, 1.2, head_c.z + 0.5), 35,
             (0.65, 0.78, 1.0))):
        light = bpy.data.lights.new(name, "AREA")
        light.energy, light.color = energy, color
        light.shape, light.size = "DISK", 0.8
        obj = bpy.data.objects.new(name, light)
        scene.collection.objects.link(obj)
        obj.location = loc
        _look_at(obj, head_c)

    # v36: AgX + negative exposure; with studio rig
    # disabled and darker tan albedo, skin must read
    # warm tan, not pale pink (Bruk v35 screenshot).
    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "Medium High Contrast"
        scene.view_settings.exposure = -0.55
    except Exception:
        pass
    cam_data = bpy.data.cameras.new("ReviewCam")
    cam_data.lens = 70
    cam = bpy.data.objects.new("ReviewCam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam

    views = {
        "head_front": (0.0, -dist, head_c.z + 0.02),
        "head_profile": (dist, 0.0, head_c.z + 0.02),
        "head_three_quarter": (
            dist * math.sin(math.radians(38)),
            -dist * math.cos(math.radians(38)),
            head_c.z + 0.05),
    }
    for name, loc in views.items():
        cam.location = loc
        _look_at(cam, head_c)
        # Explicit final filename, e.g. .../head_front.png
        # (no #### placeholder, no frame suffix).
        target = os.path.join(out_dir, name + ".png")
        scene.render.filepath = target
        bpy.ops.render.render(write_still=True)
        # If a Blender build still appended a frame number
        # (head_front0001.png), move it onto the explicit
        # name so only the expected file remains.
        if not os.path.isfile(target):
            suffixed = sorted(glob.glob(
                os.path.join(out_dir, name + "[0-9]*.png")))
            if suffixed:
                os.replace(suffixed[-1], target)
        _report_fresh(target)
    print("HEAD REVIEW OK - visual verdict is Bruk's, "
          "board match UNVERIFIED until reviewed")


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] \
        if "--" in sys.argv else []
    main(argv)
