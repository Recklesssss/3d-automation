"""Render the saved Trinity short as a silent vertical H.264 video."""
from pathlib import Path
import bpy

scene = bpy.context.scene
out = Path(bpy.data.filepath).resolve().parent
out.mkdir(parents=True, exist_ok=True)
scene.render.resolution_x = 720
scene.render.resolution_y = 1280
scene.render.resolution_percentage = 100
scene.render.fps = 24
scene.render.image_settings.file_format = "FFMPEG"
scene.render.filepath = str(out / "trinity_short.mp4")
scene.render.image_settings.color_mode = "RGB"
scene.render.image_settings.color_depth = "8"
scene.render.ffmpeg.format = "MPEG4"
scene.render.ffmpeg.codec = "H264"
scene.render.ffmpeg.constant_rate_factor = "MEDIUM"
scene.render.ffmpeg.ffmpeg_preset = "GOOD"
bpy.ops.render.render(animation=True)
print(f"TRINITY_RENDER_READY: {out / 'trinity_short.mp4'}", flush=True)
