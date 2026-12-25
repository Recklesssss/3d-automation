# ---------------------------------------------------------------------------
# Environments and prop animation.
# ---------------------------------------------------------------------------
create_rounded_arcade()
train_root, train_path = create_room()
create_foundation()
create_memories()

# The badge is raised only briefly; Arthur's approach is measured and almost courteous.
walk_keys = [
    (0.0, (1.70,.75,0), {"hips":(0,0,0),"spine":(0,0,0),"head":(0,0,0),
                         "upper_arm_L":(-20,0,0),"upper_arm_R":(-20,0,0)}),
    (2.0, (1.10,.15,0), {"hips":(0,0,3),"spine":(0,0,-2),"head":(0,0,1),
                         "thigh_L":(19,0,0),"thigh_R":(-19,0,0),
                         "shin_L":(-10,0,0),"shin_R":(14,0,0),
                         "upper_arm_L":(-24,0,0),"upper_arm_R":(-16,0,0)}),
    (4.6, (.15,-.45,0), {"hips":(0,0,-2),"spine":(0,0,1),"head":(0,0,-1),
                         "thigh_L":(-18,0,0),"thigh_R":(18,0,0),
                         "shin_L":(13,0,0),"shin_R":(-8,0,0),
                         "upper_arm_L":(-20,0,0),"upper_arm_R":(-22,0,0)}),
    (5.8, (.25,-.35,0), {"hips":(0,0,0),"spine":(0,0,0),"head":(-2,0,0),
                         "upper_arm_L":(-18,0,0),"upper_arm_R":(-52,18,0),
                         "forearm_R":(-20,0,0),"hand_R":(0,0,0)}),
    (6.8, (2.25,-.05,0), {"hips":(0,0,0),"spine":(0,0,0),"head":(0,0,0),
                          "thigh_L":(18,0,0),"thigh_R":(-18,0,0),
                          "shin_L":(-10,0,0),"shin_R":(14,0,0),
                          "upper_arm_L":(-20,0,0),"upper_arm_R":(-20,0,0)}),
    (8.5, (4.15,.20,0), {"hips":(0,0,0),"spine":(0,0,0),"head":(0,0,0),
                         "thigh_L":(-18,0,0),"thigh_R":(18,0,0),
                         "shin_L":(13,0,0),"shin_R":(-8,0,0),
                         "upper_arm_L":(-20,0,0),"upper_arm_R":(-20,0,0)}),
]
for sec, loc, angles in walk_keys:
    arthur.location = loc
    arthur.keyframe_insert(data_path="location", frame=frame(sec))
    pose(arthur, frame(sec), angles)
    arthur.rotation_euler.z = math.radians(90 if sec >= 5.8 else 0)
    arthur.keyframe_insert(data_path="rotation_euler", frame=frame(sec))

# Hold at the arcade exit, then cut directly to the locked room.
arthur.location = (4.15,.20,0)
arthur.rotation_euler.z = math.radians(90)
arthur.keyframe_insert(data_path="location", frame=frame(10.45))
arthur.keyframe_insert(data_path="rotation_euler", frame=frame(10.45))
arthur.location = (15,.85,0)
arthur.rotation_euler.z = 0.0
arthur.keyframe_insert(data_path="location", frame=frame(10.5))
arthur.keyframe_insert(data_path="rotation_euler", frame=frame(10.5))
arthur.location = (15,.85,0)
arthur.keyframe_insert(data_path="location", frame=frame(76.0))

# Seated pose: small, deliberate movements around the train rather than broad gestures.
def seated_pose(head=(0,0,0), right_arm=(-45,0,0), right_forearm=(-36,0,0), left_arm=(-45,0,0), left_forearm=(-36,0,0)):
    return {
        "hips":(0,0,0), "spine":(-4,0,0), "chest":(2,0,0), "neck":(0,0,0), "head":head,
        "thigh_L":(-88,0,0), "thigh_R":(-88,0,0),
        "shin_L":(86,0,0), "shin_R":(86,0,0),
        "foot_L":(2,0,0), "foot_R":(2,0,0),
        "upper_arm_L":left_arm, "forearm_L":left_forearm,
        "upper_arm_R":right_arm, "forearm_R":right_forearm,
        "hand_L":(0,0,0), "hand_R":(0,0,0),
    }

room_pose_keys = [
    (10.5, seated_pose(head=(-6,0,-3), right_arm=(-48,4,0), right_forearm=(-42,0,0))),
    (16.0, seated_pose(head=(-3,0,2), right_arm=(-58,8,0), right_forearm=(-48,0,0))),
    (22.0, seated_pose(head=(2,0,-5), right_arm=(-72,15,0), right_forearm=(-34,0,0), left_arm=(-52,-8,0))),
    (28.0, seated_pose(head=(-4,0,0), right_arm=(-43,0,0), right_forearm=(-36,0,0), left_arm=(-52,-8,0))),
    (35.5, seated_pose(head=(1,0,4), right_arm=(-60,12,0), right_forearm=(-30,0,0))),
    (43.5, seated_pose(head=(-2,0,-5), right_arm=(-55,5,0), right_forearm=(-42,0,0), left_arm=(-60,-8,0))),
    (49.5, seated_pose(head=(0,0,0), right_arm=(-45,0,0), right_forearm=(-36,0,0))),
]
for sec, angles in room_pose_keys:
    pose(arthur, frame(sec), angles)
# Final stare: Arthur pauses with his hand resting beside the train.
pose(arthur, frame(72.0), seated_pose(head=(-2,0,7), right_arm=(-40,0,0), right_forearm=(-30,0,0)))
pose(arthur, END, seated_pose(head=(-2,0,7), right_arm=(-40,0,0), right_forearm=(-30,0,0)))
linearize_action(arthur)

# Gentle head turns from the hidden viewer-scale rig are retained for future animation handoff.
pose(young_arthur, frame(63.4), {"head":(-5,0,-6),"spine":(4,0,0),"upper_arm_L":(-22,0,0),"upper_arm_R":(-22,0,0)})
pose(young_arthur, frame(65.0), {"head":(-12,0,4),"spine":(0,0,0),"upper_arm_L":(-28,0,0),"upper_arm_R":(-18,0,0)})
linearize_action(young_arthur)
