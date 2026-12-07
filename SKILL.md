---
name: stream-clip-pro
description: YouTube Shorts Production, Editing & Growth skill for @cryoeditzzz. Scans streams at flash speed, defaults to research-backed 50-59s multi-cut context-to-ending edits (Format B), with Format A only for complete 20-35s moments; adds stakes-setting setup cuts, complete scene endings and W/L emotional tags, 1.5s hooks, auto split/duo_split/smart-track/wide_fit framing, glossy DEAGZ CC/unsharp polish, *CHAPTER* markers with typing SFX, slow-mo payoffs, raw-first or climax beat-drop audio, clean non-bot titles, and a 6-line pre-render approval plan.
---

# Stream Clip Pro (`@cryoeditzzz`): link → flash scan → 6-line plan → 9:16 edit

`SKILL_DIR` = the folder containing this file.
Style reference: `references/style-guide.md` and `references/images/` (read before editing).

## 1. Clip Selection & Two Strict Formats
NEVER select post-game small talk, casual walking, or "what should we stream next?" planning conversations. Pick ONLY moments fitting one of these two formats:
- **Format A — Single-Moment Action/Comedy (20–35 seconds):**
  - 1 fight, 1 fail, 1 jump scare, or 1 fast punchline. Zero filler.
  - Structure: `0:00–0:03` Instant Hook → Escalation/Action → Clean Payoff.
- **Format B — "Attempt Ladder" or Multi-Beat Escalation Story (45–58 seconds):**
  - ONLY use 45–58s when there are **4+ distinct escalating beats/scene shifts** (something new every 3–6 seconds) leading to the biggest payoff in the last 5 seconds.
  - Best formula: `*FIRST TRY*` (Fail) → `*SECOND TRY*` (Fail) → Twist/Adjustment → `*LAST ATTEMPT*` (WIN / Peak Emotion).
  - Supports **Past Callback Hooks** (`*EARLIER THAT DAY*`) and **Time-Skips** (`*3 MONTHS LATER*`, `*8 MONTHS LATER*`).

## 1B. Length, Context & Complete Endings (research-backed, default ON)
- **Default length = 50–59 seconds** (Format B). Audience research shows 50–59s Shorts keep more viewers and reach a wider audience than 30s clips. Use **20–35s (Format A) ONLY when the full setup + payoff + scene ending all fit cleanly inside that window** — otherwise go 50–59s.
- **NEVER cut before the scene resolves.** An edit that stops mid-beat is incomplete: viewers do not know why the subject is scared/angry/chasing, and they never see how it ends. Always show (1) a short setup so a stranger understands the stakes, (2) the escalation, (3) the payoff, and (4) the actual ending of the scene (the conversation/action reaches a natural close).
- **Context Ladder (multi-cut edit, 6–9 segments):** `WHY` (1–2 setup cuts, 4–7s each) → `ESCALATION` (3–5 cuts, 3–8s each, something new every 3–6s) → `PAYOFF` → `SCENE ENDING` (6–12s, complete sentence/action). Hard-cut between beats; use camera flashes on the cut.
- **Emotional ending tag:** close the final ~3 seconds with an on-screen chapter card such as `*W SPEED*`, `*L SPEED*`, `*W [NAME]*` or `*L [NAME]*` (via `--narrator T,3,*L SPEED*` or a segment `label`), with the typing SFX. Pick W or L to match what actually happened and the title's promise. **No freeze-frame ending** (see HARD QA BAN).

## 2. The First 1.5 Seconds (Stop the Swipe)
- NEVER start mid-sentence, with a faded blur, or with calm setup.
- Start at peak shock, loud scream/action, high stakes (*"I bet you 5M subscribers..."*), or a bold 2–4 word context label (`*48 HOURS IN...*`, `*HE LOST $524K*`) so a stranger grasps the stakes in under 2 seconds.

## 3. Framing, Visual Polish & Retention "Eye Candy"
- **Webcam present → Split-screen** (`assemble.py` detects per segment: facecam top, gameplay/action bottom, zero subtitle bleed onto top half, zero duplicate/corner secondary cams).
- **Two callers/people side-by-side (Omegle/calls) → `duo_split`** (left on top, right on bottom).
- **No webcam → `smart-track` or `wide_fit`** (auto-removes webcam split mid-video when streamer leaves desk; never blind static center-crop!). Keep all faces, timers, and scores 100% uncropped; cut empty chair/wall frames.
- **Glossy DEAGZ Polish:** `render.py` applies crisp `eq` CC + `unsharp` automatically.
- **On-Screen `*CHAPTER*` Props & Visual Aids:**
  - Use `*FIRST TRY*`, `*SECOND TRY*`, `*TARGET*`, `*LAST ATTEMPT*`, `*GOAT FOR A REASON*` via `--narrator` or segment `label` (`fx.py` automatically triggers crisp 1.4s `typing` SFX).
  - Add `--arrow` face/object pointers, `--wasted T,DUR` B&W fail hits, or `"speed": 0.65` slow-mo on the final winning segment in `segments.json`.
  - NEVER insert jarring mid-action freeze-frame emojis during a buildup/sprint (`--no-freeze` for clean races/Format A).
