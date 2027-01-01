"""TRINITY KILLER — pure-Python shot plan (no bpy).

Single source of truth for timing, cameras, lighting intent and
character continuity. build_scenes.py imports this; tests validate
it; PRODUCTION_BIBLE.md documents it.

Timing model: RE-FIT to Bruk's actual VO take (2027-01-01,
Generated_Audio_January_01__2027_-_11_05AM.wav): 60.23 s, mono
24 kHz, mean -25.2 dB / max -2.7 dB (quiet -- loudness-normalize
at assembly, see README). Scene starts are derived from the
take's silence gaps + transcript (VO_TIMING.md); shot proportions
within each scene are the original planned proportions, scaled to
the scene's real duration. Total = 60.23 s audio + 1.77 s tail
hold/fade = 62.0 s = 1860 frames at 30 fps.
"""

from __future__ import annotations

FPS = 30
WORDS_PER_SECOND = 2.6
RESOLUTION_VERTICAL = (1080, 1920)      # primary: Shorts/Reels/TikTok
RESOLUTION_HORIZONTAL = (1920, 1080)    # alternate config, same shots
LENSES_MM = (24, 35, 50, 85)

# ---------------------------------------------------------------------------
# Vertical framing (Bruk stills 2027-01-01: still_0001 face
# overfilled/cropped, still_0172 subjects tiny in a middle band).
# Root cause: camera distances were eyeballed as if horizontal.
# At 1080x1920 Blender's sensor fit is VERTICAL: the 24 mm sensor
# height maps to frame height, so frame height at distance d is
# d * 24 / lens_mm and frame WIDTH is only 9/16 of that. An 85 mm
# ECU at 0.62 m frames 0.175 m tall -- less than the boy's head.
# Every shot now declares subject_height_m + fill (fraction of
# frame HEIGHT the subject occupies); build_scenes derives the
# camera distance from framing_distance_m(), never by eye.
# ---------------------------------------------------------------------------
SENSOR_WIDTH_MM = 36.0
SENSOR_HEIGHT_MM = 24.0

# Fill bands by shot size (fraction of frame height). WS subjects
# are smaller by design but the environment must fill the frame;
# still_0172's ~0.18 people-fill is below every band.
FILL_BANDS = {
    "ECU": (0.65, 0.90), "CU": (0.60, 0.90), "MS": (0.65, 0.92),
    "INSERT": (0.60, 0.92), "TWO": (0.65, 0.88), "WS": (0.38, 0.75),
}


def vertical_frame_height_m(distance_m, lens_mm):
    """Frame height (m) at distance, vertical 1080x1920."""
    return distance_m * SENSOR_HEIGHT_MM / lens_mm


def framing_distance_m(lens_mm, subject_height_m, fill):
    """Camera distance so subject fills `fill` of frame height."""
    return subject_height_m / (fill * SENSOR_HEIGHT_MM / lens_mm)


# Dusk sky gradient (preview polish: 5 stacked bands read as
# hard stripes at the foundation). Pure-Python so tests can
# audit smoothness: many thin bands, adjacent colour steps
# small, emission easing down toward the zenith.
DUSK_SKY_STOPS = (  # (z_top_m, hex, emission_strength)
    (1.1, "#e8834a", 0.85), (2.6, "#c65f4e", 0.65),
    (4.4, "#7a5570", 0.50), (6.6, "#3d4a6e", 0.42),
    (9.6, "#232c47", 0.38),
)


def _lerp_hex(a, b, t):
    ca = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    cb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(
        f"{round(ca[i] + (cb[i] - ca[i]) * t):02x}" for i in range(3))


