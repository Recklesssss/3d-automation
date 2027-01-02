"""HANNIBAL — pure-Python shot plan (no bpy).

HUNTED episode 2. Script approved verbatim by Bruk 2027-01-02.
PROVEN smooth style only (style_mode="smooth", the Trinity look);
the board experiment is NOT used here. Timing is a placeholder
estimate (~58 s at 2.95 words/s + holds) until Bruk's VO take
exists -- then re-fit scene starts to the actual audio exactly
as Trinity was (video fits voice, never stretch voice).
Gait and hand/finger geometry are LOCKED (Bruk-approved).
"""

from __future__ import annotations

FPS = 30
WORDS_PER_SECOND = 3.2
RESOLUTION_VERTICAL = (1080, 1920)
RESOLUTION_HORIZONTAL = (1920, 1080)
LENSES_MM = (24, 35, 50, 85)
SENSOR_WIDTH_MM = 36.0
SENSOR_HEIGHT_MM = 24.0
FILL_BANDS = {
    "ECU": (0.65, 0.90), "CU": (0.60, 0.90), "MS": (0.65, 0.92),
    "INSERT": (0.60, 0.92), "TWO": (0.65, 0.88), "WS": (0.38, 0.75),
}


def vertical_frame_height_m(distance_m, lens_mm):
    return distance_m * SENSOR_HEIGHT_MM / lens_mm


def framing_distance_m(lens_mm, subject_height_m, fill):
    return subject_height_m / (fill * SENSOR_HEIGHT_MM / lens_mm)


VOICE_OVER = {
    1: "You have been invited to dinner, and you already said yes.",
    2: ("The house smells like wine and something roasting. "
        "He takes your coat himself. He asks about your mother—"
        "not small talk, he actually waits for the answer. "
        "Nobody has ever listened to you like that."),
    3: ("At the table you laugh too loud. You reach across him "
        "for the salt. Small things. He only smiles and refills "
        "your glass."),
    4: ("Later you notice your phone is not where you left it. "
        "The other chairs are empty now. You don't remember "
        "anyone leaving."),
    5: "From the kitchen, a knife being sharpened. Slow. Patient.",
    6: ("He comes back carrying a covered dish, sets it in front "
        "of you, and sits down across from you like this is the "
        "part he has been waiting for all night."),
    7: ("“Before we begin,” he says, “tell me—were you always "
        "this rude, or did I bring it out of you?”"),
    8: "You have been invited to dinner, and you already said yes.",
}

SCENE_TITLES = {
    1: "THE INVITATION", 2: "YOUR MOTHER", 3: "SMALL THINGS",
    4: "EMPTY CHAIRS", 5: "THE KITCHEN", 6: "THE COVERED DISH",
    7: "RUDE", 8: "YES",
}

SET_ORIGINS = {scene: (scene - 1) * 40.0 for scene in range(1, 9)}


def _shot(scene, vo_words, hold_s, lens, camera, blocking, lighting,
          transition, sfx, focus="subject"):
    return {"scene": scene, "vo_words": vo_words, "hold_s": hold_s,
            "lens_mm": lens, "camera": camera, "blocking": blocking,
            "lighting": lighting, "transition": transition,
            "sfx": sfx, "focus": focus}


