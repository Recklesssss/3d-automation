"""Assemble the Trinity Short scene from the ordered Blender script parts."""
from pathlib import Path

PARTS_DIR = Path(__file__).resolve().parent / "parts"
for part_path in sorted(PARTS_DIR.glob("[0-9][0-9]_*.py")):
    source = part_path.read_text(encoding="utf-8")
    exec(compile(source, str(part_path), "exec"), globals())