def dusk_sky_bands(count=36):
    """[(z_bottom, z_top, hex, strength)] smooth dusk gradient.

    Band edges follow the stop heights (thin at the horizon
    where colour changes fastest, tall at the zenith); colour
    and emission interpolate between stops by band centre.
    """
    stops = [(0.0, DUSK_SKY_STOPS[0][1], DUSK_SKY_STOPS[0][2])]
    stops += list(DUSK_SKY_STOPS)
    total = DUSK_SKY_STOPS[-1][0]
    bands = []
    for i in range(count):
        # Ease edges: denser near horizon.
        z0 = total * (i / count) ** 1.35
        z1 = total * ((i + 1) / count) ** 1.35
        zc = (z0 + z1) / 2
        for (za, ha, sa), (zb, hb, sb) in zip(stops, stops[1:]):
            if zc <= zb or zb == total:
                t = 0.0 if zb == za else (zc - za) / (zb - za)
                t = max(0.0, min(1.0, t))
                bands.append((z0, z1, _lerp_hex(ha, hb, t),
                              sa + (sb - sa) * t))
                break
    return bands


# Per-shot framing, keyed by shot index (1-based, edit order):
# (shot_size, subject_height_m, fill). Subject height is the
# framed extent (ECU/CU = head+shoulders, MS = waist-up, WS =
# people+machines / set feature), measured from character_factory
# measurements (boy 1.38 m, head 0.234 m; Arthur 1.75 m).
FRAMING = {
    1: ("ECU", 0.42, 0.72),    # boy head+hair+shoulders
    2: ("ECU", 0.34, 0.78),    # boy face, eyes to chin+hair
    3: ("WS", 1.90, 0.62),     # arcade row: people+machines
    4: ("MS", 1.38, 0.82),     # boy full height at cabinet
    5: ("MS", 0.95, 0.80),     # Arthur waist-up
    6: ("MS", 1.10, 0.80),     # Arthur approaching, OTS boy
    7: ("CU", 0.45, 0.72),     # Arthur head+shoulders
    8: ("TWO", 1.35, 0.88),    # boy looking up + Arthur gesture
    9: ("WS", 1.90, 0.56),     # tracking walk to exit, door enters
    10: ("ECU", 0.40, 0.75),   # boy waking face
    11: ("MS", 1.00, 0.80),    # starts on boy, pulls to room (WS by end)
    12: ("INSERT", 1.50, 0.85),  # locked door section+handle
    13: ("INSERT", 0.55, 0.75),  # folded pajamas on chair
    14: ("INSERT", 0.70, 0.70),  # train + track circle
    15: ("MS", 0.95, 0.85),    # Arthur across table, boy FG
    16: ("CU", 0.42, 0.75),    # boy reaction head+shoulders
    17: ("MS", 0.95, 0.88),    # Arthur dolly-in (polish: closer)
    18: ("INSERT", 0.38, 0.70),  # hands arranging objects
    19: ("TWO", 1.25, 0.86),   # table two-shot (polish: closer)
    20: ("WS", 4.20, 0.62),    # foundation + house frame
    21: ("WS", 2.20, 0.75),    # crane to foundation edge
    22: ("INSERT", 1.20, 0.85),  # cement plane rising
    23: ("MS", 1.05, 0.82),    # woman waist-up
    24: ("MS", 1.05, 0.82),    # mother waist-up
    25: ("MS", 1.00, 0.80),    # father + hammer table
    26: ("WS", 1.90, 0.68),    # staged family blocking
    27: ("WS", 2.40, 0.72),    # dolly-out, boy ends small
}

# ---------------------------------------------------------------------------
# Voice-over: exact script lines, one per scene (SCRIPT.md is the
# recording copy; keep the two identical). 169 words as spoken
# in Bruk's take (transcript wording, VO_TIMING.md).
# Hook is Bruk's, verbatim. Scene 6 carries the cycle reveal:
# the boy is first because the boy was Arthur himself, at ten.
# The last line echoes the hook so the fade loops into scene 1.
# ---------------------------------------------------------------------------
VOICE_OVER = {
    1: "You have been marked, and you know it.",
    2: ("You are only ten at an arcade. You are playing a game. "
        "He is already watching you."),
    3: ("He stops beside you. In calm voice, he says he is a "
        "police officer, and that something has happened to your "
        "parents. You follow him, but no one stops you, and you "
        "go with him."),
    4: ("You wake up somewhere quiet. The room is locked. No "
        "windows. No phone. Only cowboy pajamas, folded, waiting "
        "for you."),
    5: ("A toy train circles the table. Arthur sits across from "
        "you, calling you by his name, Arthur, not yours."),
    6: ("He makes you play out the childhood he lost. The boy is "
        "first. The boy was him. He was ten. A good man, playing "
        "house."),
    7: ("When your part ends, he will bury you beneath the "
        "foundation of a new house where no one will ever look."),
    8: ("Then the woman, then the mother, then the father. Each "
        "scene is from his past. You are his plaything, and you "
        "have been marked."),
}

