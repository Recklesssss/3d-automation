"""Render the saved short to a resumable PNG frame sequence."""
import bpy
from pathlib import Path

s=bpy.context.scene
out=Path(bpy.data.filepath).parent
(out/"frames").mkdir(exist_ok=True)
s.render.filepath=str(out/"frames"/"frame_")
bpy.ops.render.render(animation=True)
