"""Procedural stylized character features adapted from Humans (CC0).

Extracts and adapts the reusable geometry-generation algorithms from Humans
(hair caps, blue-noise root sampling, BVH-guided clump growth, tapered tube
clumps, facial hair masks, parametric eyebrows, hair/skin palettes, and
landmark-based age/face presets) to our MakeHuman-derived 19-bone faceted
character bases (`stylized_adult_male_rigged.blend`,
`stylized_adult_female_rigged.blend`, `stylized_child_rigged.blend`) without
introducing MPFB as a dependency or modifying the 19-bone rig.
"""

from __future__ import annotations

import math
from typing import Any

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector, noise
from mathutils.bvhtree import BVHTree

# ---------------------------------------------------------------------------
# Palettes & Style Catalogs (discoverable by registry / AI)
# ---------------------------------------------------------------------------

HAIR_COLORS: dict[str, tuple[float, float, float]] = {
    "black": (0.014, 0.011, 0.009),
    "dark_brown": (0.045, 0.021, 0.012),
    "brown": (0.108, 0.045, 0.019),
    "auburn": (0.195, 0.044, 0.014),
    "red": (0.320, 0.070, 0.020),
    "blond": (0.430, 0.255, 0.085),
    "ash": (0.205, 0.145, 0.098),
    "grey": (0.255, 0.235, 0.215),
    "white": (0.580, 0.550, 0.520),
}

AGE_APPEARANCES = ("child", "young", "adult", "elder")

FACE_PRESETS = (
    "neutral",
    "rugged",
    "long",
    "round",
    "fine",
    "broad",
    "severe",
    "soft",
    "jaw",
)

HAIR_STYLES: dict[str, dict[str, Any]] = {
    "none": {"cap": 0.0},
    "buzz": {"cap": 0.0025},
    "crop": {
        "cap": 0.005, "spacing": 0.022, "length": (0.042, 0.065),
        "flow": "crown", "lift": 0.04, "stiff": 0.70, "width": 0.026,
        "thick": 0.007, "gravity": 0.06, "hug": 0.003, "steps": 6,
    },
    "curly": {
        "cap": 0.005, "spacing": 0.020, "length": (0.032, 0.046),
        "flow": "crown", "lift": 0.48, "stiff": 0.30, "width": 0.022,
        "thick": 0.010, "curl": 1.15, "gravity": 0.0, "steps": 6,
    },
    "swept": {
        "cap": 0.005, "spacing": 0.024, "length": (0.075, 0.115),
        "flow": "back", "lift": 0.20, "stiff": 0.55, "width": 0.038,
        "thick": 0.009, "gravity": 0.30, "hug": 0.006, "steps": 7,
    },
    "side_part": {
        "cap": 0.005, "spacing": 0.024, "length": (0.085, 0.125),
        "flow": "part", "part_x": 0.028, "lift": 0.14, "stiff": 0.50,
        "width": 0.038, "thick": 0.009, "gravity": 0.85, "hug": 0.006,
        "cover_ears": True, "steps": 8,
    },
    "long": {
        "cap": 0.005, "spacing": 0.023, "length": (0.19, 0.26),
        "flow": "part", "part_x": 0.0, "lift": 0.08, "stiff": 0.45,
        "width": 0.038, "thick": 0.009, "gravity": 2.1, "steps": 11,
        "hug": 0.007, "cover_ears": True,
    },
    "ponytail": {
        "cap": 0.004, "spacing": 0.022, "flow": "tie",
        "tie_rel": (0.0, 0.85, 0.18), "lift": 0.06, "stiff": 0.35,
        "width": 0.034, "thick": 0.008, "hug": 0.004, "steps": 6,
        "tail": {"n": 10, "length": (0.15, 0.21), "width": 0.028},
    },
    "bun": {
        "cap": 0.004, "spacing": 0.022, "flow": "tie",
        "tie_rel": (0.0, 0.65, 0.55), "lift": 0.06, "stiff": 0.35,
        "width": 0.034, "thick": 0.008, "hug": 0.004, "steps": 6,
        "bun": {"radius": 0.036, "n": 8, "width": 0.032},
    },
    "mohawk": {
        "cap": 0.002, "spacing": 0.016, "length": (0.06, 0.09),
        "flow": "up", "lift": 0.90, "stiff": 0.85, "width": 0.026,
        "thick": 0.009, "gravity": 0.0, "band": 0.026, "steps": 6,
    },
}

HAIR_ALIASES = {
    "short": "crop",
    "short_bangs": "crop",
    "quiff": "swept",
    "sidepart": "side_part",
}

FACIAL_HAIR_STYLES: dict[str, dict[str, Any]] = {
    "none": {},
    "stubble": {"cap": 0.0018, "cheeks": 0.45, "sideburns": True},
    "short_beard": {"cap": 0.0042, "cheeks": 0.50},
    "short_sideburns": {"cap": 0.0042, "cheeks": 0.50, "sideburns": True},
    "chin_strap": {
        "cap": 0.0042, "cheeks": 0.30, "no_mustache": True,
        "sideburns": True, "jaw_band": 0.022,
    },
    "mustache": {
        "cap": 0.0028, "spacing": 0.009, "length": (0.022, 0.032),
        "lift": 0.0, "width": 0.013, "thick": 0.005, "gravity": 0.15,
        "mustache_only": True, "hug": 0.003, "steps": 5,
    },
    "goatee": {
        "cap": 0.0035, "spacing": 0.012, "length": (0.014, 0.022),
        "chin_extra": 0.035, "chin_r": 0.024, "converge": 1.8, "lift": 0.0,
        "width": 0.020, "thick": 0.007, "gravity": 0.8, "chin_only": True,
        "hug": 0.003, "steps": 6,
    },
    "full_beard": {
        "cap": 0.0055, "spacing": 0.013, "length": (0.020, 0.032),
        "chin_extra": 0.065, "chin_r": 0.036, "converge": 1.3, "lift": 0.02,
        "width": 0.022, "thick": 0.008, "gravity": 0.7, "cheeks": 0.7,
        "hug": 0.003, "sideburns": True, "steps": 7,
    },
}

