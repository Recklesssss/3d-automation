"""Mobility modules: wheelchair + cane — pure Python, no bpy.

Bruk (2027-01-01): the modular lineup needs an old woman, a man
in a wheelchair, and a woman with a cane. Mobility is a module
slot like hair/top: ``spec["mobility"]`` is none/wheelchair/cane
(validated in measurements.py), presets select
``mobility/wheelchair`` / ``mobility/cane``, and this module
computes everything the builder needs from the frozen
Measurements — prop dimensions AND the pose joint targets — so
the geometry is unit-testable without Blender.

Pose only: gait and hand/finger GEOMETRY are locked; mobility
rotates pose bones to the joint targets computed here and adds
prop meshes. Nothing here changes a measurement.

Character faces -Y, left is +X (measurements convention).
Wheelchair: seated — thigh horizontal forward, shin vertical,
feet on footrests, hands on the push rims, hips dropped so the
seat sits under the pelvis. Cane: standing with a slight
forward lean, right hand on the cane handle, cane tip on the
ground beside/ahead of the foot.
"""

from __future__ import annotations

import math

# Named proportions (fractions of height unless metres).
WHEEL_RADIUS_FRAC = 0.178     # rear wheel ~0.31m at 1.75m
CASTER_RADIUS_FRAC = 0.043    # front caster ~0.075m
SEAT_DEPTH_FRAC = 0.24
BACK_HEIGHT_FRAC = 0.27       # backrest above the seat
FOOTREST_Z = 0.07             # footplate centre height (m)
ANKLE_SEATED_Z = 0.13         # ankle above footplate (m)
CANE_TOP_HIP_OFFSET = 0.03    # cane handle just above hip joint
CANE_LEAN_DEG = 6.0           # slight forward lean, cane user
SEATED_LEAN_DEG = 4.0         # slight forward lean, seated


def _sub(a, b):
    return tuple(a[i] - b[i] for i in range(3))


def _add(a, b):
    return tuple(a[i] + b[i] for i in range(3))


def _scale(a, s):
    return tuple(a[i] * s for i in range(3))


def _len(a):
    return math.sqrt(sum(v * v for v in a))


def _norm(a):
    n = _len(a) or 1.0
    return _scale(a, 1.0 / n)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def two_bone_elbow(shoulder, wrist, upper_len, fore_len, pole):
    """Elbow position for shoulder->wrist with segment lengths.

    Classic two-bone IK: elbow on the circle defined by the two
    segment lengths, pushed toward ``pole`` direction. Wrist
    targets in the plans below are reachable by construction;
    the distance is clamped defensively so a pose can never
    stretch a locked segment.
    """
    to_wrist = _sub(wrist, shoulder)
    dist = min(_len(to_wrist), (upper_len + fore_len) * 0.999)
    dist = max(dist, abs(upper_len - fore_len) * 1.001)
    direction = _norm(to_wrist)
    # Distance from shoulder to the elbow circle plane (law of
    # cosines), then the circle radius.
    a = (upper_len ** 2 - fore_len ** 2 + dist ** 2) / (2 * dist)
    h = math.sqrt(max(0.0, upper_len ** 2 - a ** 2))
    # Pole component perpendicular to the shoulder->wrist axis.
    perp = _sub(pole, _scale(direction,
                             sum(pole[i] * direction[i]
                                 for i in range(3))))
    perp = _norm(perp) if _len(perp) > 1e-6 else (0.0, 1.0, 0.0)
    return _add(_add(shoulder, _scale(direction, a)),
                _scale(perp, h))


def _arm_targets(m, side_sign, shoulder, wrist, pole):
    elbow = two_bone_elbow(shoulder, wrist, m.upper_arm_length,
                           m.forearm_length, pole)
    return {"shoulder": shoulder, "elbow": elbow, "wrist": wrist}


