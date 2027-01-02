"""Head review renders: front / profile / three-quarter.

Reproducible visual gate for the board head (v25 shape taper; v24 anatomical
volumes). Run INSIDE Blender from the repo root:

    blender --background --factory-startup \
        --python character_factory/review_head.py

Builds the board_man preset, then renders three head
close-ups (Eevee, 720x720) to build_output/head_review/:
head_front.png, head_profile.png, head_three_quarter.png.
Optional args after ``--``: ``--preset NAME --out DIR``.

No GitHub Actions workflow exists in this repo, so these
renders are produced on Bruk's machine; until he reviews
them, whether the head matches the customization board is
UNVERIFIED.
"""

from __future__ import annotations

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


def main(argv):
    preset, out_dir = "board_man", os.path.join(
        _REPO_ROOT, "build_output", "head_review")
    it = iter(argv)
    for arg in it:
        if arg == "--preset":
            preset = next(it)
        elif arg == "--out":
            out_dir = next(it)
    os.makedirs(out_dir, exist_ok=True)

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
    scene.render.film_transparent = False
    if scene.world is None:
        scene.world = bpy.data.worlds.new("World")
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (0.16, 0.17, 0.20, 1.0)
        bg.inputs[1].default_value = 0.55

    # Warm key + cool rim, board studio direction.
    for name, loc, energy, color in (
            ("ReviewKey", (1.2, -1.6, head_c.z + 0.7), 95,
             (1.0, 0.88, 0.76)),
            ("ReviewRim", (-1.4, 1.2, head_c.z + 0.5), 65,
             (0.65, 0.78, 1.0))):
        light = bpy.data.lights.new(name, "AREA")
        light.energy, light.color = energy, color
        light.shape, light.size = "DISK", 0.8
        obj = bpy.data.objects.new(name, light)
        scene.collection.objects.link(obj)
        obj.location = loc
        _look_at(obj, head_c)

    # v25: v24 review lights (260+180W) washed board tan
    # skin pale pink; AgX + slight negative exposure.
    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "Medium High Contrast"
        scene.view_settings.exposure = -0.35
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
        scene.render.filepath = os.path.join(out_dir, name + ".png")
        bpy.ops.render.render(write_still=True)
        print(f"REVIEW RENDER {scene.render.filepath}")
    print("HEAD REVIEW OK - visual verdict is Bruk's, "
          "board match UNVERIFIED until reviewed")


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] \
        if "--" in sys.argv else []
    main(argv)