EYEBROW_STYLES: dict[str, dict[str, Any]] = {
    "none": {},
    "normal": {"n": 5, "length": (0.013, 0.017), "width": 0.0085, "thick": 0.0035, "height": 1.28, "arch": 0.22, "spread": 0.12},
    "thin": {"n": 4, "length": (0.012, 0.016), "width": 0.0055, "thick": 0.0028, "height": 1.32, "arch": 0.30, "spread": 0.05},
    "bushy": {"n": 6, "length": (0.015, 0.020), "width": 0.0115, "thick": 0.0045, "height": 1.24, "arch": 0.14, "spread": 0.20},
    "straight": {"n": 5, "length": (0.013, 0.017), "width": 0.0090, "thick": 0.0035, "height": 1.26, "arch": 0.04, "spread": 0.12},
}


# ---------------------------------------------------------------------------
# Math & Geometry Helpers
# ---------------------------------------------------------------------------

def _ss(a, b, x):
    d = b - a
    denom = np.where(np.abs(d) > 1e-12, d, 1e-12)
    t = np.clip((x - a) / denom, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _unit(v):
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.maximum(n, 1e-12)


def _tangent(d, n):
    return _unit(d - n * float(np.dot(d, n)))


def resolve_hair_color(color_spec, fallback=(0.24, 0.14, 0.08)) -> tuple[float, float, float]:
    if color_spec is None:
        return tuple(float(c) for c in fallback)
    if isinstance(color_spec, str):
        key = color_spec.strip().lower().replace(" ", "_")
        if key in HAIR_COLORS:
            return HAIR_COLORS[key]
        raise ValueError(f"Unknown hair color preset {color_spec!r}. Valid: {sorted(HAIR_COLORS)}")
    if len(color_spec) >= 3:
        return (float(color_spec[0]), float(color_spec[1]), float(color_spec[2]))
    return tuple(float(c) for c in fallback)


def _make_faceted_hair_material(
    name: str,
    root_rgb: tuple[float, float, float],
    tip_rgb: tuple[float, float, float] | None = None,
    streak_rgb: tuple[float, float, float] | None = None,
    streaks: float = 0.0,
    ombre: float = 0.0,
    roughness: float = 0.72,
):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.diffuse_color = (*root_rgb, 1.0)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = float(roughness)
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.25

    if (tip_rgb is not None and ombre > 0.0) or (streak_rgb is not None and streaks > 0.0):
        vc = nt.nodes.new("ShaderNodeVertexColor")
        vc.layer_name = "ClumpData"
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(vc.outputs["Color"], sep.inputs[0])

        # R = coherent clump id (0..1), G = root->tip (0..1), B = root shadow (0.7..1.0)
        cur_col = (*root_rgb, 1.0)
        if tip_rgb is not None and ombre > 0.0:
            mix_tip = nt.nodes.new("ShaderNodeMix")
            mix_tip.data_type = "RGBA"
            mix_tip.inputs["A"].default_value = cur_col
            mix_tip.inputs["B"].default_value = (*tip_rgb, 1.0)
            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.interpolation_type = "SMOOTHSTEP"
            mr.inputs["From Min"].default_value = 0.25
            mr.inputs["From Max"].default_value = 1.0
            mr.inputs["To Max"].default_value = float(max(0.0, min(1.0, ombre)))
            nt.links.new(sep.outputs[1], mr.inputs["Value"])
            nt.links.new(mr.outputs["Result"], mix_tip.inputs["Factor"])
            cur_col = mix_tip.outputs["Result"]

        if streak_rgb is not None and streaks > 0.0:
            lt = nt.nodes.new("ShaderNodeMath")
            lt.operation = "LESS_THAN"
            lt.inputs[1].default_value = float(max(0.0, min(1.0, streaks)))
            nt.links.new(sep.outputs[0], lt.inputs[0])
            mix_st = nt.nodes.new("ShaderNodeMix")
            mix_st.data_type = "RGBA"
            if isinstance(cur_col, tuple):
                mix_st.inputs["A"].default_value = cur_col
            else:
                nt.links.new(cur_col, mix_st.inputs["A"])
            mix_st.inputs["B"].default_value = (*streak_rgb, 1.0)
            nt.links.new(lt.outputs[0], mix_st.inputs["Factor"])
            cur_col = mix_st.outputs["Result"]

        if isinstance(cur_col, tuple):
            bsdf.inputs["Base Color"].default_value = cur_col
        else:
            nt.links.new(cur_col, bsdf.inputs["Base Color"])
    else:
        bsdf.inputs["Base Color"].default_value = (*root_rgb, 1.0)

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


# ---------------------------------------------------------------------------
# StylizedHeadFrame: Landmark-derived BVH on our 19-bone BodyBase
# ---------------------------------------------------------------------------

class StylizedHeadFrame:
    """Computes head BVH, facial landmarks, and hairline/beard masks directly
    from the evaluated `*_BodyBase` mesh and 19-bone armature (no MPFB needed)."""

    # Hairline height offset above eye_z normalized by head height, by theta (0=front, 180=back)
    HAIRLINE_FRAC = [
        (0, 0.33), (30, 0.31), (52, 0.25), (66, 0.18), (74, 0.06),
        (82, -0.02), (92, 0.03), (108, -0.02), (125, -0.10), (150, -0.18), (180, -0.22),
    ]

    def __init__(self, body_obj, arm_obj):
        self.body_obj = body_obj
        self.arm_obj = arm_obj
        depsgraph = bpy.context.evaluated_depsgraph_get()
        depsgraph.update()
        eval_obj = body_obj.evaluated_get(depsgraph)
        eval_mesh = eval_obj.to_mesh()
        try:
            all_co = np.array([v.co[:] for v in eval_mesh.vertices], dtype=np.float64)
            all_polys = [tuple(p.vertices) for p in eval_mesh.polygons]
        finally:
            eval_obj.to_mesh_clear()

        hb = arm_obj.data.bones["head"]
        nb = arm_obj.data.bones["neck"]
        jb = arm_obj.data.bones["jaw"]
        self.head_bone_head = np.array(hb.head_local[:], dtype=np.float64)
        self.head_bone_tail = np.array(hb.tail_local[:], dtype=np.float64)
        self.neck_bone_head = np.array(nb.head_local[:], dtype=np.float64)
        self.jaw_bone_head = np.array(jb.head_local[:], dtype=np.float64)

        z_cut = float(self.head_bone_head[2]) - 0.025
        keep_mask = all_co[:, 2] >= z_cut
        head_indices = np.where(keep_mask)[0]
        remap = {int(old): new for new, old in enumerate(head_indices)}

        self.co = all_co[head_indices]
        self.faces = [
            tuple(remap[v] for v in poly)
            for poly in all_polys
            if all(v in remap for v in poly)
        ]
        # Smooth cranial proxy vertices (eliminates sparse-decimate spikes around ears/cheeks)
        self.proxy_co = self.co.copy()
        nb: list[list[int]] = [[] for _ in range(len(self.proxy_co))]
        for f in self.faces:
            for a, b in zip(f, f[1:] + f[:1]):
                nb[a].append(b)
                nb[b].append(a)
        for _ in range(2):
            nxt = self.proxy_co.copy()
            for idx, nbrs in enumerate(nb):
                if nbrs:
                    nxt[idx] = 0.55 * self.proxy_co[idx] + 0.45 * self.proxy_co[nbrs].mean(axis=0)
            self.proxy_co = nxt
        self.bvh_skin = self._build_bvh(self.co, self.faces)
        self.bvh = self._build_bvh(self.proxy_co, self.faces)

        # Head bounds & proportional landmarks (-Y is forward, +Z is up)
        self.min_co = self.co.min(axis=0)
        self.max_co = self.co.max(axis=0)
        self.head_h = max(0.15, float(self.max_co[2] - self.head_bone_head[2]))
        self.head_w = max(0.10, float(self.max_co[0] - self.min_co[0]))
        self.head_d = max(0.12, float(self.max_co[1] - self.min_co[1]))

        top_idx = int(np.argmax(self.co[:, 2]))
        self.top = self.co[top_idx]
        self.cy = float(0.5 * (self.min_co[1] + self.max_co[1]))
        self.crown = np.array([0.0, self.cy + 0.14 * self.head_d, float(self.top[2]) - 0.05 * self.head_h])

        # Proportional facial landmarks anchored to head height & jaw/head bones
        self.eye_z = float(self.head_bone_head[2] + 0.47 * self.head_h)
        self.eye_x = float(0.17 * self.head_w)
        self.eye_r = float(0.08 * self.head_w)
        self.eye_y = float(self.min_co[1] + 0.10 * self.head_d)

        self.nose_z = float(self.head_bone_head[2] + 0.30 * self.head_h)
        self.mouth_z = float(self.head_bone_head[2] + 0.19 * self.head_h)
        self.mouth_w = float(0.15 * self.head_w)
        self.mouth_y = float(self.min_co[1] + 0.08 * self.head_d)
        self.chin = np.array([0.0, float(self.min_co[1] + 0.16 * self.head_d), float(self.head_bone_head[2] + 0.05 * self.head_h)])

        # Ear zone: lateral extremes near eye/nose height
        self.ear_x_min = float(0.41 * self.head_w)
        self.ear_y_front = float(self.cy - 0.06 * self.head_d)
        self.ear_z_min = float(self.mouth_z - 0.02 * self.head_h)
        self.ear_z_max = float(self.eye_z + 0.14 * self.head_h)
        ear_pts = self.co[
            (np.abs(self.co[:, 0]) >= self.ear_x_min)
            & (self.co[:, 2] >= self.ear_z_min)
            & (self.co[:, 2] <= self.ear_z_max)
            & (self.co[:, 1] >= self.ear_y_front - 0.02)
        ]
        self.ear_co = ear_pts if len(ear_pts) > 0 else np.array([[self.head_w * 0.48, self.cy, self.eye_z]])
        self.domes = False

    def _build_bvh(self, pts, faces):
        bm = bmesh.new()
        verts = [bm.verts.new(p) for p in pts]
        for f in faces:
            if len(set(f)) >= 3:
                try:
                    bm.faces.new([verts[i] for i in f])
                except ValueError:
                    pass
        bm.normal_update()
        tree = BVHTree.FromBMesh(bm)
        bm.free()
        return tree

    def theta(self, P):
        return np.degrees(np.arctan2(np.abs(P[..., 0]), -(P[..., 1] - self.cy)))

    def hairline_z(self, P, recede: float = 0.0):
        th, fr = zip(*self.HAIRLINE_FRAC)
        dz = np.interp(self.theta(P), th, fr) * self.head_h
        z = self.eye_z + dz
        return z + recede * np.interp(self.theta(P), [0, 40, 60, 80], [0.025, 0.03, 0.02, 0.0])

    def ear_dist(self, P):
        d = np.full(P.shape[:-1], 1.0)
        step = max(1, len(self.ear_co) // 24)
        for e in self.ear_co[::step]:
            d = np.minimum(d, np.linalg.norm(P - e, axis=-1))
        return d

    def lip_dist(self, P):
        # Approximate lip capsule around mouth_z, mouth_y
        px = np.clip(np.abs(P[..., 0]), 0.0, self.mouth_w * 0.85)
        dx = np.abs(P[..., 0]) - px
        dy = P[..., 1] - self.mouth_y
        dz = P[..., 2] - self.mouth_z
        return np.sqrt(dx * dx + dy * dy + dz * dz)

    def hair_mask(self, P, recede: float = 0.0, soft: float = 0.005):
        up = _ss(-soft, soft, P[..., 2] - self.hairline_z(P, recede))
        # Exclude protruding ear lobes & side-head spikes cleanly
        not_ear = _ss(0.012, 0.024, self.ear_dist(P))
        return up * not_ear

    def beard_mask(
        self, P, cheeks: float = 0.5, chin_only: bool = False,
        no_mustache: bool = False, mustache_only: bool = False,
        sideburns: bool = False, jaw_band: float = 0.0, **_,
    ):
        x, y, z = P[..., 0], P[..., 1], P[..., 2]
        ax = np.abs(x)
        if mustache_only:
            return (
                _ss(self.mouth_z + 0.004, self.mouth_z + 0.009, z)
                * _ss(self.nose_z - 0.002, self.nose_z - 0.010, z)
                * _ss(self.mouth_w * 1.15, self.mouth_w * 0.75, ax)
                * _ss(self.mouth_y + 0.035, self.mouth_y + 0.010, y)
            )
        cheek_line = self.eye_z - 0.16 * self.head_h + 0.016 * cheeks - 0.22 * np.maximum(0.0, ax - 0.03)
        rise = np.zeros_like(z)
        if sideburns:
            yf = self.ear_y_front
            rise = (_ss(yf - 0.055, yf - 0.004, y) ** 1.2) * _ss(0.035, 0.055, ax)
            cheek_line = cheek_line + (self.eye_z + 0.006 - cheek_line) * rise
        m = _ss(cheek_line + 0.004, cheek_line - 0.006, z)
        if jaw_band > 0.0:
            yf = self.ear_y_front
            denom = max(0.02, yf - float(self.chin[1]))
            t = np.clip((yf - y) / denom, 0.0, 1.0)
            z0 = float(self.ear_z_min) - 0.010
            jaw_z = z0 + (float(self.chin[2]) - 0.018 - z0) * t
            band = _ss(jaw_z + jaw_band + 0.005, jaw_z + jaw_band - 0.004, z)
            m *= np.maximum(band, _ss(0.3, 0.8, rise))
        m *= _ss(self.ear_y_front + 0.006, self.ear_y_front - 0.010, y)
        m *= _ss(float(self.chin[2]) - 0.038, float(self.chin[2]) - 0.018, z)
        m *= _ss(self.mouth_y + 0.095, self.mouth_y + 0.065, y)
        m *= _ss(0.003, 0.010, self.lip_dist(P))
        m *= 1.0 - _ss(self.nose_z - 0.014, self.nose_z - 0.006, z) * _ss(0.030, 0.016, ax)
        if chin_only:
            m *= _ss(0.038, 0.024, ax) * _ss(float(self.chin[1]) + 0.035, float(self.chin[1]) + 0.012, y)
        if no_mustache:
            m *= 1.0 - _ss(self.mouth_z + 0.002, self.mouth_z + 0.008, z) * _ss(0.052, 0.034, ax)
        return m

    def nearest(self, p):
        loc, n, _, d = self.bvh_skin.find_nearest(Vector(p))
        if loc is None:
            return np.array(p, float), np.array([0.0, -1.0, 0.0]), 0.0
        return np.array(loc, float), np.array(n, float), float(d)

    def face_guard(self):
        mouth_z = self.mouth_z + 0.01
        back = self.co[(self.co[:, 1] - self.cy) > 0.02]
        if len(back) > 0:
            rr = np.hypot(back[:, 0], back[:, 1] - self.cy)
            zs = np.linspace(self.eye_z - 0.04, self.eye_z + 0.10, 14)
            rz = [rr[np.abs(back[:, 2] - z) < 0.008].max(initial=0.0) for z in zs]
            wide_z = float(zs[int(np.argmax(rz))])
        else:
            wide_z = self.eye_z + 0.03
        front_y = self.ear_y_front + 0.01
        cy = self.cy

        def guard(prev, p):
            p = np.array(p, float)
            if p[2] < wide_z and prev[2] < wide_z + 0.02:
                r0 = math.hypot(prev[0], prev[1] - cy)
                r1 = math.hypot(p[0], p[1] - cy)
                if 1e-6 < r1 < r0:
                    k = r0 / r1
                    p[0] *= k
                    p[1] = cy + (p[1] - cy) * k
            if p[2] < mouth_z and p[1] < front_y:
                if abs(p[0]) < abs(prev[0]):
                    p[0] = prev[0]
                if p[1] < prev[1]:
                    p[1] = prev[1]
            return p
        return guard


# ---------------------------------------------------------------------------
# Procedural Cap & Clump Builders (Adapted from Humans, Faceted Low-Poly)
# ---------------------------------------------------------------------------

def _coherent_ids(pts: np.ndarray, seed: int = 0, scale: float = 20.0) -> np.ndarray:
    if len(pts) == 0:
        return np.zeros(0)
    off = Vector((seed * 3.1, seed * 1.7, 0.5))
    v = np.array([noise.noise(Vector(p) * scale + off) for p in pts])
    return (np.argsort(np.argsort(v)) + 0.5) / len(v)


def _sample_roots(H: StylizedHeadFrame, mask_fn, spacing: float, seed: int = 0, thresh: float = 0.55) -> np.ndarray:
    rng = np.random.default_rng(seed)
    P = H.co
    cand = np.where(mask_fn(P) > thresh)[0]
    rng.shuffle(cand)
    out = []
    for idx in cand:
        p = P[idx]
        if not out or float(np.min(np.linalg.norm(np.array(out) - p, axis=1))) >= spacing:
            out.append(p)
    return np.array(out) if out else np.zeros((0, 3))


def _grow_spine(
    H: StylizedHeadFrame, root, flow, length: float,
    lift: float = 0.0, gravity: float = 0.0, stiff: float = 0.5,
    floor: float = 0.004, steps: int = 7, curl: float = 0.0,
    seed: int = 0, hug: float | None = None, release=None, guard=None,
) -> np.ndarray:
    loc, n, _ = H.nearest(root)
    p = loc + n * (floor * 0.5)
    d = _unit(_tangent(np.asarray(flow(p, n), float), n) + n * lift)
    pts = [p.copy()]
    step = max(1e-4, length / max(1, steps))
    ph = float(np.random.default_rng(seed).random() * 6.28)
    for i in range(steps):
        s = (i + 1) / steps
        want = _unit(np.asarray(flow(p, n), float))
        d = _unit(d * stiff + want * (1.0 - stiff) + np.array([0.0, 0.0, -1.0]) * gravity * s)
        if curl:
            d = _unit(d + _unit(np.cross(d, n)) * curl * math.sin(ph + s * 7.0))
        p = p + d * step
        loc, n, _ = H.nearest(p)
        h = float(np.dot(p - loc, n))
        if h < floor:
            p = p + n * (floor - h)
        elif hug is not None and h > floor + hug and not (release is not None and release(p)):
            p = p - n * (h - floor - hug) * 0.85
        if guard is not None:
            p = guard(pts[-1], p)
        if np.linalg.norm(p - pts[-1]) > 1e-9:
            d = _unit(p - pts[-1])
        pts.append(p.copy())
    S = np.array(pts)
    if len(S) >= 3:
        for _ in range(2):
            S[1:-1] = S[1:-1] * 0.5 + (S[:-2] + S[2:]) * 0.25
    for i in range(1, len(S)):
        loc, n, _ = H.nearest(S[i])
        h = float(np.dot(S[i] - loc, n))
        if h < floor:
            S[i] = S[i] + n * (floor - h)
        if guard is not None:
            S[i] = guard(S[i - 1], S[i])
    return S


def _build_cap_bmesh(H: StylizedHeadFrame, mask_fn, offset: float, rim: float = 0.002) -> tuple[list, list, list]:
    mv = mask_fn(H.co)
    keep_faces = [f for f in H.faces if max(mv[i] for i in f) > 0.05]
    if not keep_faces:
        return [], [], []
    used = sorted({i for f in keep_faces for i in f})
    remap = {old: new for new, old in enumerate(used)}
    verts = []
    clump_vals = []
    eff_off = max(offset, 0.008)
    for old in used:
        p = H.co[old]
        loc, n, _ = H.nearest(p)
        k = float(mv[old])
        verts.append((loc + n * (rim + (eff_off - rim) * _ss(0.0, 1.0, k))).tolist())
        clump_vals.append((1.0, 0.35, 1.0, 1.0))
    faces = [tuple(remap[i] for i in f) for f in keep_faces]
    return verts, faces, clump_vals


def _build_clumps_bmesh(
    H: StylizedHeadFrame, spines: list[np.ndarray], widths: list[float],
    thicks: list[float], rids: list[float], sides: int = 4, tip_w: float = 0.22,
) -> tuple[list, list, list]:
    V, F, C = [], [], []
    for S, w0, t0, rid in zip(spines, widths, thicks, rids):
        k = len(S)
        if k < 2:
            continue
        T = _unit(np.gradient(S, axis=0))
        seg = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(S, axis=0), axis=1))]
        L = max(float(seg[-1]), 1e-6)
        sfrac = seg / L
        rings = []
        b_prev = None
        for i in range(k - 1):
            loc, n, _ = H.nearest(S[i])
            far = float(_ss(0.008, 0.03, float(np.linalg.norm(S[i] - loc))))
            radial = _unit(np.array([S[i][0], S[i][1] - H.cy, 0.0]))
            n = _unit(n * (1.0 - far) + radial * far)
            b = _unit(np.cross(T[i], n))
            if b_prev is not None and np.dot(b, b_prev) < 0:
                b = -b
            b_prev = b
            nn = _unit(np.cross(b, T[i]))
            s = float(sfrac[i])
            w = w0 * (0.78 + 0.22 * _ss(0.0, 0.2, s)) * (1.0 - _ss(0.5, 1.0, s) * (1.0 - tip_w))
            th = t0 * (1.0 - 0.65 * _ss(0.3, 1.0, s))
            ring = []
            for j in range(sides):
                a = 2.0 * math.pi * j / sides
                ring.append(len(V))
                V.append((S[i] + b * math.cos(a) * w * 0.5 + nn * math.sin(a) * th * 0.5).tolist())
                C.append((float(rid), s, 1.0, 1.0))
            rings.append(ring)

        tip = len(V)
        V.append((S[-1] + T[-1] * 0.22 * w0 * tip_w).tolist())
        C.append((float(rid), 1.0, 1.0, 1.0))

        loc0, n0, _ = H.nearest(S[0])
        rootv = len(V)
        V.append((loc0 - n0 * 0.002 - T[0] * 0.004).tolist())
        C.append((float(rid), 0.0, 0.75, 1.0))

        for i in range(len(rings) - 1):
            for j in range(sides):
                j1 = (j + 1) % sides
                F.append((rings[i][j], rings[i][j1], rings[i + 1][j1], rings[i + 1][j]))
        for j in range(sides):
            F.append((rings[0][(j + 1) % sides], rings[0][j], rootv))
        last = len(rings) - 1
        for j in range(sides):
            F.append((rings[last][j], rings[last][(j + 1) % sides], tip))
    return V, F, C