def wheelchair_plan(m) -> dict:
    """Seated pose targets + wheelchair prop dimensions."""
    hip_x = m.joint_hip[0]
    knee_z = ANKLE_SEATED_Z + m.shin_length
    hip_z = knee_z                      # thigh horizontal
    drop = m.z_hip - hip_z              # hips/shoulder drop
    knee_y = -m.thigh_length            # thigh forward (-Y)
    seat_top_z = hip_z - m.hip_depth * 0.42
    seat_depth = SEAT_DEPTH_FRAC * m.height_m
    wheel_r = WHEEL_RADIUS_FRAC * m.height_m
    wheel_x = m.hip_width / 2 + 0.085
    wheel_center_y = 0.06
    caster_r = CASTER_RADIUS_FRAC * m.height_m
    caster_y = knee_y - 0.06
    joints = {}
    for side, sign in (("L", 1), ("R", -1)):
        hip = (sign * hip_x, 0.0, hip_z)
        knee = (sign * hip_x, knee_y, knee_z)
        ankle = (sign * hip_x, knee_y, ANKLE_SEATED_Z)
        joints[f"leg.{side}"] = {"hip": hip, "knee": knee,
                                 "ankle": ankle}
        # Shoulder after seated lean about the hip + hip drop,
        # matching the builder's rigid torso transform.
        lean = math.radians(SEATED_LEAN_DEG)
        dz = m.joint_shoulder[2] - m.z_hip
        shoulder = (sign * m.joint_shoulder[0],
                    -dz * math.sin(lean),
                    m.z_hip + dz * math.cos(lean) - drop)
        # Hand on the push rim, top-rear of the rear wheel.
        wrist = (sign * wheel_x, wheel_center_y + wheel_r * 0.38,
                 wheel_r * 2 - 0.02)
        pole = (sign * 0.7, 0.55, -0.45)  # elbow out/back/down
        joints[f"arm.{side}"] = _arm_targets(
            m, sign, shoulder, wrist, pole)
    return {
        "mobility": "wheelchair",
        "hip_drop_m": drop,
        "lean_deg": SEATED_LEAN_DEG,
        "joints": joints,
        "seat": {"center": (0.0, -seat_depth * 0.08,
                            seat_top_z - 0.025),
                 "size": (m.hip_width + 0.06, seat_depth, 0.05),
                 "top_z": seat_top_z},
        "backrest": {"center": (0.0, seat_depth * 0.46,
                                seat_top_z
                                + BACK_HEIGHT_FRAC * m.height_m / 2),
                     "size": (m.hip_width + 0.04, 0.045,
                              BACK_HEIGHT_FRAC * m.height_m)},
        "wheel": {"radius": wheel_r, "x": wheel_x,
                  "center_y": wheel_center_y,
                  "center_z": wheel_r},   # touches ground z=0
        "caster": {"radius": caster_r, "x": hip_x + 0.03,
                   "center_y": caster_y, "center_z": caster_r},
        "footrest": {"center_y": knee_y - m.foot_length * 0.28,
                     "z": FOOTREST_Z, "x": hip_x,
                     "size": (m.foot_width + 0.05,
                              m.foot_length * 0.85, 0.02)},
        "armrest_z": seat_top_z + 0.19,
        "push_handle_z": seat_top_z + BACK_HEIGHT_FRAC * m.height_m,
    }