SCENE_TITLES = {
    1: "THE MARK", 2: "THE ARCADE", 3: "THE APPROACH",
    4: "THE LOCKED ROOM", 5: "THE TOY TRAIN", 6: "PLAYING HOUSE",
    7: "THE FOUNDATION", 8: "THE FAMILY",
}

# ---------------------------------------------------------------------------
# Actual-audio timing (Bruk's take, 60.23 s). Scene start = first
# spoken word of the scene, from silence-gap analysis (see
# VO_TIMING.md for line-by-line derivation). Scene 8 runs to
# TOTAL_RUNTIME_S: last word ends 60.23 s, then 1.77 s tail
# hold/fade to black (loop point).
# ---------------------------------------------------------------------------
AUDIO_DURATION_S = 60.23
TAIL_HOLD_S = 1.77
TOTAL_RUNTIME_S = AUDIO_DURATION_S + TAIL_HOLD_S   # 62.0 s
SCENE_START_S = {1: 0.00, 2: 2.84, 3: 9.08, 4: 20.74,
                 5: 29.26, 6: 35.61, 7: 45.45, 8: 51.93}


def scene_duration_s(scene: int) -> float:
    end = (SCENE_START_S[scene + 1] if scene < 8
           else TOTAL_RUNTIME_S)
    return end - SCENE_START_S[scene]


# Caption lines timed to the actual take: (start_s, end_s, scene,
# text). Boundaries are the measured silence gaps; captions.srt
# is generated from this table (keep the two in sync -- tested).
CAPTION_LINES = [
    (0.00, 2.15, 1, "You have been marked, and you know it."),
    (2.84, 5.02, 2, "You are only ten at an arcade."),
    (5.51, 6.30, 2, "You are playing a game."),
    (7.09, 8.42, 2, "He is already watching you."),
    (9.08, 9.96, 3, "He stops beside you."),
    (10.67, 11.56, 3, "In calm voice,"),
    (12.21, 13.62, 3, "he says he is a police officer,"),
    (14.02, 15.76, 3, "and that something has happened to your parents."),
    (16.40, 17.02, 3, "You follow him,"),
    (17.50, 19.42, 3, "but no one stops you, and you go with him."),
    (20.74, 22.25, 4, "You wake up somewhere quiet."),
    (22.88, 25.25, 4, "The room is locked. No windows. No phone."),
    (25.88, 28.51, 4, "Only cowboy pajamas, folded, waiting for you."),
    (29.26, 30.69, 5, "A toy train circles the table."),
    (31.44, 32.76, 5, "Arthur sits across from you,"),
    (33.14, 35.11, 5, "calling you by his name, Arthur, not yours."),
    (35.61, 39.13, 6, "He makes you play out the childhood he lost. The boy is first."),
    (39.77, 40.51, 6, "The boy was him."),
    (40.97, 41.61, 6, "He was ten."),
    (42.23, 44.56, 6, "A good man, playing house."),
    (45.45, 46.45, 7, "When your part ends,"),
    (46.90, 49.46, 7, "he will bury you beneath the foundation of a new house"),
    (49.93, 51.15, 7, "where no one will ever look."),
    (51.93, 52.49, 8, "Then the woman,"),
    (52.98, 53.50, 8, "then the mother,"),
    (54.06, 54.55, 8, "then the father."),
    (54.96, 56.99, 8, "Each scene is from his past."),
    (57.66, 58.53, 8, "You are his plaything,"),
    (59.17, 60.23, 8, "and you have been marked."),
]


# Sets are built side by side along +X in one .blend so one timeline
# can cut between them with camera markers (no scene-switch risk).
SET_ORIGINS = {scene: (scene - 1) * 40.0 for scene in range(1, 9)}