# 26 shots; vo_words sum to each scene's VO count (validated).
SHOTS = [
    _shot(1, 6, 0.2, 50, "INSERT invitation card, slow push",
          "Cream invitation on dark table, candle glow at edge",
          "Warm candle key, black surround", "cut to his face",
          "room tone, paper stillness", focus="invitation"),
    _shot(1, 5, 0.7, 85, "ECU Hannibal, slow dolly-in",
          "Hannibal looks up, smallest smile, still",
          "Warm key half-face, cold rim", "hard cut to entry wide",
          "single low pulse", focus="hannibal_face"),
    _shot(2, 8, 0.2, 24, "Wide entry/dining reveal, slow track",
          "Guest enters; long table, candles, roast/wine implied",
          "Warm practicals, cold doorway rim", "track to coat stand",
          "door closes softly, house tone"),
    _shot(2, 5, 0.2, 35, "MS Hannibal takes guest's coat",
          "Hannibal holds coat, guest POV shoulder foreground",
          "Warm key on Hannibal", "cut OTS to table",
          "fabric, hanger click"),
    _shot(2, 7, 0.2, 50, "OTS guest: Hannibal asks, listening",
          "Seated across table, head tilted, total attention",
          "Candle warm key, cold rim", "cut closer, he waits",
          "cutlery distant, silence", focus="hannibal"),
    _shot(2, 6, 0.4, 85, "CU Hannibal waits for the answer",
          "No nod, no rescue; eyes stay on guest",
          "Warm half-light", "cut to guest reaction",
          "breath, candle", focus="hannibal_face"),
    _shot(2, 8, 0.5, 50, "CU guest, seen for the first time",
          "Guest speaks, relaxes, almost grateful",
          "Soft warm key", "match cut to laughter",
          "voice under VO, glass set down", focus="guest_face"),
    _shot(3, 7, 0.1, 35, "MS table: guest laughs too loud",
          "Guest laughs; other guests, Hannibal still",
          "Warm table island", "cut to reach",
          "laugh too loud in quiet room"),
    _shot(3, 7, 0.2, 50, "INSERT arm reaches across for salt",
          "Guest arm crosses Hannibal's place setting",
          "Candle glints on glass/silver", "cut to his eyes",
          "sleeve brush, salt cellar scrape", focus="salt"),
    _shot(3, 2, 0.6, 85, "ECU Hannibal eyes, hold",
          "Smile does not reach eyes; nothing said",
          "Warm key, shadow side deepens", "cut to pouring wine",
          "room goes quiet", focus="hannibal_face"),
    _shot(3, 7, 0.4, 50, "INSERT wine refilled, Hannibal smiling MS",
          "He refills guest glass generously, courteous",
          "Red wine catches candlelight", "slow cut to phone spot",
          "wine pour", focus="glass"),
    _shot(4, 6, 0.2, 50, "INSERT table edge where phone was",
          "Empty place beside plate, napkin disturbed",
          "Cooler, candles lower", "pan to empty chairs",
          "house tone thins", focus="phone_spot"),
    _shot(4, 5, 0.3, 35, "Guest looks down, checks pockets",
          "Guest pats pocket, looks up slowly",
          "Cold rim grows", "wide empty chairs",
          "chair creak", focus="guest"),
    _shot(4, 11, 0.6, 24, "Wide long table, empty chairs",
          "Guest alone at table; coats gone, places cleared",
          "Warm pool shrunk, cold edges", "cut to kitchen doorway",
          "clock tick, no voices"),
    _shot(5, 7, 0.3, 35, "Kitchen doorway, dark, slow push",
          "No one visible; doorway black, steel glint moves",
          "Cold kitchen spill vs warm dining", "cut to knife insert",
          "knife sharpening begins, off-screen"),
    _shot(5, 2, 1.1, 85, "INSERT knife on steel, silhouette",
          "Blade drawn slow across steel, hands only implied",
          "Cold rim on steel", "sound carries over cut",
          "sharpening: slow, patient", focus="knife"),
    _shot(6, 7, 0.1, 35, "MS Hannibal returns carrying covered dish",
          "Walks from kitchen doorway to table, composed",
          "Warm key returns with him", "track to table",
          "footsteps, dish lid faint ring"),
    _shot(6, 6, 0.2, 50, "INSERT covered dish set before guest",
          "Silver dome placed precisely, centred",
          "Candle reflection on dome", "cut to him sitting",
          "dome settles on plate", focus="dish"),
    _shot(6, 6, 0.2, 35, "Two-shot: he sits across from guest",
          "Hannibal seated, folds hands, waits",
          "Symmetrical warm pool", "push to dish/guest POV",
          "chair, fabric", focus="hannibal"),
    _shot(6, 6, 0.2, 50, "Guest POV covered dish, Hannibal beyond",
          "Dome foreground soft, Hannibal sharp beyond it",
          "Warm key, cold rim", "slow push",
          "silence", focus="hannibal"),
    _shot(6, 6, 0.6, 85, "CU Hannibal, anticipation held",
          "He has waited all night; stillness",
          "Half warm, half shadow", "cut to ECU line",
          "candle flicker only", focus="hannibal_face"),
    _shot(7, 6, 0.3, 85, "ECU Hannibal: before we begin",
          "Lean in a fraction; polite, intimate",
          "Warm key, eyes lit", "continuous ECU",
          "room tone drops out", focus="hannibal_face"),
    _shot(7, 6, 0.3, 85, "ECU Hannibal: were you always this rude",
          "Smile thins; head tilt",
          "Cold rim strengthens", "continuous ECU",
          "silence between words", focus="hannibal_face"),
    _shot(7, 7, 0.8, 85, "ECU Hannibal: or did I bring it out of you",
          "Hold eye contact past comfort",
          "Face half in darkness", "cut to dome",
          "single low pulse returns", focus="hannibal_face"),
    _shot(8, 6, 0.3, 50, "INSERT covered dish, hand on dome handle",
          "His hand rests on handle; does not lift it",
          "Candle glint travels dome", "cut to his smile",
          "metal tick", focus="dish"),
    _shot(8, 5, 1.4, 85, "ECU Hannibal smile, fade to black",
          "Smile returns, courteous; fade (loop to invitation)",
          "Light dies with fade", "fade to black (loop point)",
          "pulse, then silence", focus="hannibal_face"),
]