def cane_plan(m) -> dict:
    """Standing cane pose targets + cane prop dimensions.

    Cane in the character's right hand (-X), handle at hip
    height, tip on the ground slightly ahead of the foot;
    slight forward lean toward the cane.
    """
    cane_x = -(m.hip_width / 2 + 0.20)
    top = (cane_x, -0.06, m.z_hip + CANE_TOP_HIP_OFFSET)
    tip = (cane_x - 0.02, -0.16, 0.0)
    lean = math.radians(CANE_LEAN_DEG)
    # Shoulder after leaning about the hip point (forward = -Y).
    def leaned(point):
        y, z = point[1], point[2] - m.z_hip
        return (point[0],
                y * math.cos(lean) - z * math.sin(lean),
                m.z_hip + y * math.sin(lean) + z * math.cos(lean))
    joints = {}
    # Right arm reaches down to the cane handle.
    shoulder_r = leaned((-m.joint_shoulder[0], 0.0,
                         m.joint_shoulder[2]))
    joints["arm.R"] = _arm_targets(
        m, -1, shoulder_r, top, pole=(-0.6, 0.6, -0.3))
    # Left arm relaxed down beside the thigh.
    shoulder_l = leaned(m.joint_shoulder)
    wrist_l = (m.hip_width / 2 + 0.10, -0.03, m.z_hip - 0.04)
    joints["arm.L"] = _arm_targets(
        m, 1, shoulder_l, wrist_l, pole=(0.6, 0.6, -0.3))
    return {
        "mobility": "cane",
        "hip_drop_m": 0.0,
        "lean_deg": CANE_LEAN_DEG,
        "joints": joints,
        "cane": {"top": top, "tip": tip,
                 "handle_radius": 0.055,
                 "shaft_radius": 0.011},
    }


def mobility_plan(m) -> dict | None:
    """Plan for the measured mobility selection (None = none)."""
    if m.mobility == "wheelchair":
        return wheelchair_plan(m)
    if m.mobility == "cane":
        return cane_plan(m)
    return None


def mobility_audit(m) -> dict:
    """Numeric proof the pose/prop plan is sound (step 12)."""
    plan = mobility_plan(m)
    if plan is None:
        return {"mobility": "none", "ok": True}
    checks = {}
    for name, arm in plan["joints"].items():
        if not name.startswith("arm."):
            continue
        upper = _len(_sub(arm["elbow"], arm["shoulder"]))
        fore = _len(_sub(arm["wrist"], arm["elbow"]))
        checks[f"{name}_upper_len_err"] = abs(
            upper - m.upper_arm_length)
        checks[f"{name}_fore_len_err"] = abs(
            fore - m.forearm_length)
    if plan["mobility"] == "wheelchair":
        wheel = plan["wheel"]
        checks["wheel_ground_gap_m"] = abs(
            wheel["center_z"] - wheel["radius"])
        checks["caster_ground_gap_m"] = abs(
            plan["caster"]["center_z"] - plan["caster"]["radius"])
        leg = plan["joints"]["leg.L"]
        checks["thigh_len_err"] = abs(
            _len(_sub(leg["knee"], leg["hip"])) - m.thigh_length)
        checks["shin_len_err"] = abs(
            _len(_sub(leg["ankle"], leg["knee"])) - m.shin_length)
        checks["seat_below_hip_m"] = leg["hip"][2] \
            - plan["seat"]["top_z"]
        checks["ankle_above_footrest_m"] = leg["ankle"][2] \
            - plan["footrest"]["z"]
    else:
        cane = plan["cane"]
        checks["cane_tip_ground_m"] = cane["tip"][2]
        checks["cane_top_above_hip_m"] = cane["top"][2] - m.z_hip
        wrist = plan["joints"]["arm.R"]["wrist"]
        checks["hand_on_cane_m"] = _len(_sub(wrist, cane["top"]))
    ok = all(v < 0.01 for k, v in checks.items()
             if k.endswith("_err") or "gap" in k
             or k in ("cane_tip_ground_m", "hand_on_cane_m")) \
        and checks.get("seat_below_hip_m", 1.0) > 0 \
        and checks.get("ankle_above_footrest_m", 1.0) > 0 \
        and checks.get("cane_top_above_hip_m", 1.0) > 0
    return {"mobility": plan["mobility"], "ok": bool(ok),
            "checks": checks, "hip_drop_m": plan["hip_drop_m"],
            "lean_deg": plan["lean_deg"]}