def _shot(scene, vo_words, hold_s, lens, camera, blocking, lighting,
          transition, sfx, focus="subject"):
    return {
        "scene": scene, "vo_words": vo_words, "hold_s": hold_s,
        "lens_mm": lens, "camera": camera, "blocking": blocking,
        "lighting": lighting, "transition": transition,
        "sfx": sfx, "focus": focus,
    }


# 27 shots. vo_words per shot must sum to the scene VO word count
# (validated). hold_s = silence/breath after that shot's words.
SHOTS = [
    # -- Scene 1: THE MARK (8 words) -----------------------------------
    _shot(1, 4, 0.4, 85, "ECU face, slow dolly-in",
          "Boy face half in darkness, still; breathing only",
          "Narrow overhead spot key, near-zero fill, faint rim",
          "cut on eye movement", "room tone, single low pulse"),
    _shot(1, 4, 1.2, 85, "ECU eyes, dolly continues, hold",
          "Eyes flick to lens on 'know it', then hold",
          "Same spot; eyes catch the key",
          "hard cut to arcade wide (dark->colour shock)",
          "pulse stops; arcade ambience slams in", focus="eyes"),
    # -- Scene 2: THE ARCADE (17 words) --------------------------------
    _shot(2, 7, 0.2, 24, "Wide establishing, slow track right",
          "Arcade rows, glowing machines, bg cast playing",
          "Coloured practicals (cyan/magenta/amber), dim ceiling",
          "continuous track", "arcade bleeps, crowd murmur, music bed"),
    _shot(2, 5, 0.2, 35, "Track past machines to boy at cabinet",
          "Boy playing, ordinary kids/adults around him",
          "Screen glow on boy's face",
          "foreground machine wipe", "cabinet clicks, coin sound"),
    _shot(2, 5, 0.6, 50, "Track settles: medium, man in background",
          "Arthur enters bg, ordinary, watches; focus racks to him",
          "His face half-shaded by a cabinet edge, still readable",
          "match cut on his first step", "ambience dips under VO",
          focus="arthur"),
    # -- Scene 3: THE APPROACH (35 words) ------------------------------
    _shot(3, 4, 0.2, 35, "OTS behind boy, Arthur approaches",
          "Arthur stops at polite distance, calm posture",
          "Arcade colour, slightly cooler on Arthur",
          "cut to his close-up", "footsteps stop; machine loop"),
    _shot(3, 10, 0.3, 85, "Close-up Arthur speaking",
          "Composed, almost kind; minimal mouth/head movement",
          "Soft key from cabinet glow, rim from behind",
          "cut to boy reaction", "VO only; arcade muffled",
          focus="arthur_face"),
    _shot(3, 8, 0.3, 50, "Low angle boy looks up; Arthur gestures to exit",
          "Boy stands, leaves game mid-play",
          "Exit sign glow behind Arthur",
          "track with them", "cabinet game-over jingle, distant"),
    _shot(3, 13, 0.8, 24, "Tracking wide inside: camera tracks with "
          "them to the exit door",
          "Arthur leads, boy follows; exit sign/door enter frame; "
          "door closes",
          "Cold exit practical + rim; light cools toward exit",
          "cut to black on door close", "door latch; ambience cut dead"),
    # -- Scene 4: THE LOCKED ROOM (20 words) ---------------------------
    _shot(4, 5, 0.3, 85, "ECU eyes opening",
          "Boy wakes; eyes open, blink once, stare",
          "Cold overhead, thin light slit from door side",
          "slow pull-back begins", "silence, fabric shift, breath",
          focus="eyes"),
    _shot(4, 4, 0.3, 35, "Pull back to wide: room revealed",
          "Boy sits up on bed, looks around",
          "Cold controlled overhead; corners fall to black",
          "cut to door", "bed creak"),
    _shot(4, 4, 0.4, 50, "Locked door, handle still; boy looks at it",
          "No movement from door; handle still, boy implied off-frame",
          "Light slit under door",
          "cut to pajamas", "faint house hum"),
    _shot(4, 7, 1.0, 50, "Cowboy pajamas folded neat; hold",
          "Boy looks door -> pajamas; does not touch them",
          "Pajamas in the one clean pool of light",
          "slow cut to train circle", "single soft train click far away",
          focus="pajamas"),
    # -- Scene 5: THE TOY TRAIN (19 words) -----------------------------
    _shot(5, 6, 0.2, 35, "Low tracking at train height, circle",
          "Toy train circles table track, passes close to lens",
          "Warm practical above table; room dark beyond",
          "train pass wipes frame", "toy train clicks, rhythmic"),
    _shot(5, 5, 0.3, 50, "Reveal: Arthur across table, boy FG soft",
          "Arthur composed, hands folded, looking at boy",
          "Warm island of light; cold edges",
          "cut to boy reaction", "train continues under",
          focus="arthur"),
    _shot(5, 8, 0.8, 85, "Boy reaction close-up",
          "He hears his 'name'; stillness, eyes down then up",
          "Warm key, dark background",
          "train circle match-cuts to scene 6 push",
          "train click lands on cut", focus="boy_face"),
    # -- Scene 6: PLAYING HOUSE (25 words) -----------------------------
    _shot(6, 9, 0.2, 50, "Slow dolly-in on Arthur across table",
          "Arthur calm; staged family objects on table",
          "Warm table light vs cold room",
          "cut to hands/objects", "room tone, train slowing",
          focus="arthur"),
    _shot(6, 8, 0.4, 85, "Close-up: Arthur's hands arrange objects",
          "Straightens a photo frame / toy house piece, precise",
          "Practical glow on hands",
          "cut to two-shot", "small object taps", focus="hands"),
    _shot(6, 8, 1.0, 35, "Symmetrical two-shot, table as boundary; hold",
          "Neither moves; boy in pajamas now (continuity beat)",
          "Symmetrical warm pool, shadows unnatural",
          "hard cut to foundation concrete", "music thins to one note"),
    # -- Scene 7: THE FOUNDATION (21 words) ----------------------------
    _shot(7, 8, 0.2, 24, "Wide construction site, Arthur silhouette at foundation edge",
          "Foundation slab/formwork, house frame skeleton",
          "Desaturated daylight, long shadows (area key)",
          "crane-down begins", "wind, distant site silence"),
    _shot(7, 7, 0.3, 35, "Crane down toward foundation edge",
          "Rebar, formwork, dark space beneath slab edge",
          "Shadow side of foundation",
          "low track along foundation", "gravel under camera move"),
    _shot(7, 6, 1.2, 50, "Low POV: cement plane rises / covers; hold",
          "No character shown; implied POV only, no violence",
          "Grey cement fills frame, light dies",
          "match cut concrete -> family room wall",
          "wet cement pour, then muffled silence", focus="cement"),
    # -- Scene 8: THE FAMILY (24 words) --------------------------------
    _shot(8, 3, 0.3, 50, "Medium: the woman, composed",
          "Woman by bathtub silhouette/mirror, still (symbol only)",
          "Warm family light, slightly wrong shadows",
          "lateral move to mother", "house tone, clock tick"),
    _shot(8, 3, 0.3, 50, "Medium: the mother by tall window",
          "Mother in window light, looking out (symbol only)",
          "Bright window key, room dim",
          "lateral move to father", "clock tick continues"),
    _shot(8, 3, 0.4, 50, "Medium: the father at table, hammer resting",
          "Father seated; hammer on table, untouched (symbol)",
          "Warm practical, hard shadow",
          "pull back reveals arrangement", "tick stops"),
    _shot(8, 10, 0.4, 35, "Staged family blocking revealed; Arthur places boy",
          "Boy positioned inside the staged scene like a prop",
          "Even warm light, too even",
          "dolly-out begins", "single piano/music note"),
    _shot(8, 5, 1.6, 24, "Slow dolly-out: boy small in frame; still hold",
          "Whole staged room; nobody moves; fade to black",
          "Light dims with fade; final sound into darkness",
          "fade to black (loop point to scene 1 darkness)",
          "final train click in darkness, then silence"),
]