FRAMING = {
    1: ("INSERT", 0.45, 0.75), 2: ("ECU", 0.42, 0.78),
    3: ("WS", 2.10, 0.65), 4: ("MS", 1.10, 0.82),
    5: ("CU", 0.55, 0.80), 6: ("CU", 0.42, 0.80),
    7: ("CU", 0.45, 0.78), 8: ("MS", 1.15, 0.82),
    9: ("INSERT", 0.55, 0.80), 10: ("ECU", 0.38, 0.80),
    11: ("INSERT", 0.60, 0.80), 12: ("INSERT", 0.50, 0.78),
    13: ("MS", 0.95, 0.82), 14: ("WS", 2.00, 0.68),
    15: ("MS", 1.20, 0.80), 16: ("INSERT", 0.45, 0.80),
    17: ("MS", 1.25, 0.85), 18: ("INSERT", 0.55, 0.82),
    19: ("TWO", 1.20, 0.85), 20: ("MS", 0.95, 0.85),
    21: ("CU", 0.42, 0.80), 22: ("ECU", 0.40, 0.82),
    23: ("ECU", 0.40, 0.84), 24: ("ECU", 0.40, 0.86),
    25: ("INSERT", 0.50, 0.82), 26: ("ECU", 0.42, 0.80),
}

STILL_SHOT_BY_SCENE = {1: 2, 2: 5, 3: 10, 4: 14, 5: 16, 6: 20,
                       7: 23, 8: 25}


def vo_word_count(scene):
    return len(VOICE_OVER[scene].split())


def shot_duration_s(shot):
    return shot["vo_words"] / WORDS_PER_SECOND + shot["hold_s"]


def scene_duration_s(scene):
    return sum(shot_duration_s(s) for s in SHOTS if s["scene"] == scene)


SCENE_START_S = {}
_cursor = 0.0
for _scene in range(1, 9):
    SCENE_START_S[_scene] = _cursor
    _cursor += scene_duration_s(_scene)
TOTAL_RUNTIME_S = _cursor


def total_runtime_s():
    return TOTAL_RUNTIME_S


def timeline():
    out, cursor_s = [], 0.0
    for i, shot in enumerate(SHOTS, 1):
        dur = shot_duration_s(shot)
        start = round(cursor_s * FPS) + 1
        cursor_s += dur
        end = round(cursor_s * FPS)
        entry = dict(shot)
        size, subject_h, fill = FRAMING[i]
        entry.update(index=i, shot_size=size, subject_height_m=subject_h,
                     fill=fill,
                     camera_distance_m=framing_distance_m(
                         shot["lens_mm"], subject_h, fill),
                     start_frame=start, end_frame=end,
                     start_s=(start - 1) / FPS,
                     duration_s=(end - start + 1) / FPS)
        out.append(entry)
    return out


