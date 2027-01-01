# TRINITY KILLER — final VO script

**169 words as spoken. 8 scenes, 27 shots.** Bruk's actual take
is **60.23 s**; picture timing is re-fit to it (scene starts from
its silence gaps, VO_TIMING.md) for **62.0 s total** with the
1.77 s tail hold/fade (1,860 frames at 30 fps).

This is the recording copy. `shot_plan.VOICE_OVER` holds the same
text, one entry per scene — if one changes, change both and
re-check the per-shot `vo_words` against the timing table below.

Design notes, so nobody "fixes" them away:

- Line 1 is Bruk's hook, **verbatim**: "You have been marked,
  and you know it."
- "You are only ten" (scene 2) is the setup; "He was ten"
  (scene 6) is the payoff. The reveal — the boy is first in the
  cycle because the boy was Arthur himself — lands across shots
  18–19, on the hands arranging the staged objects, then the
  two-shot with the boy in pajamas.
- The last line echoes the hook ("And you have been marked.")
  over the fade to black, so a replay loops straight back into
  scene 1's darkness and the hook reads as a continuation.
- Violence is implied only: a future plan stated flatly over an
  empty foundation, family members introduced as symbols. No
  depiction, no graphic detail. Keep it that way in delivery —
  the calm is the menace.

## 1. Clean copy-paste block (Google AI Studio)

Paste this exactly. Plain text, no markers, one scene per line —
the line breaks and full stops are what carry the pauses.

```text
You have been marked, and you know it.
You are only ten at an arcade. You are playing a game. He is already watching you.
He stops beside you. In calm voice, he says he is a police officer, and that something has happened to your parents. You follow him, but no one stops you, and you go with him.
You wake up somewhere quiet. The room is locked. No windows. No phone. Only cowboy pajamas, folded, waiting for you.
A toy train circles the table. Arthur sits across from you, calling you by his name, Arthur, not yours.
He makes you play out the childhood he lost. The boy is first. The boy was him. He was ten. A good man, playing house.
When your part ends, he will bury you beneath the foundation of a new house where no one will ever look.
Then the woman, then the mother, then the father. Each scene is from his past. You are his plaything, and you have been marked.
```

## 2. Voice direction prompt

Paste into the style/direction field if the tool has one; if it
doesn't, this is the brief for a human read or for picking a
voice preset.

```text
Calm, cold, slow adult male narrator, close to the microphone.
Restrained menace: quiet and certain, never shouting, never a
horror-trailer voice, never warm. Speak to one person, in the
second person, as if you already know how this ends. Short
sentences with real silence between them; let the pauses do the
work. Downward inflection at the end of every sentence, no
uptalk. Slight emphasis only on: marked, already, no one,
Arthur, first, him, ten, plaything. "A good man, playing house"
is flat and ironic, not kind. "Then the woman. Then the mother.
Then the father." is even and metronomic, like a list being
checked off. Overall pace is measured and deliberate, roughly
60 seconds of speech with pauses bringing the take to about
75 seconds.
```

## 3. Directed version (pause markers)

Same words, with direction added. **Warning:** some TTS tools,
including Google AI Studio depending on model/settings, may read
bracketed markers aloud ("pause") or stumble on them. Test the
first line before generating the whole take. If the markers get
spoken, use the clean block in §1 with the direction prompt in
§2 instead — do not ship a take that says "pause". This version
is also the one to hand a human narrator. `[pause]` ≈ a breath;
`[long pause]` ≈ let the shot hold in silence.

```text
You have been marked, [pause] and you know it. [long pause]
You are only ten at an arcade. [pause] You are playing a game. [pause] He is already watching you. [pause]
He stops beside you. Calm voice. [pause] He says he is a police officer. [pause] Something has happened to your parents. [pause] No one stops you. [pause] You go with him. [long pause]
You wake up somewhere quiet. [pause] The room is locked. [pause] No windows. No phone. [pause] Only cowboy pajamas, folded, waiting for you. [long pause]
A toy train circles the table. [pause] Arthur sits across from you, [pause] calling you Arthur. [pause] Not yours. [long pause]
He makes you play out the childhood he lost. [pause] The boy is first. [pause] The boy was him. [pause] He was ten. [pause] A good man, playing house. [long pause]
When your part ends, he will bury you beneath the foundation of a new house. [pause] Where no one will ever look. [long pause]
Then the woman. [pause] Then the mother. [pause] Then the father. [pause] Each scene is from his past. [pause] You are his plaything. [long pause] And you have been marked.
```

## 4. Per-line timing map (scene / shot)

Speech estimate = words ÷ 2.6 wps. Hold = planned silence after
that shot's words (`shot_plan.py`). Start/duration are the
frame-rounded timeline values, so they are what the render
actually cuts on. Fragments that end mid-sentence (shots 1, 15,
20) are continuous narration across the cut, not pauses.