def vo_word_count(scene: int) -> int:
    return len(VOICE_OVER[scene].split())


# Original planned shot durations (s) -- used ONLY as proportions
# within each scene, scaled to the scene's actual-audio duration.
SHOT_WEIGHTS_S = [1.94, 2.74, 2.89, 2.12, 2.52, 2.51, 2.99, 2.61, 3.88, 2.22, 1.84, 1.94, 3.69, 2.51, 2.22, 2.72, 3.66, 3.48, 4.08, 3.28, 2.99, 3.51, 1.45, 1.45, 1.55, 4.25, 3.52]


def shot_duration_s(shot: dict) -> float:
    """Actual duration: scene's real duration split by the
    original planned proportions of its shots."""
    idx = SHOTS.index(shot)
    scene = shot["scene"]
    scene_weights = [w for w, s in zip(SHOT_WEIGHTS_S, SHOTS)
                     if s["scene"] == scene]
    return (scene_duration_s(scene) * SHOT_WEIGHTS_S[idx]
            / sum(scene_weights))


def shot_frames(shot: dict) -> int:
    return max(1, round(shot_duration_s(shot) * FPS))


def timeline() -> list[dict]:
    """Shots with start/end frames and seconds, in edit order.

    Scene boundaries land on the actual-audio scene starts
    (frame = round(start_s * FPS) + 1); within a scene, shot
    boundaries use cumulative rounding of the proportional
    durations so no drift accumulates.
    """
    out = []
    for scene in range(1, 9):
        scene_shots = [(i, s) for i, s in enumerate(SHOTS, 1)
                       if s["scene"] == scene]
        start_frame = round(SCENE_START_S[scene] * FPS) + 1
        end_frame = round((SCENE_START_S[scene]
                           + scene_duration_s(scene)) * FPS)
        total_weight = sum(SHOT_WEIGHTS_S[i - 1]
                           for i, _ in scene_shots)
        cursor_s = SCENE_START_S[scene]
        for pos, (i, shot) in enumerate(scene_shots):
            dur_s = (scene_duration_s(scene)
                     * SHOT_WEIGHTS_S[i - 1] / total_weight)
            shot_start = round(cursor_s * FPS) + 1
            cursor_s += dur_s
            shot_end = (end_frame if pos == len(scene_shots) - 1
                        else round(cursor_s * FPS))
            entry = dict(shot)
            size, subject_h, fill = FRAMING[i]
            entry.update(shot_size=size, subject_height_m=subject_h,
                         fill=fill,
                         camera_distance_m=framing_distance_m(
                             shot["lens_mm"], subject_h, fill))
            entry.update(index=i, start_frame=shot_start,
                         end_frame=shot_end,
                         start_s=(shot_start - 1) / FPS,
                         duration_s=(shot_end - shot_start + 1) / FPS)
            out.append(entry)
    return out