def _create_rigged_feature_object(
    name: str, col, arm_obj, verts: list, faces: list, clump_colors: list,
    mat, jaw_blend_z: float | None = None, feature_slot: str = "hair",
):
    if not verts or not faces:
        return None
    bm = bmesh.new()
    bm_verts = [bm.verts.new(v) for v in verts]
    for f in faces:
        if len(set(f)) >= 3:
            try:
                bm.faces.new([bm_verts[i] for i in f])
            except ValueError:
                pass
    bmesh.ops.triangulate(bm, faces=list(bm.faces), quad_method="BEAUTY", ngon_method="BEAUTY")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = False
    mesh.update()

    if len(clump_colors) == len(mesh.vertices):
        att = mesh.color_attributes.new("ClumpData", "FLOAT_COLOR", "POINT")
        att.data.foreach_set("color", np.array(clump_colors, dtype=np.float32).ravel())

    obj = bpy.data.objects.new(name, mesh)
    if mat:
        obj.data.materials.append(mat)
    if obj.name not in col.objects:
        col.objects.link(obj)
    obj.parent = arm_obj
    obj.matrix_parent_inverse = Matrix.Identity(4)
    obj["feature_slot"] = feature_slot

    vg_head = obj.vertex_groups.new(name="head")
    if jaw_blend_z is not None:
        vg_jaw = obj.vertex_groups.new(name="jaw")
        for v in obj.data.vertices:
            if v.co.z < jaw_blend_z and v.co.y < 0.03:
                t = max(0.0, min(1.0, (jaw_blend_z - v.co.z) / 0.045))
                vg_jaw.add([v.index], 0.75 * t, "REPLACE")
                vg_head.add([v.index], 1.0 - 0.75 * t, "REPLACE")
            else:
                vg_head.add([v.index], 1.0, "REPLACE")
    else:
        vg_head.add(list(range(len(obj.data.vertices))), 1.0, "REPLACE")

    mod = obj.modifiers.new("Armature", "ARMATURE")
    mod.object = arm_obj
    return obj


