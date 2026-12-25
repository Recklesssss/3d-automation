def create_rounded_arcade():
    cube("Arcade floor", (0, 0, -.10), (10, 9, .2), M["arcade_floor"], arcade_col)
    cube("Arcade rear wall", (0, 4.25, 1.65), (10, .18, 3.3), M["arcade_wall"], arcade_col)
    cube("Arcade left wall", (-4.9, 0, 1.65), (.18, 8.5, 3.3), M["arcade_wall"], arcade_col)
    cube("Arcade neon header", (0, 4.12, 3.03), (8.7, .07, .16), M["arcade_trim"], arcade_col)
    # Four cabinets provide the recognizable arcade geography without crowding the action.
    cab_mats = [M["cabinet_red"], M["cabinet_blue"], M["cabinet_green"], M["cabinet_red"]]
    for i, x in enumerate((-3.25, -1.15, 1.05, 3.15)):
        cabinet = cube(f"Arcade cabinet {i+1}", (x, 3.38, .98), (1.05, .72, 1.95),
                       cab_mats[i], arcade_col, .055)
        cube(f"Cabinet marquee {i+1}", (x, 2.99, 1.78), (.78, .035, .20),
             M["arcade_trim"], arcade_col, .025)
        cube(f"Cabinet screen {i+1}", (x, 2.99, 1.30), (.78, .035, .72),
             M["screen"], arcade_col, .025)
        cube(f"Cabinet control deck {i+1}", (x, 2.82, .88), (.82, .30, .10),
             M["wood"], arcade_col, .025)
        cylinder(f"Cabinet joystick {i+1}", (x-.20, 2.75, .98), .045, .12,
                 M["button"], arcade_col, rotation=(math.pi/2, 0, 0))
        for j in range(3):
            cylinder(f"Cabinet button {i+1}-{j+1}", (x+.05+j*.12, 2.72, .97),
                     .035, .035, M["button"], arcade_col, vertices=8)
    # Low-detail patrons keep the environment alive but remain background texture.
    for idx, (x, y, shirt) in enumerate(((-2.6, 1.4, M["cabinet_green"]), (2.7, 1.8, M["cabinet_blue"]))):
        ico(f"Arcade patron {idx+1} head", (x, y, 1.42), (.16, .15, .19), M["memory_dark"], arcade_col)
        cylinder(f"Arcade patron {idx+1} torso", (x, y, 1.02), .18, .55, shirt, arcade_col)
        for sign in (-1, 1):
            cylinder(f"Arcade patron {idx+1} leg", (x+sign*.09, y, .40), .065, .55,
                     M["memory_dark"], arcade_col)
    cube("Arcade exit door", (4.45, .2, 1.30), (.10, 1.25, 2.6), M["wood"], arcade_col)
    cylinder("Arcade exit handle", (4.36, -.25, 1.25), .045, .08,
             M["lock"], arcade_col, rotation=(0, math.pi/2, 0))