def total_runtime_s() -> float:
    return TOTAL_RUNTIME_S


# ---------------------------------------------------------------------------
# Character continuity: character_factory spec dicts. Same dict =
# same character in every set. Boy wears cowboy pajamas from
# scene 6 (he has been made to change); before that, arcade clothes.
# Arthur: ordinary, glasses, neat hair, cardigan/jacket — a deacon/
# teacher/family man, never costumed as a villain.
# ---------------------------------------------------------------------------
def _spec(name, gender, age, hair, top, bottom, colors, **kw):
    spec = {
        "name": name, "gender": gender, "age_years": age,
        "muscle": kw.pop("muscle", 0.45), "weight": kw.pop("weight", 0.5),
        "hair_style": hair, "facial_hair": kw.pop("facial_hair", "none"),
        "accessory": kw.pop("accessory", "none"),
        "expression": kw.pop("expression", "neutral"),
        "top_style": top, "bottom_style": bottom,
        "colors": colors, "detail_level": kw.pop("detail_level", "medium"),
        "proportion_style": "stylized",
    }
    spec.update(kw)
    return spec


CHARACTERS = {
    "boy_arcade": _spec(
        "boy", 1.0, 10, "short", "hoodie", "shorts",
        {"skin": "#d9a37e", "top": "#7a4a3a", "inner_top": "#e8e6e0",
         "bottom": "#4a5a6e", "shoes": "#e8e6e0", "sole": "#8a8a8a",
         "hair": "#2a1a10"}, muscle=0.3, weight=0.45),
    # Cowboy pajamas: pale blue with darker trim (pattern implied by
    # trim/stitch colours; factory has no texture patterns yet).
    "boy_pajamas": _spec(
        "boy", 1.0, 10, "short", "tee", "jeans",
        {"skin": "#d9a37e", "top": "#a8c4d8", "inner_top": "#a8c4d8",
         "bottom": "#a8c4d8", "shoes": "#d9a37e", "sole": "#d9a37e",
         "hair": "#2a1a10", "stitch": "#7a4a3a"},
        muscle=0.3, weight=0.45, expression="sad"),
    "arthur": _spec(
        "arthur", 1.0, 52, "short", "cardigan", "jeans",
        {"skin": "#d9a37e", "top": "#5a5e52", "inner_top": "#e8e6e0",
         "bottom": "#4a4238", "belt": "#2a2019", "shoes": "#2a2019",
         "sole": "#171310", "hair": "#4a423a"},
        muscle=0.5, weight=0.55, accessory="glasses"),
    "woman": _spec(   # Vera, the sister — symbol only, never graphic
        "woman", 0.0, 24, "ponytail", "tee", "skirt",
        {"skin": "#e0b090", "top": "#d8d4cc", "bottom": "#6e7a8a",
         "shoes": "#3a3a3a", "sole": "#222222", "hair": "#3a2415"},
        skirt_length="midi"),
    "mother": _spec(  # Marsha
        "mother", 0.0, 38, "bun", "cardigan", "skirt",
        {"skin": "#d9a37e", "top": "#8a6e7a", "inner_top": "#e8e2d8",
         "bottom": "#4e4450", "shoes": "#2a2019", "sole": "#171310",
         "hair": "#5a4230"}, skirt_length="long"),
    "father": _spec(  # Henry
        "father", 1.0, 42, "short", "tee", "jeans",
        {"skin": "#c98e6a", "top": "#6e6258", "bottom": "#3e4a5a",
         "belt": "#2a2019", "shoes": "#2a2019", "sole": "#171310",
         "hair": "#2a1a10"}, muscle=0.6, weight=0.6),
}

