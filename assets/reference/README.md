# MakeHuman reference geometry

- Asset: `makehuman_base.obj`
- Source: https://github.com/makehumancommunity/mpfb2/blob/master/src/mpfb/data/3dobjs/base.obj
- Original project: MakeHuman / MPFB2
- License: CC0 (the OBJ file header explicitly states that the asset was released as CC0 in September 2020).
- Copyright notice in the source asset: Data Collection AB, Joel Palmius, and Jonas Hauquie.

The active character foundation uses the complete primary `body` group, not an
isolated head or a mixture of source and procedural body parts. Source bounds
are measured from vertices referenced by that group. The geometry is converted
from MakeHuman Y-up / +Z-forward into Blender -Y-forward / +Z-up coordinates
and fitted with one uniform scale so its proportions remain intact. Whole-body
faceting is applied consistently by the local Blender builder.

The MPFB add-on, its GPLv3 Python implementation, and its runtime dependencies
are not included. The vendored OBJ is the only MakeHuman runtime asset.