# ---------------------------------------------------------------------------
# Feature Builders: Hair, Facial Hair, Eyebrows, Age & Face Presets
# ---------------------------------------------------------------------------

def _hair_flow_fn(H: StylizedHeadFrame, st: dict):
    kind = st["flow"]
    if kind == "crown":
        c = H.crown
        return lambda p, n: (p - c) + np.array([0.0, -0.02, -0.03])
    if kind == "back":
        return lambda p, n: np.array([0.35 * p[0] / 0.08, 1.0, -0.25])
    if kind == "part":
        x0 = st.get("part_x", 0.0)
        z0, z1 = H.eye_z + 0.025, H.eye_z + 0.08
        face_x = H.eye_x + H.eye_r * 1.8

        def f(p, n):
            side = float(_ss(z0, z1, p[2]))
            front = float(_ss(55.0, 25.0, float(H.theta(p))) * _ss(face_x, face_x - 0.02, abs(p[0])))
            side = max(side, 1.6 * front)
            return np.array([math.copysign(1.0, p[0] - x0 + 1e-6) * side, 0.3 + 0.3 * front, -0.7 * (1.0 - 0.6 * front)])
        return f
    if kind == "tie":
        rx, ry, rz = st["tie_rel"]
        t = np.array([rx * H.head_w, H.cy + ry * H.head_d * 0.5, H.eye_z + rz * H.head_h])
        return lambda p, n: t - p
    if kind == "up":
        return lambda p, n: np.array([0.0, 0.25, 1.0])
    raise KeyError(kind)