# Arcade background cast: ordinary people, varied, low detail.
BG_CAST = [
    _spec(f"bg{i}", g, age, hair, top, bottom, colors,
          detail_level="low", expression="neutral")
    for i, (g, age, hair, top, bottom, colors) in enumerate([
        (0.0, 16, "ponytail", "tee", "jeans",
         {"skin": "#8a5a3b", "top": "#b53a3a", "bottom": "#33527e",
          "shoes": "#e8e6e0", "sole": "#c9c4ba", "hair": "#120d0a"}),
        (1.0, 19, "swept", "hoodie", "jeans",
         {"skin": "#d9a37e", "top": "#3a5f9e", "inner_top": "#e8e6e0",
          "bottom": "#2e3138", "shoes": "#e8e6e0", "sole": "#c9c4ba",
          "hair": "#1f140d"}),
        (1.0, 34, "short", "tee", "jeans",
         {"skin": "#c98e6a", "top": "#4e7a52", "bottom": "#4a4238",
          "shoes": "#2a2019", "sole": "#171310", "hair": "#2a1a10"}),
        (0.0, 29, "bun", "cardigan", "skirt",
         {"skin": "#e0b090", "top": "#7a4a9e", "inner_top": "#333038",
          "bottom": "#333038", "shoes": "#2a2019", "sole": "#171310",
          "hair": "#3a2415"}),
        (1.0, 12, "short", "tee", "shorts",
         {"skin": "#8a5a3b", "top": "#d8a03a", "bottom": "#4a6e8a",
          "shoes": "#3a5f9e", "sole": "#f0ede6", "hair": "#120d0a"}),
        (0.0, 45, "short", "jacket_tee", "jeans",
         {"skin": "#d9a37e", "top": "#5a3a3a", "inner_top": "#e8e6e0",
          "bottom": "#33527e", "shoes": "#2a2019", "sole": "#171310",
          "hair": "#6e6258"}),
    ])
]