| Shot | Scene | Line | Words | Speech (s) | Hold (s) | Start (s) | Shot (s) |
|---:|---|---|---:|---:|---:|---:|---:|
| 1 | S1 THE MARK | You have been marked, | 4 | 1.5 | 0.4 | 0.0 | 1.9 |
| 2 | S1 THE MARK | and you know it. | 4 | 1.5 | 1.2 | 1.9 | 2.7 |
| 3 | S2 THE ARCADE | You are only ten at an arcade. | 7 | 2.7 | 0.2 | 4.7 | 2.9 |
| 4 | S2 THE ARCADE | You are playing a game. | 5 | 1.9 | 0.2 | 7.6 | 2.1 |
| 5 | S2 THE ARCADE | He is already watching you. | 5 | 1.9 | 0.6 | 9.7 | 2.5 |
| 6 | S3 THE APPROACH | He stops beside you. Calm voice. | 6 | 2.3 | 0.2 | 12.2 | 2.5 |
| 7 | S3 THE APPROACH | He says he is a police officer. | 7 | 2.7 | 0.3 | 14.7 | 3.0 |
| 8 | S3 THE APPROACH | Something has happened to your parents. | 6 | 2.3 | 0.3 | 17.7 | 2.6 |
| 9 | S3 THE APPROACH | No one stops you. You go with him. | 8 | 3.1 | 0.8 | 20.3 | 3.9 |
| 10 | S4 THE LOCKED ROOM | You wake up somewhere quiet. | 5 | 1.9 | 0.3 | 24.2 | 2.2 |
| 11 | S4 THE LOCKED ROOM | The room is locked. | 4 | 1.5 | 0.3 | 26.4 | 1.8 |
| 12 | S4 THE LOCKED ROOM | No windows. No phone. | 4 | 1.5 | 0.4 | 28.3 | 1.9 |
| 13 | S4 THE LOCKED ROOM | Only cowboy pajamas, folded, waiting for you. | 7 | 2.7 | 1.0 | 30.2 | 3.7 |
| 14 | S5 THE TOY TRAIN | A toy train circles the table. | 6 | 2.3 | 0.2 | 33.9 | 2.5 |
| 15 | S5 THE TOY TRAIN | Arthur sits across from you, | 5 | 1.9 | 0.3 | 36.4 | 2.2 |
| 16 | S5 THE TOY TRAIN | calling you by his name, Arthur, not yours. | 5 | 1.9 | 0.8 | 38.6 | 2.7 |
| 17 | S6 PLAYING HOUSE | He makes you play out the childhood he lost. | 9 | 3.5 | 0.2 | 41.4 | 3.7 |
| 18 | S6 PLAYING HOUSE | The boy is first. The boy was him. | 8 | 3.1 | 0.4 | 45.0 | 3.5 |
| 19 | S6 PLAYING HOUSE | He was ten. A good man, playing house. | 8 | 3.1 | 1.0 | 48.5 | 4.1 |
| 20 | S7 THE FOUNDATION | When your part ends, he will bury you | 8 | 3.1 | 0.2 | 52.6 | 3.3 |
| 21 | S7 THE FOUNDATION | beneath the foundation of a new house. | 7 | 2.7 | 0.3 | 55.8 | 3.0 |
| 22 | S7 THE FOUNDATION | Where no one will ever look. | 6 | 2.3 | 1.2 | 58.8 | 3.5 |
| 23 | S8 THE FAMILY | Then the woman. | 3 | 1.2 | 0.3 | 62.3 | 1.5 |
| 24 | S8 THE FAMILY | Then the mother. | 3 | 1.2 | 0.3 | 63.8 | 1.5 |
| 25 | S8 THE FAMILY | Then the father. | 3 | 1.2 | 0.4 | 65.3 | 1.6 |
| 26 | S8 THE FAMILY | Each scene is from his past. You are his plaything. | 10 | 3.8 | 0.4 | 66.8 | 4.2 |
| 27 | S8 THE FAMILY | And you have been marked. | 5 | 1.9 | 1.6 | 71.1 | 3.5 |

Totals (actual take): 169 words, 60.23 s audio, **62.0 s** picture with tail. Per-line actual timing: VO_TIMING.md (the table above is the original plan proportions).
Shots 23–25 are deliberately fast — the woman/mother/father list
accelerates like a ritual being checked off, then shot 26 holds.

## 5. Alternate hooks (not used — original recommended)

1. "He has already chosen you, and you know it."
2. "You are ten years old, and he is watching."
3. "The boy always comes first. Tonight, that boy is you."

**Recommendation: keep the original.** "You have been marked,
and you know it" names the ritual (marked = selected, planned,
already decided) and implicates the viewer ("you know it") in
eight words, and the final line can echo it for the loop.
Alternate 2 spends the age setup the script already uses in
scene 2; alternate 3 gives away the scene-6 reveal in the first
seconds. Note: swapping the hook changes the word count, so
shots 1–2 `vo_words` and this table would need re-fitting.

## 6. Sending the audio back (`vo.wav`)

Generate or record the take, then either send the audio file to
jeff or drop it in the repo at:

```text
build_output/trinity_killer/vo.wav
```

(`build_output\trinity_killer\vo.wav` in Windows/PowerShell,
repo root — same path the README assembly step reads.)

Done: Bruk's take (60.23 s, mono 24 kHz, mean −25.2 dB) is the
timing source — see VO_TIMING.md for scene starts, line timing
and `captions.srt`. Save it as `vo.wav` (path above), do not
time-stretch it, and loudness-normalize at assembly (README
Step 6: `loudnorm=I=-16:TP=-1.5:LRA=11,apad`, `-t 62`). Music and effects sit
far under the voice (see the bible's sound map); the final train
click in darkness is the loop point back to the hook.