def build_hair_feature(
    H: StylizedHeadFrame, col, name_prefix: str, style: str = "crop",
    color="dark_brown", tip_color=None, streak_color=None,
    streaks: float = 0.0, ombre: float = 0.0, seed: int = 0,
):
    canonical = HAIR_ALIASES.get(style.lower(), style.lower())
    if canonical not in HAIR_STYLES:
        raise ValueError(f"Unsupported hair style {style!r}. Valid: {sorted(HAIR_STYLES)}")
    if canonical == "none":
        return None
    st = HAIR_STYLES[canonical]

    def mask_fn(P):
        m = H.hair_mask(P, st.get("recede", 0.0))
        if st.get("band"):
            band = st["band"]
            m = m * _ss(band, band * 0.6, np.abs(P[..., 0]))
        return m

    all_v, all_f, all_c = _build_cap_bmesh(H, mask_fn, st["cap"])
    if "flow" in st:
        rng = np.random.default_rng(seed)
        fl = _hair_flow_fn(H, st)
        floor = st["cap"] + 0.0015
        guard = H.face_guard()
        roots = _sample_roots(H, mask_fn, st["spacing"], seed)
        roots = np.array([r for r in roots if float(H.ear_dist(r)) > 0.015]) if len(roots) else roots
        spines, W, T, R = [], [], [], []
        for i, r in enumerate(roots):
            if st["flow"] == "tie":
                rx, ry, rz = st["tie_rel"]
                t = np.array([rx * H.head_w, H.cy + ry * H.head_d * 0.5, H.eye_z + rz * H.head_h])
                length = float(np.linalg.norm(t - r)) * 1.05
            else:
                lo, hi = st["length"]
                length = float(rng.uniform(lo, hi)) * (0.35 + 0.65 * float(_ss(0.012, 0.035, float(H.ear_dist(r)))))
            spines.append(_grow_spine(
                H, r, fl, length, lift=st.get("lift", 0.0), gravity=st.get("gravity", 0.0),
                stiff=st.get("stiff", 0.5), floor=floor + float(rng.uniform(0, 0.002)),
                steps=st.get("steps", 7), curl=st.get("curl", 0.0), seed=seed * 1000 + i,
                hug=st.get("hug"), guard=guard,
                release=lambda p: (p[2] < H.hairline_z(p) - 0.005 and float(H.theta(p)) > 112.0) or p[2] < float(H.chin[2]),
            ))
            W.append(st["width"] * float(rng.uniform(0.82, 1.18)))
            T.append(st["thick"] * float(rng.uniform(0.82, 1.18)))
            R.append(r)

        if "tail" in st:
            tl = st["tail"]
            rx, ry, rz = st["tie_rel"]
            t = np.array([rx * H.head_w, H.cy + ry * H.head_d * 0.5, H.eye_z + rz * H.head_h])
            for k in range(tl["n"]):
                a = 2.0 * math.pi * k / tl["n"] + 0.3
                r0 = t + np.array([math.cos(a) * 0.008, 0.004, math.sin(a) * 0.008])
                sp = [r0]
                d = _unit(np.array([math.cos(a) * 0.25, 0.6, -0.4]))
                L = float(rng.uniform(*tl["length"]))
                for s in range(1, 9):
                    d = _unit(d + np.array([0.0, 0.02, -0.35]) * (s / 8.0))
                    p = sp[-1] + d * (L / 8.0)
                    loc, n, _ = H.nearest(p)
                    h = float(np.dot(p - loc, n))
                    if h < 0.014 and n[1] > 0.2:
                        p = p + np.array([0.0, (0.014 - h) / n[1], 0.0])
                    sp.append(guard(sp[-1], p))
                spines.append(np.array(sp))
                W.append(tl["width"] * float(rng.uniform(0.85, 1.15)))
                T.append(st["thick"] * 1.3)
                R.append(sp[0])

        if "bun" in st:
            rad = st["bun"]["radius"]
            rx, ry, rz = st["tie_rel"]
            c = np.array([rx * H.head_w, H.cy + ry * H.head_d * 0.5, H.eye_z + rz * H.head_h])
            loc, n, _ = H.nearest(c)
            c = loc + n * rad * 0.85
            for _ in range(st["bun"].get("n", 8)):
                ax = _unit(rng.normal(size=3))
                b1 = _unit(np.cross(ax, [0.3, 0.2, 1.0]))
                b2 = np.cross(ax, b1)
                sp = [c + rad * (math.cos(u) * b1 + math.sin(u) * b2) for u in np.linspace(0.0, 1.6 * math.pi, 9)]
                spines.append(np.array(sp))
                W.append(st["bun"].get("width", 0.032) * float(rng.uniform(0.85, 1.15)))
                T.append(0.012)
                R.append(sp[0])

        rids = _coherent_ids(np.array(R), seed=seed) if R else np.zeros(0)
        cv, cf, cc = _build_clumps_bmesh(H, spines, W, T, rids.tolist(), sides=4)
        off = len(all_v)
        all_v.extend(cv)
        all_c.extend(cc)
        all_f.extend(tuple(i + off for i in f) for f in cf)

    root_rgb = resolve_hair_color(color)
    tip_rgb = resolve_hair_color(tip_color, root_rgb) if tip_color is not None else None
    str_rgb = resolve_hair_color(streak_color, root_rgb) if streak_color is not None else None
    mat = _make_faceted_hair_material(f"{name_prefix}_HairMat", root_rgb, tip_rgb, str_rgb, streaks, ombre)
    return _create_rigged_feature_object(
        f"{name_prefix}_Hair_{canonical}", col, H.arm_obj, all_v, all_f, all_c, mat, feature_slot="hair"
    )