# Representative shot per scene for the --stills gate: ONE still
# per scene at that shot's mid-frame, so Bruk gates all 8 scenes
# at once instead of discovering scene 5 problems after rendering
# 1860 frames.
STILL_SHOT_BY_SCENE = {1: 1, 2: 3, 3: 7, 4: 11, 5: 15, 6: 19,
                       7: 21, 8: 26}


def scene_still_frames() -> list[dict]:
    """[{scene, shot, frame}] mid-shot still per scene, in order."""
    by_index = {e["index"]: e for e in timeline()}
    out = []
    for scene in range(1, 9):
        entry = by_index[STILL_SHOT_BY_SCENE[scene]]
        assert entry["scene"] == scene
        out.append({"scene": scene, "shot": entry["index"],
                    "frame": (entry["start_frame"]
                              + entry["end_frame"]) // 2})
    return out


def validate() -> list[str]:
    problems = []
    if set(VOICE_OVER) != set(range(1, 9)):
        problems.append("VO must cover scenes 1-8")
    for scene in range(1, 9):
        shots = [s for s in SHOTS if s["scene"] == scene]
        if not shots:
            problems.append(f"scene {scene} has no shots")
        words = sum(s["vo_words"] for s in shots)
        if words != vo_word_count(scene):
            problems.append(
                f"scene {scene}: shot words {words} != VO words "
                f"{vo_word_count(scene)}")
    for s in SHOTS:
        if s["lens_mm"] not in LENSES_MM:
            problems.append(f"bad lens {s['lens_mm']}")
        if s["hold_s"] < 0 or s["vo_words"] <= 0:
            problems.append("shot timing must be positive")
        if not s["transition"] or not s["camera"] or not s["lighting"]:
            problems.append("shot missing camera/lighting/transition")
    if not (24 <= len(SHOTS) <= 30):
        problems.append(f"shot count {len(SHOTS)} outside 24-30")
    runtime = total_runtime_s()
    if not (60 <= runtime <= 65):
        problems.append(f"runtime {runtime:.1f}s outside 60-65s (audio+tail)")
    # Vertical framing audit: every shot declares subject+fill
    # inside its shot-size band (still_0001/0172 regression).
    if set(FRAMING) != set(range(1, len(SHOTS) + 1)):
        problems.append("FRAMING must cover every shot exactly")
    for i, (size, subject_h, fill) in FRAMING.items():
        lo, hi = FILL_BANDS[size]
        if not (lo <= fill <= hi):
            problems.append(
                f"shot {i} {size} fill {fill} outside {lo}-{hi}")
        if subject_h <= 0:
            problems.append(f"shot {i} subject height must be > 0")
    if set(STILL_SHOT_BY_SCENE) != set(range(1, 9)):
        problems.append("still gate must cover scenes 1-8")
    starts = [SCENE_START_S[i] for i in range(1, 9)]
    if starts != sorted(starts) or starts[0] != 0.0:
        problems.append("scene starts must ascend from 0")
    if abs(TOTAL_RUNTIME_S - AUDIO_DURATION_S - TAIL_HOLD_S) > 1e-9:
        problems.append("total must equal audio + tail hold")
    cap = CAPTION_LINES
    if any(cap[i][1] > cap[i + 1][0] for i in range(len(cap) - 1)):
        problems.append("caption lines overlap / out of order")
    if cap[0][0] != 0.0 or cap[-1][1] > AUDIO_DURATION_S:
        problems.append("captions must span the audio")
    # New view at least every ~4 s (retention rule).
    if max(shot_duration_s(s) for s in SHOTS) > 4.5:
        problems.append("a shot runs >4.5s without a new view")
    return problems


if __name__ == "__main__":
    for entry in timeline():
        print(f"{entry['index']:02d} S{entry['scene']} "
              f"{entry['start_s']:5.1f}s +{entry['duration_s']:.1f}s "
              f"{entry['lens_mm']}mm {entry['camera']}")
    print(f"TOTAL {total_runtime_s():.1f}s, {len(SHOTS)} shots, "
          f"{sum(vo_word_count(s) for s in VOICE_OVER)} VO words")
    print("problems:", validate() or "none")