- **HARD QA BAN:** NEVER output a frozen/blurred ending screen, leftover UI popups ("Photo Studio / Settings"), or mid-sentence cutoffs. End cleanly right after a completed sentence or peak payoff.

## 4. Audio Rules (Raw First, Climax Beat-Drop Only)
- **Default = RAW STREAM AUDIO** (`omit --bgm` and `--music-plan`) when Speed's raw voice, yelling, and game audio carry the clip. No random SFX spam.
- **Music Exception (Challenge Ladder / Emotional Finale / Quiet IRL):**
  - Keep BGM heavily ducked (`0.09–0.12`, ~`-20dB` to `-25dB`) and muffled under speech during buildup.
  - Trigger the beat drop (`--boom-t`) + slow-mo/impact ONLY on the final winning or emotional climax (last 3–5 seconds).

## 5. YouTube Title & Metadata Rules (No Bot/AI Look)
- **STRICTLY BAN `*asterisks*` inside YouTube titles** (`*...*` is ONLY for on-screen chapter graphics).
- **STRICTLY BAN `#hashtags` and multiple spaces inside YouTube titles.** Put all `#hashtags` (3–5 focused tags) cleanly in the Description.
- Keep titles **4–7 punchy words** using curiosity/contrast formulas:
  - `"Bro went through EVERY emotion"`
  - `"Why Does Speed Always Do This?"`
  - `"It's Unbreakable Until Speed Touches It"`
  - `"100m in 10.35 Seconds is CRAZY"`
- **Title-to-Ending Match:** The video MUST deliver the payoff promised in the title before ending, AND show the scene's real ending (no mid-beat cutoff). The final emotional tag (`*W SPEED*` / `*L SPEED*`) must agree with the title.
- **Watermark:** No hardcoded watermark. Only add `--handle` if chosen in Stage 4D.

---

## Stage 0: Setup
Run `bash SKILL_DIR/scripts/setup.sh`.

## Stage 1: Intake
Ask one question: **"Paste the stream/video link."**

## Stage 2: Get Media (1 command)
```bash
python -m yt_dlp -J --write-auto-subs --sub-langs "en.*,en-orig,en" --sub-format json3 --skip-download --no-playlist -o work/captions "<url>" > work/info.json
```

## Stage 3: Scan & Select (flash speed)
```bash
python SKILL_DIR/scripts/scan.py --info work/info.json --captions work/captions.en.json3 --url "<url>" --n 8 --clip-len 40 --out work/candidates.json
```
Pick the moment that satisfies **Section 1B**: 50–59s default, context cuts first, payoff and complete scene ending included. Never pick post-game small talk or planning chatter.

## Stage 4: Assemble the 9:16 Edit
1. Write `work/segments.json`: list of `{"start": <source seconds>, "dur": <seconds>, "label": "*CHAPTER*" or "", "transition": "camera_flash"}` following the Context Ladder.
2. Run:
```bash
python SKILL_DIR/scripts/assemble.py --segments work/segments.json --info work/info.json --captions work/captions.en.json3 --quality 1080 --out work/window.mp4 --cuts-out work/cuts.json --cap-out work/captions_sliced.json3
```
3. **Facecam check:** if the source has a visible webcam but `assemble.py` reports `smart-track`, force `facecam` + `focus` per segment (split-screen) per Section 3. Shift `focus` to remove any duplicate corner cam from the gameplay panel. NEVER accept a crop that loses the face, the scores, or the action.

## Stage 5: Captions, FX & Music
```bash
python SKILL_DIR/scripts/captions.py --captions work/captions_sliced.json3 --start 0 --dur DUR --quality 1080 --out work/cap.ass --style glow --pos-y 0.5 --no-handle
python SKILL_DIR/scripts/fx.py --src work/window.mp4 --start 0 --dur DUR --captions work/captions_sliced.json3 --cuts work/cuts.json --intensity high --no-freeze --narrator "DUR-3,3,*L SPEED*" --out work/fx.json
python SKILL_DIR/scripts/music.py --clip-audio work/clip.wav --dur DUR --music-dir SKILL_DIR/assets/music --captions work/captions_sliced.json3 --mood comedy --boom-t PAYOFF_T --out work/bgm.wav --plan work/music_plan.json
```
Raw audio is the default; add BGM only as the ducked, climax-only exception in Section 4. The `--narrator` card is the required emotional ending tag from Section 1B.

## Stage 6: Render & QA
```bash
python SKILL_DIR/scripts/render.py --src work/window.mp4 --start 0 --dur DUR --out out/FINAL.mp4 --quality 1080 --captions work/cap.ass --fx work/fx.json --bgm work/bgm.wav --music-plan work/music_plan.json --sfx-dir SKILL_DIR/assets/sfx
```
QA checklist: 1080x1920, 50–59s, A/V sync, −14 LUFS, no duplicate cams, no frozen/blurred ending, scene actually resolves, emotional tag present, title matches the ending.

## Stage 7: Metadata
Use Section 5 rules: 4–7 word title, no asterisks/hashtags/double spaces in the title, 3–5 hashtags in the description only.