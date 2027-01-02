# HANNIBAL — final VO script

**160 words, 8 scenes, 26 shots, ~61 s placeholder timing**
(3.2 words/s + holds in `shot_plan.py`). Timing is an estimate
until Bruk's VO take exists; then scene starts are re-fit to the
actual audio (silence gaps), exactly as Trinity was. Video fits
voice — never time-stretch the voice.

Approved verbatim by Bruk, 2027-01-02. `shot_plan.VOICE_OVER`
holds the same text, one entry per scene — if one changes,
change both and re-check per-shot `vo_words`.

Design notes, so nobody "fixes" them away:

- Scene-first, not fact-first: no biography, no explanation of
  Hannibal. The viewer sits at the table, talks about their
  mother, makes small rude mistakes, and feels it before
  understanding it.
- The hook loops: last line = first line, over fade to black,
  so a replay reads as the invitation arriving again.
- Violence is implied only: a knife heard off-screen, a covered
  dish never opened. No depiction, no graphic detail. The
  politeness is the menace.
- Hannibal is inspired-by, not an actor likeness.

## 1. Clean copy-paste block (Google AI Studio)

Paste exactly. Plain text, no markers, one scene per line.

```text
You have been invited to dinner, and you already said yes.
The house smells like wine and something roasting. He takes your coat himself. He asks about your mother — not small talk, he actually waits for the answer. Nobody has ever listened to you like that.
At the table you laugh too loud. You reach across him for the salt. Small things. He only smiles and refills your glass.
Later you notice your phone is not where you left it. The other chairs are empty now. You don't remember anyone leaving.
From the kitchen, a knife being sharpened. Slow. Patient.
He comes back carrying a covered dish, sets it in front of you, and sits down across from you like this is the part he has been waiting for all night.
"Before we begin," he says, "tell me — were you always this rude, or did I bring it out of you?"
You have been invited to dinner, and you already said yes.
```

## 2. Voice direction prompt

```text
Calm, cold, slow adult male narrator, close to the microphone.
Intimate, not theatrical: you are telling one person what
already happened to them. Warmth only in the dinner memories
(wine, coat, mother), and let it drain out scene by scene.
Real silence between short sentences; downward inflection, no
uptalk, never shouting. "Small things." is quiet and damning.
"Slow. Patient." is two separate beats with silence between.
The rude line is polite and almost gentle — that is what makes
it frightening. Final line identical in delivery to the first,
so the loop is seamless. Roughly 60 seconds with pauses.
```

## 3. Directed version (pause markers)

**Warning:** some TTS tools read bracketed markers aloud. Test
the first line; if markers are spoken, use §1 + §2 instead.

```text
You have been invited to dinner, [pause] and you already said yes. [long pause]
The house smells like wine and something roasting. [pause] He takes your coat himself. [pause] He asks about your mother — not small talk, [pause] he actually waits for the answer. [pause] Nobody has ever listened to you like that. [long pause]
At the table you laugh too loud. [pause] You reach across him for the salt. [pause] Small things. [long pause] He only smiles and refills your glass. [pause]
Later you notice your phone is not where you left it. [pause] The other chairs are empty now. [pause] You don't remember anyone leaving. [long pause]
From the kitchen, a knife being sharpened. [long pause] Slow. [pause] Patient. [long pause]
He comes back carrying a covered dish, [pause] sets it in front of you, [pause] and sits down across from you [pause] like this is the part he has been waiting for all night. [long pause]
"Before we begin," he says, [pause] "tell me — were you always this rude, [pause] or did I bring it out of you?" [long pause]
You have been invited to dinner, [pause] and you already said yes.
```

## 4. Scenes

| Scene | Title | Beat |
|---|---|---|
| 1 | THE INVITATION | Card insert, Hannibal ECU smile |
| 2 | YOUR MOTHER | Coat taken, he listens, guest relaxes |
| 3 | SMALL THINGS | Laugh, salt reach, eyes, wine refill |
| 4 | EMPTY CHAIRS | Phone gone, guests gone |
| 5 | THE KITCHEN | Doorway dark, knife heard |
| 6 | THE COVERED DISH | He returns, dish placed, he sits |
| 7 | RUDE | ECU line, three beats |
| 8 | YES | Hand on dome, smile, fade/loop |

## 5. Sending the audio back (`vo.wav`)

Generate the take, send the file to jeff or drop it at
`build_output/hannibal/vo.wav`. Do not time-stretch it.
Loudness-normalize at assembly (README). Music/effects far
under the voice; knife sharpening and the final pulse are the
sound-design anchors.
