def create_room():
    x = 15.0
    cube("Room floor", (x, .4, -.10), (6.2, 6.4, .20), M["room_floor"], room_col)
    cube("Room back wall", (x, 3.55, 1.70), (6.2, .14, 3.4), M["room_wall"], room_col)
    cube("Room left wall", (x-3.05, .4, 1.70), (.14, 6.3, 3.4), M["room_wall_alt"], room_col)
    cube("Room right wall", (x+3.05, .4, 1.70), (.14, 6.3, 3.4), M["room_wall"], room_col)
    # Door and visible lock make the room read as a controlled space.
    cube("Locked room door", (x+1.95, 3.43, 1.22), (1.15, .10, 2.45), M["wood"], room_col, .025)
    cube("Door inset", (x+1.95, 3.365, 1.28), (.83, .025, 1.87), M["wood_light"], room_col, .012)
    cylinder("Door knob", (x+1.47, 3.30, 1.18), .055, .12, M["metal"], room_col,
             rotation=(math.pi/2, 0, 0))
    cube("Door lock plate", (x+1.47, 3.285, 1.04), (.10, .025, .22), M["lock"], room_col, .01)
    # Chair holding the folded clothes.
    cube("Pajama chair seat", (x+1.78, .72, .63), (.68, .62, .12), M["wood_light"], room_col, .035)
    for dx in (-.26, .26):
        for dy in (-.22, .22):
            cube("Pajama chair leg", (x+1.78+dx, .72+dy, .31), (.065, .065, .62), M["wood"], room_col)
    cube("Pajama chair back", (x+1.78, 1.00, 1.02), (.68, .08, .72), M["wood_light"], room_col, .03)
    # Folded pale-blue top and trousers, clearly readable from the insert camera.
    cube("Folded pajama top", (x+1.78, .63, .73), (.43, .32, .10), M["pajama"], room_col, .025)
    cube("Folded pajama collar", (x+1.78, .455, .785), (.16, .035, .025), M["pajama_trim"], room_col)
    cube("Folded pajama trousers left", (x+1.65, .81, .75), (.16, .35, .08), M["pajama"], room_col, .018)
    cube("Folded pajama trousers right", (x+1.90, .81, .75), (.16, .35, .08), M["pajama"], room_col, .018)
    # Cot and blanket in the near-left corner.
    cube("Narrow bed frame", (x-1.83, 1.65, .36), (1.35, 2.15, .36), M["wood"], room_col, .035)
    cube("Narrow mattress", (x-1.83, 1.65, .58), (1.30, 2.10, .18), M["porcelain"], room_col, .04)
    cube("Narrow bed blanket", (x-1.83, 1.30, .70), (1.28, 1.30, .10), M["pajama"], room_col, .025)
    # Arthur's low stool sits directly behind the table, close enough to push the train.
    cube("Arthur stool seat", (x, .86, .84), (.72, .66, .12), M["wood"], room_col, .035)
    for dx in (-.27, .27):
        for dy in (.61, 1.10):
            cube("Arthur stool leg", (x+dx, dy, .41), (.07, .07, .82), M["wood"], room_col)
    cube("Arthur stool back", (x, 1.19, 1.18), (.72, .10, .70), M["wood_light"], room_col, .025)
    # A small table supports the circular train track.
    cube("Train table top", (x, -.10, .57), (2.10, 1.62, .14), M["wood_light"], room_col, .04)
    for dx in (-.88, .88):
        for dy in (-.58, .58):
            cube("Train table leg", (x+dx, -.10+dy, .28), (.10, .10, .56), M["wood"], room_col)
    # Track: a beveled cyclic Bezier curve, also used as the animated train path.
    curve = bpy.data.curves.new("Circular toy railway", "CURVE")
    curve.dimensions = "3D"
    curve.resolution_u = 24
    curve.bevel_depth = .022
    curve.bevel_resolution = 3
    curve.use_path = True
    curve.path_duration = END
    spline = curve.splines.new("BEZIER")
    spline.bezier_points.add(7)
    radius_x, radius_y = .76, .55
    for i, bp in enumerate(spline.bezier_points):
        angle = 2 * math.pi * i / 8
        bp.co = (x + radius_x * math.cos(angle), -.10 + radius_y * math.sin(angle), .68, 1)
        bp.handle_left_type = "AUTO"
        bp.handle_right_type = "AUTO"
    spline.use_cyclic_u = True
    path = bpy.data.objects.new("Toy train path", curve)
    room_col.objects.link(path)
    path.data.materials.append(M["track"])
    for f, value in ((1, 0.0), (END, float(END))):
        curve.eval_time = value
        curve.keyframe_insert(data_path="eval_time", frame=f)
    if curve.animation_data and curve.animation_data.action:
        for fc in curve.animation_data.action.fcurves:
            for key in fc.keyframe_points:
                key.interpolation = "LINEAR"
    train_root = bpy.data.objects.new("Toy train motion root", None)
    room_col.objects.link(train_root)
    follow = train_root.constraints.new(type="FOLLOW_PATH")
    follow.target = path
    follow.use_curve_follow = True
    follow.forward_axis = "FORWARD_X"
    follow.up_axis = "UP_Z"
    # Build the locomotive around its local origin; all parts travel as one toy.
    train_parts = [
        cube("Toy locomotive body", (0, 0, .11), (.32, .22, .16), M["train_red"], room_col, .025),
        cube("Toy locomotive cab", (-.045, 0, .23), (.15, .18, .13), M["train_blue"], room_col, .018),
        cylinder("Toy locomotive boiler", (.095, 0, .16), .073, .18, M["train_red"], room_col,
                 rotation=(0, math.pi/2, 0)),
        cylinder("Toy locomotive chimney", (.10, 0, .31), .035, .11, M["train_gold"], room_col),
    ]
    for wheel_x in (-.10, .10):
        for side_y in (-.13, .13):
            train_parts.append(cylinder("Toy train wheel", (wheel_x, side_y, .05), .052, .025,
                                        M["train_gold"], room_col, vertices=10,
                                        rotation=(math.pi/2, 0, 0)))
    for part in train_parts:
        part.parent = train_root
    # A small fixed route label on the table is visual texture, not a caption.
    cube("Train table route card", (x-.84, -.70, .66), (.22, .10, .018), M["pajama_trim"], room_col)
    return train_root, path