def build_facial_hair_feature(
    H: StylizedHeadFrame, col, name_prefix: str, style: str = "none",
    color="dark_brown", seed: int = 0,
):
    key = style.lower()
    if key not in FACIAL_HAIR_STYLES:
        raise ValueError(f"Unsupported facial hair style {style!r}. Valid: {sorted(FACIAL_HAIR_STYLES)}")
    if key == "none":
        return None
    st = FACIAL_HAIR_STYLES[key]
    rng = np.random.default_rng(seed + 77)
    mask_fn = lambda P: H.beard_mask(P, **st)

    all_v, all_f, all_c = _build_cap_bmesh(H, mask_fn, st["cap"], rim=-0.0008)
    if "length" in st:
        chin = H.chin
        conv = st.get("converge", 0.0)

        def flow(p, n):
            above = float(_ss(H.mouth_z - 0.004, H.mouth_z + 0.006, p[2]) * _ss(H.mouth_w * 1.4, H.mouth_w * 0.9, abs(p[0])))
            if st.get("mustache_only"):
                above = 1.0
            below = float(_ss(float(chin[2]), float(chin[2]) - 0.03, p[2]))
            down = np.array([-p[0] * conv * 10.0 * below, -0.15 - 0.55 * below, -1.0])
            side = np.array([math.copysign(1.0, p[0] + 1e-6), -0.3, -0.45])
            return down * (1.0 - above) + side * above

        chin_pt = np.array([0.0, float(chin[1]), float(chin[2]) - 0.01])
        floor = st["cap"] + 0.001
        roots = _sample_roots(H, mask_fn, st["spacing"], seed + 5, thresh=0.45)
        if st.get("sideburns"):
            base_fn = lambda P: H.beard_mask(P, **dict(st, sideburns=False))
            roots = np.array([r for r in roots if float(base_fn(r)) > 0.45]) if len(roots) else roots
        spines, W, T, R = [], [], [], []
        for i, r in enumerate(roots):
            lo, hi = st["length"]
            L = float(rng.uniform(lo, hi))
            chin_w = 0.0
            if st.get("chin_extra"):
                d = float(np.linalg.norm((r - chin_pt) * np.array([1.0, 0.6, 1.3])))
                chin_w = float(math.exp(-0.5 * (d / st["chin_r"]) ** 2))
                L += st["chin_extra"] * chin_w * float(rng.uniform(0.85, 1.1))
            if r[2] < chin[2] - 0.008:
                L *= 0.35 + 0.65 * chin_w
            front = float(_ss(H.ear_y_front - 0.005, float(chin[1]) + 0.03, r[1]))
            L *= 0.35 + 0.65 * front
            above_mouth = r[2] > H.mouth_z + 0.004
            if float(H.lip_dist(r)) < (0.006 if above_mouth else 0.005):
                continue
            if above_mouth:
                L = min(L, 0.028)
            spines.append(_grow_spine(
                H, r, flow, L, lift=st.get("lift", 0.0),
                gravity=0.15 if above_mouth else st.get("gravity", 0.0),
                stiff=0.55, floor=floor + float(rng.uniform(0, 0.002)),
                steps=st.get("steps", 6), seed=seed * 1000 + i,
                hug=st.get("hug"), release=lambda p: p[2] < float(chin[2]) - 0.006,
            ))
            W.append(st["width"] * float(rng.uniform(0.82, 1.18)))
            T.append(st["thick"] * float(rng.uniform(0.82, 1.18)))
            R.append(float(rng.random()))

        cv, cf, cc = _build_clumps_bmesh(H, spines, W, T, R, sides=4)
        off = len(all_v)
        all_v.extend(cv)
        all_c.extend(cc)
        all_f.extend(tuple(i + off for i in f) for f in cf)

    root_rgb = resolve_hair_color(color)
    mat = _make_faceted_hair_material(f"{name_prefix}_BeardMat", root_rgb, roughness=0.78)
    jaw_z = None if st.get("mustache_only") else float(H.mouth_z - 0.008)
    return _create_rigged_feature_object(
        f"{name_prefix}_Beard_{key}", col, H.arm_obj, all_v, all_f, all_c, mat,
        jaw_blend_z=jaw_z, feature_slot="facial_hair",
    )


