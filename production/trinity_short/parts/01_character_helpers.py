def add_pajamas(rig, target, prefix="Scott"):
    """Add forearm sleeves and full trouser legs to a library child rig."""
    s = 1.28 / 1.75
    for side, sign in (("L", 1.0), ("R", -1.0)):
        ex, wx = sign * .172 * s, sign * .185 * s
        add_segment(f"{prefix}_PajamaSleeve_{side}", (ex, .010*s, .79*s),
                    (wx, -.025*s, .63*s), .034*s, .034*s,
                    M["pajama"], target, rig, f"forearm_{side}")
        hx = sign * .074 * s
        add_segment(f"{prefix}_PajamaTrousersUpper_{side}", (hx, 0, .595*s),
                    (hx, 0, .345*s), .054*s, .057*s,
                    M["pajama"], target, rig, f"thigh_{side}")
        add_segment(f"{prefix}_PajamaTrousersLower_{side}", (hx, 0, .345*s),
                    (hx, 0, .075*s), .045*s, .048*s,
                    M["pajama"], target, rig, f"shin_{side}")
        add_segment(f"{prefix}_PajamaCuff_{side}", (wx, -.025*s, .665*s),
                    (wx, -.025*s, .645*s), .037*s, .037*s,
                    M["pajama_trim"], target, rig, f"forearm_{side}")


def add_trousers(rig, target, name, rgb_material):
    s = 1.0
    for side, sign in (("L", 1.0), ("R", -1.0)):
        hx = sign * .096
        add_segment(f"{name}_TrousersUpper_{side}", (hx, 0, .90),
                    (hx, 0, .505), .075, .078, rgb_material, target, rig, f"thigh_{side}")
        add_segment(f"{name}_TrousersLower_{side}", (hx, 0, .505),
                    (hx, 0, .09), .061, .065, rgb_material, target, rig, f"shin_{side}")


def attach_box_to_bone(name, loc, size, mat, target, rig, bone):
    obj = cube(name, loc, size, mat, target, .002)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=False)
    lib._weight_single(obj, rig, bone)
    return obj


