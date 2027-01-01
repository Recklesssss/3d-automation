# TRINITY KILLER — actual VO timing

Source take: Bruk's `Generated_Audio_January_01__2027_-_11_05AM.wav`
— **60.23 s, mono 24 kHz, mean −25.2 dB, max −2.7 dB** (quiet:
loudness-normalize at assembly, README Step 6). Save/copy it as
`build_output/trinity_killer/vo.wav` for assembly. Do not
time-stretch it; the picture was re-fit to the take.

Method: scene starts = first spoken word of each scene, derived
from the take's measured silence gaps + transcript. Shot
proportions within a scene are the original planned proportions
scaled to the scene's real duration (`shot_plan.SHOT_WEIGHTS_S`).
Total picture = 60.23 s audio + 1.77 s tail hold/fade =
**62.0 s = 1860 frames at 30 fps**. Captions: `captions.srt`
(generated from `shot_plan.CAPTION_LINES`, same table below).

## Scene starts

| Scene | Start (s) | End (s) | Duration (s) |
|---|---:|---:|---:|
| S1 THE MARK | 0.00 | 2.84 | 2.84 |
| S2 THE ARCADE | 2.84 | 9.08 | 6.24 |
| S3 THE APPROACH | 9.08 | 20.74 | 11.66 |
| S4 THE LOCKED ROOM | 20.74 | 29.26 | 8.52 |
| S5 THE TOY TRAIN | 29.26 | 35.61 | 6.35 |
| S6 PLAYING HOUSE | 35.61 | 45.45 | 9.84 |
| S7 THE FOUNDATION | 45.45 | 51.93 | 6.48 |
| S8 THE FAMILY | 51.93 | 62.00 | 10.07 |

## Lines (caption timing)

| Start (s) | End (s) | Scene | Line |
|---:|---:|---|---|
| 0.00 | 2.15 | S1 THE MARK | You have been marked, and you know it. |
| 2.84 | 5.02 | S2 THE ARCADE | You are only ten at an arcade. |
| 5.51 | 6.30 | S2 THE ARCADE | You are playing a game. |
| 7.09 | 8.42 | S2 THE ARCADE | He is already watching you. |
| 9.08 | 9.96 | S3 THE APPROACH | He stops beside you. |
| 10.67 | 11.56 | S3 THE APPROACH | In calm voice, |
| 12.21 | 13.62 | S3 THE APPROACH | he says he is a police officer, |
| 14.02 | 15.76 | S3 THE APPROACH | and that something has happened to your parents. |
| 16.40 | 17.02 | S3 THE APPROACH | You follow him, |
| 17.50 | 19.42 | S3 THE APPROACH | but no one stops you, and you go with him. |
| 20.74 | 22.25 | S4 THE LOCKED ROOM | You wake up somewhere quiet. |
| 22.88 | 25.25 | S4 THE LOCKED ROOM | The room is locked. No windows. No phone. |
| 25.88 | 28.51 | S4 THE LOCKED ROOM | Only cowboy pajamas, folded, waiting for you. |
| 29.26 | 30.69 | S5 THE TOY TRAIN | A toy train circles the table. |
| 31.44 | 32.76 | S5 THE TOY TRAIN | Arthur sits across from you, |
| 33.14 | 35.11 | S5 THE TOY TRAIN | calling you by his name, Arthur, not yours. |
| 35.61 | 39.13 | S6 PLAYING HOUSE | He makes you play out the childhood he lost. The boy is first. |
| 39.77 | 40.51 | S6 PLAYING HOUSE | The boy was him. |
| 40.97 | 41.61 | S6 PLAYING HOUSE | He was ten. |
| 42.23 | 44.56 | S6 PLAYING HOUSE | A good man, playing house. |
| 45.45 | 46.45 | S7 THE FOUNDATION | When your part ends, |
| 46.90 | 49.46 | S7 THE FOUNDATION | he will bury you beneath the foundation of a new house |
| 49.93 | 51.15 | S7 THE FOUNDATION | where no one will ever look. |
| 51.93 | 52.49 | S8 THE FAMILY | Then the woman, |
| 52.98 | 53.50 | S8 THE FAMILY | then the mother, |
| 54.06 | 54.55 | S8 THE FAMILY | then the father. |
| 54.96 | 56.99 | S8 THE FAMILY | Each scene is from his past. |
| 57.66 | 58.53 | S8 THE FAMILY | You are his plaything, |
| 59.17 | 60.23 | S8 THE FAMILY | and you have been marked. |

Last word ends 60.23 s; 60.23–62.00 s is the tail hold/fade to
black (loop point into scene 1).

## Shots (frame-rounded, what the render cuts on)

| Shot | Scene | Start (s) | Duration (s) | Frames |
|---:|---|---:|---:|---|
| 1 | S1 | 0.00 | 1.17 | 1–35 |
| 2 | S1 | 1.17 | 1.67 | 36–85 |
| 3 | S2 | 2.83 | 2.40 | 86–157 |
| 4 | S2 | 5.23 | 1.77 | 158–210 |
| 5 | S2 | 7.00 | 2.07 | 211–272 |
| 6 | S3 | 9.07 | 2.47 | 273–346 |
| 7 | S3 | 11.53 | 2.90 | 347–433 |
| 8 | S3 | 14.43 | 2.53 | 434–509 |
| 9 | S3 | 16.97 | 3.77 | 510–622 |
| 10 | S4 | 20.73 | 1.97 | 623–681 |
| 11 | S4 | 22.70 | 1.60 | 682–729 |
| 12 | S4 | 24.30 | 1.70 | 730–780 |
| 13 | S4 | 26.00 | 3.27 | 781–878 |
| 14 | S5 | 29.27 | 2.13 | 879–942 |
| 15 | S5 | 31.40 | 1.90 | 943–999 |
| 16 | S5 | 33.30 | 2.30 | 1000–1068 |
| 17 | S6 | 35.60 | 3.23 | 1069–1165 |
| 18 | S6 | 38.83 | 3.03 | 1166–1256 |
| 19 | S6 | 41.87 | 3.60 | 1257–1364 |
| 20 | S7 | 45.47 | 2.17 | 1365–1429 |
| 21 | S7 | 47.63 | 1.97 | 1430–1488 |
| 22 | S7 | 49.60 | 2.33 | 1489–1558 |
| 23 | S8 | 51.93 | 1.20 | 1559–1594 |
| 24 | S8 | 53.13 | 1.20 | 1595–1630 |
| 25 | S8 | 54.33 | 1.27 | 1631–1668 |
| 26 | S8 | 55.60 | 3.50 | 1669–1773 |
| 27 | S8 | 59.10 | 2.90 | 1774–1860 |

Walk speeds at the new timing (gait LOCKED, unchanged):
S2 Arthur enter 1.08 m/s, S3 Arthur approach 0.81 m/s, S3
to-exit Arthur 0.99 / boy 1.12 m/s, S3 exit Arthur 0.94 /
boy 1.31 m/s — all inside the sane 0.8–1.6 m/s band, so no
blocking distances were changed.