def build_eyebrows_feature(
    H: StylizedHeadFrame, col, name_prefix: str, style: str = "normal",
    color="dark_brown", seed: int = 0,
):
    key = style.lower()
    if key not in EYEBROW_STYLES:
        raise ValueError(f"Unsupported eyebrow style {style!r}. Valid: {sorted(EYEBROW_STYLES)}")
    if key == "none":
        return None
    st = EYEBROW_STYLES[key]
    rng = np.random.default_rng(seed + 31)
    spines, W, T, R = [], [], [], []
    for sx in (-1.0, 1.0):
        cx = H.eye_x
        r = H.eye_r
        inner, outer = cx - 0.85 * r, cx + 1.45 * r
        n = st["n"]
        for k in range(n):
            for row in (-1, 1):
                t = (k + float(rng.uniform(0.0, 0.7))) / n
                arch = math.sin((t ** 0.8) * math.pi)
                x = inner + (outer - inner) * t
                z = H.eye_z + r * (st["height"] + st["arch"] * arch - 0.10 * t) + row * r * st["spread"] * 0.5 * (1.0 - t)
                p0 = np.array([sx * x, H.eye_y - 0.025, z])
                loc, _, _ = H.nearest(p0)
                t2 = min(t + 0.08, 1.0)
                x2 = inner + (outer - inner) * t2
                z2 = H.eye_z + r * (st["height"] + st["arch"] * math.sin((t2 ** 0.8) * math.pi) - 0.10 * t2)
                along = np.array([sx * (x2 - x), 0.0, z2 - z])
                up = np.array([sx * 0.3, 0.0, 1.0])
                w_up = 0.5 * max(0.0, 0.25 - t) / 0.25
                d = _unit(_unit(along) * (1.0 - w_up) + up * w_up)
                L = float(rng.uniform(*st["length"])) * (1.0 - 0.35 * t)
                spines.append(_grow_spine(H, loc, lambda p, nn, d=d: d, L, floor=0.0035, steps=4, stiff=0.85, seed=seed * 100 + k))
                W.append(st["width"] * float(rng.uniform(0.85, 1.15)) * (1.0 - 0.35 * t))
                T.append(st["thick"])
                R.append(1.0)

    cv, cf, cc = _build_clumps_bmesh(H, spines, W, T, R, sides=4)
    root_rgb = resolve_hair_color(color)
    mat = _make_faceted_hair_material(f"{name_prefix}_BrowMat", root_rgb, roughness=0.75)
    return _create_rigged_feature_object(
        f"{name_prefix}_Brows_{key}", col, H.arm_obj, cv, cf, cc, mat, feature_slot="eyebrows"
    )