def scene_still_frames():
    by_index = {e["index"]: e for e in timeline()}
    out = []
    for scene in range(1, 9):
        entry = by_index[STILL_SHOT_BY_SCENE[scene]]
        assert entry["scene"] == scene
        out.append({"scene": scene, "shot": entry["index"],
                    "frame": (entry["start_frame"]
                              + entry["end_frame"]) // 2})
    return out


def _spec(name, gender, age, hair, top, bottom, colors, **kw):
    spec = {"name": name, "gender": gender, "age_years": age,
            "muscle": kw.pop("muscle", 0.5),
            "weight": kw.pop("weight", 0.5),
            "hair_style": hair,
            "facial_hair": kw.pop("facial_hair", "none"),
            "accessory": kw.pop("accessory", "none"),
            "expression": kw.pop("expression", "neutral"),
            "top_style": top, "bottom_style": bottom,
            "colors": colors,
            "detail_level": kw.pop("detail_level", "medium"),
            "proportion_style": "stylized",
            # PROVEN Trinity look. Never board for this episode.
            "style_mode": "smooth"}
    spec.update(kw)
    return spec


CHARACTERS = {
    # Hannibal: tailored dark suit, slicked hair, composed.
    # Inspired-by, not an actor likeness.
    "hannibal": _spec(
        "hannibal", 1.0, 48, "slick", "suit", "trousers",
        {"skin": "#d9b08c", "top": "#23242c", "inner_top": "#e8e2d4",
         "bottom": "#1c1d24", "belt": "#14100c", "shoes": "#14100c",
         "sole": "#0c0a08", "hair": "#3a2c20"},
        muscle=0.55, weight=0.5, face_type="long"),
    # The guest = viewer. Ordinary, seen OTS/back and in reaction.
    "guest": _spec(
        "guest", 1.0, 32, "swept", "jacket_tee", "jeans",
        {"skin": "#c98e6a", "top": "#4a4238", "inner_top": "#d8d4cc",
         "bottom": "#2e3138", "belt": "#2a2019", "shoes": "#2a2019",
         "sole": "#171310", "hair": "#1f140d"},
        muscle=0.45, weight=0.5),
}

BG_CAST = [
    _spec("bg0", 0.0, 38, "bun", "cardigan", "skirt",
          {"skin": "#e0b090", "top": "#5a2e3a", "inner_top": "#e8e2d8",
           "bottom": "#333038", "shoes": "#2a2019", "sole": "#171310",
           "hair": "#3a2415"}, detail_level="low", skirt_length="midi"),
    _spec("bg1", 1.0, 55, "short", "suit", "trousers",
          {"skin": "#d9a37e", "top": "#2e3138", "inner_top": "#d8d4cc",
           "bottom": "#23242c", "belt": "#14100c", "shoes": "#14100c",
           "sole": "#0c0a08", "hair": "#6e6258"}, detail_level="low"),
]


def validate():
    problems = []
    if set(VOICE_OVER) != set(range(1, 9)):
        problems.append("VO must cover scenes 1-8")
    for scene in range(1, 9):
        shots = [s for s in SHOTS if s["scene"] == scene]
        if not shots:
            problems.append(f"scene {scene} has no shots")
        words = sum(s["vo_words"] for s in shots)
        if words != vo_word_count(scene):
            problems.append(f"scene {scene}: shot words {words} != "
                            f"VO words {vo_word_count(scene)}")
    for s in SHOTS:
        if s["lens_mm"] not in LENSES_MM:
            problems.append(f"bad lens {s['lens_mm']}")
        if s["hold_s"] < 0 or s["vo_words"] <= 0:
            problems.append("shot timing must be positive")
        if not s["transition"] or not s["camera"] or not s["lighting"]:
            problems.append("shot missing camera/lighting/transition")
    if not (24 <= len(SHOTS) <= 30):
        problems.append(f"shot count {len(SHOTS)} outside 24-30")
    if not (55 <= TOTAL_RUNTIME_S <= 62):
        problems.append(f"runtime {TOTAL_RUNTIME_S:.1f}s outside 55-62s")
    if set(FRAMING) != set(range(1, len(SHOTS) + 1)):
        problems.append("FRAMING must cover every shot exactly")
    for i, (size, subject_h, fill) in FRAMING.items():
        lo, hi = FILL_BANDS[size]
        if not (lo <= fill <= hi):
            problems.append(f"shot {i} {size} fill {fill} outside {lo}-{hi}")
        if subject_h <= 0:
            problems.append(f"shot {i} subject height must be > 0")
    if set(STILL_SHOT_BY_SCENE) != set(range(1, 9)):
        problems.append("still gate must cover scenes 1-8")
    for key, spec in list(CHARACTERS.items()) + [
            (f"bg{i}", s) for i, s in enumerate(BG_CAST)]:
        if spec.get("style_mode") != "smooth":
            problems.append(f"{key} style_mode must be smooth (proven)")
    if CHARACTERS["hannibal"]["top_style"] != "suit":
        problems.append("Hannibal must wear the suit")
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
