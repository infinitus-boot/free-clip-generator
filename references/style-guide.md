# Style guide (measured on the user's reference clips)

Images are in `references/images/`. Final output is always a **vertical short (9:16)**.
The reference videos are 1080 px wide; sizes below are for a 1080-wide frame (scale by 0.667 for 720p).

## Layout A: webcam present → split
- Webcam on top, content on the bottom, both full width. Seam measured at **50 %** (0.49–0.51 over 6 samples). Your stills show 36–50 %, so use 50/50 by default and 40/60 for a small webcam.
- Thin bright seam line between the panels. The caption sits on the seam.
- Examples: `ref-split-gta-ohhh.jpg`, `ref-split-bike.jpg`, `ref-split-shocked.jpg`, `ref-video-split-sheet.jpg`.

## Layout B: no webcam → full-frame 9:16
- Crop-fill the whole canvas (no bars, no 16:9 strip). Keep the face centered, follow the speaker.
- Caption centred around 50 % of the height (sometimes higher, 30–45 %, when the face is low).
- Examples: `ref-fullframe-*.jpg`, `ref-video-fullframe-sheet.jpg`.

## Captions (measured)
- **Word by word:** a phrase builds up as each word is spoken (a new word every ~0.2–0.4 s), the newest word fades/pops in, the phrase stays ~1 s after its last word, then fades. Phrases are short: 1–5 words, max ~21 characters, ALL CAPS.
- **Size:** capital letters about 45–50 px tall (≈ 3.3 % of the 1440 px frame height), letter pitch about 42–47 px, so a 21-character phrase fills ~81–94 % of the width.
- **Look:** heavy geometric sans with wide letter spacing, **soft drop shadow instead of a thick outline**.
- **Glow style (split reference):** italic, one colour per phrase (pink, green, yellow, red, cyan) with a soft glow.
- **Clean style (full-frame reference):** white text, the newest word yellow, soft shadow, slight glow.
- **Other styles in the user's images:** big yellow text with a thick black outline ("I ACCEPTING"), white text in a black box ("GO"), black text on a yellow box ("MY"), cyan "OHHHH" on the seam. Available as `bold`, `box-white`, `box-yellow`.
- Small channel handle at the bottom-centre (about 85 % of the height) in the references. The skill uses the user's own handle, **@orangeclipper1330**.

## Effects (measured)
- **Cut pace:** split video 6 hard cuts in 50 s (~1 per 8 s); full-frame video 19 cuts in 39 s (~1 per 2 s). Slow push-in on the speaker, then a jump cut.
- **White flash:** ~7 frames at 60 fps (~0.12 s), 4 in the full-frame video (at 0 s, 1.8 s, 5.2 s, 23 s), 1 in the split video (8.4 s). Both clips start with a flash.
- **Red pulse:** the whole frame tinted red for ~0.4 s at the dramatic beat ("NAH").
- **Blur / whip:** short motion blur at cuts (~0.15–0.2 s). Not automated yet.
- **Emoji:** one emoji above the caption at laugh/shock peaks (e.g. 😂), not on every line.
- **Loudness:** −7.6 LUFS (split video, very loud) and −14.0 LUFS (full-frame). The skill uses −14 LUFS.

## Not measured
- Exact per-word timing of every caption and the blur transition length. These use estimates.
