"""Garment dimensions derived from body measurements.

Facade: the implementation lives in wardrobe_core.py
(constants, profiles, spec dataclasses, skin stations),
wardrobe_garments.py (tee/outer/bottom specs, covered-skin
mask) and wardrobe_extract.py (artist extraction contract,
audits, hair) — split for the push-size limit, behaviour
identical. Everything is re-exported here so
``from character_factory.wardrobe import ...`` and
``wardrobe.<name>`` are unchanged.

Method (v11-v13): pro artists duplicate the body faces a
garment covers, offset along normals by ease, Solidify,
transfer body weights, hide covered skin, and sew torso +
sleeves / pelvis + legs into one connected mesh per layer.
garment_extraction_plan() is the pure face-region contract;
cloth.py + blender_build execute it. Every garment
dimension is body measurement + named ease allowance.
"""

from __future__ import annotations

from character_factory.wardrobe_core import *  # noqa: F401,F403
from character_factory.wardrobe_garments import *  # noqa: F401,F403
from character_factory.wardrobe_extract import *  # noqa: F401,F403
from character_factory import wardrobe_core as _core
from character_factory import wardrobe_garments as _garments
from character_factory import wardrobe_extract as _extract

__all__ = list(dict.fromkeys(
    _core.__all__ + _garments.__all__ + _extract.__all__))