def apply_age_and_face_preset(
    body_obj, arm_obj, age_appearance: str = "adult", face_preset: str = "neutral",
):
    """Apply subtle landmark-relative facial & age proportion adjustments directly
    to `BodyBase` via a non-destructive ShapeKey (preserves `DECIMATE 0.06` and
    the 19-bone rig)."""
    age = age_appearance.lower()
    preset = face_preset.lower()
    if age not in AGE_APPEARANCES:
        raise ValueError(f"Unsupported age_appearance {age_appearance!r}. Valid: {AGE_APPEARANCES}")
    if preset not in FACE_PRESETS:
        raise ValueError(f"Unsupported face_preset {face_preset!r}. Valid: {FACE_PRESETS}")
    if age == "adult" and preset == "neutral":
        return

    hb = arm_obj.data.bones["head"]
    z_cut = float(hb.head_local[2]) - 0.01
    head_verts = [v for v in body_obj.data.vertices if v.co.z >= z_cut]
    if not head_verts:
        return

    min_x = min(v.co.x for v in head_verts)
    max_x = max(v.co.x for v in head_verts)
    min_y = min(v.co.y for v in head_verts)
    max_y = max(v.co.y for v in head_verts)
    max_z = max(v.co.z for v in head_verts)
    head_w = max(0.08, max_x - min_x)
    head_h = max(0.12, max_z - z_cut)
    eye_z = z_cut + 0.44 * head_h
    mouth_z = z_cut + 0.19 * head_h
    cy = 0.5 * (min_y + max_y)

    if not body_obj.data.shape_keys:
        body_obj.shape_key_add(name="Basis", from_mix=False)
    sk = body_obj.shape_key_add(name=f"Feature_{age}_{preset}", from_mix=False)
    sk.value = 1.0

    # Preset weights
    jaw_w = 0.0
    face_len = 0.0
    face_wid = 0.0
    cheek_pinch = 0.0
    brow_drop = 0.0

    if age == "elder":
        cheek_pinch += 0.035
        brow_drop += 0.025
        jaw_w -= 0.015
    elif age == "child":
        face_wid += 0.03
        jaw_w -= 0.03

    if preset == "rugged":
        jaw_w += 0.06
        brow_drop += 0.02
    elif preset == "long":
        face_len += 0.05
        face_wid -= 0.04
    elif preset == "round":
        face_len -= 0.04
        face_wid += 0.05
    elif preset == "fine":
        jaw_w -= 0.05
        face_wid -= 0.02
    elif preset == "broad":
        face_wid += 0.06
        jaw_w += 0.04
    elif preset == "severe":
        cheek_pinch += 0.05
        brow_drop += 0.03
    elif preset == "soft":
        jaw_w -= 0.03
        face_wid += 0.02
    elif preset == "jaw":
        jaw_w += 0.08

    for v in head_verts:
        p = v.co.copy()
        tz = max(0.0, min(1.0, (p.z - z_cut) / head_h))
        # Jaw width (lower third)
        jaw_fac = max(0.0, 1.0 - abs(tz - 0.18) / 0.25)
        p.x *= 1.0 + face_wid + jaw_w * jaw_fac
        # Vertical length
        p.z = z_cut + (p.z - z_cut) * (1.0 + face_len)
        # Cheek hollowing (elder / severe)
        if cheek_pinch > 0.0 and p.y < cy:
            cf = max(0.0, 1.0 - abs(p.z - (mouth_z + 0.05 * head_h)) / (0.16 * head_h))
            ef = max(0.0, min(1.0, abs(p.x) / (0.35 * head_w)))
            p.x *= 1.0 - cheek_pinch * cf * ef
        # Brow drop (elder / rugged / severe)
        if brow_drop > 0.0 and p.y < cy:
            bf = max(0.0, 1.0 - abs(p.z - (eye_z + 0.08 * head_h)) / (0.12 * head_h))
            p.z -= brow_drop * head_h * bf
        sk.data[v.index].co = p


def apply_character_features(
    arm_obj, body_obj, col, name_prefix: str, *,
    archetype: str = "adult_male",
    hair: dict[str, Any] | None = None,
    facial_hair: dict[str, Any] | None = None,
    eyebrows: dict[str, Any] | None = None,
    age_appearance: str = "adult",
    face_preset: str = "neutral",
    seed: int = 0,
) -> list:
    """Apply age/face presets and generate rig-bound Hair, Beard, and Eyebrows
    onto an existing 19-bone character (`BodyBase` + `arm_obj`)."""
    age = age_appearance.lower()
    if archetype == "child" and age == "adult":
        age = "child"

    apply_age_and_face_preset(body_obj, arm_obj, age_appearance=age, face_preset=face_preset)
    H = StylizedHeadFrame(body_obj, arm_obj)
    created = []

    default_hair_color = "grey" if age == "elder" else "dark_brown"

    if hair and hair.get("style", "none") != "none":
        h_obj = build_hair_feature(
            H, col, name_prefix,
            style=hair.get("style", "crop"),
            color=hair.get("color", default_hair_color),
            tip_color=hair.get("tip_color"),
            streak_color=hair.get("streak_color"),
            streaks=float(hair.get("streaks", 0.0)),
            ombre=float(hair.get("ombre", 0.0)),
            seed=seed,
        )
        if h_obj:
            created.append(h_obj)

    if facial_hair and facial_hair.get("style", "none") != "none":
        if age == "child" or archetype == "child":
            pass  # Children do not receive facial hair
        else:
            fh_color = facial_hair.get("color", hair.get("color", default_hair_color) if hair else default_hair_color)
            b_obj = build_facial_hair_feature(
                H, col, name_prefix,
                style=facial_hair.get("style", "none"),
                color=fh_color,
                seed=seed,
            )
            if b_obj:
                created.append(b_obj)

    if eyebrows and eyebrows.get("style", "none") != "none":
        eb_color = eyebrows.get("color", hair.get("color", default_hair_color) if hair else default_hair_color)
        eb_obj = build_eyebrows_feature(
            H, col, name_prefix,
            style=eyebrows.get("style", "normal"),
            color=eb_color,
            seed=seed,
        )
        if eb_obj:
            created.append(eb_obj)

    return created
