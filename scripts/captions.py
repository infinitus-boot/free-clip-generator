#!/usr/bin/env python3
"""Generate bold @deagzzzshorts-style captions (.ass) with optional watermark."""
import argparse, json, re

PALETTE = ["&HFFFFFF&", "&H3DFF4D&", "&H00E0FF&", "&H2A2AFF&", "&HFFE500&"]
WHITE, YELLOW, GREEN = "&HFFFFFF&", "&H00E6FF&", "&H3DFF4D&"
FILLER = {"um", "uh", "uhh", "umm", "hmm", "erm"}


def t(sec):
    sec = max(0.0, sec); h = int(sec // 3600); m = int(sec % 3600 // 60); s = sec % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def load_words(path, start, dur):
    out = []
    for ev in json.load(open(path, encoding="utf-8")).get("events", []):
        base = ev.get("tStartMs", 0)
        for seg in ev.get("segs", []) or []:
            raw_w = (seg.get("utf8") or "").replace("&gt;", ">").strip()
            w = re.sub(r"[{}\\]|^>+", "", raw_w).strip()
            if not w or w == "\n" or re.fullmatch(r"\[.*\]", w) or w.lower().strip(".,!?") in FILLER:
                continue
            ts = (base + seg.get("tOffsetMs", 0)) / 1000.0 - start
            if 0 <= ts <= dur:
                out.append([ts, w.upper()])
    out.sort(key=lambda x: x[0])
    return out


def phrases(words, max_chars=20):
    groups, cur = [], []
    for ts, w in words:
        if cur:
            gap = ts - cur[-1][0]
            length = sum(len(x[1]) + 1 for x in cur) + len(w)
            if gap > 0.60 or length > max_chars or cur[-1][1][-1:] in ".?!*":
                groups.append(cur); cur = []
        cur.append([ts, w])
    if cur:
        groups.append(cur)
    return groups


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--captions", required=True)
    ap.add_argument("--start", type=float, required=True)
    ap.add_argument("--dur", type=float, required=True)
    ap.add_argument("--quality", default="1080")
    ap.add_argument("--out", required=True)
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--style", choices=["glow", "clean", "bold", "box-white", "box-yellow"])
    ap.add_argument("--pos-y", type=float, default=0.50)
    ap.add_argument("--handle", default="")
    ap.add_argument("--no-handle", action="store_true")
    a = ap.parse_args()

    style = a.style or ("clean" if a.full else "glow")
    W, H = (1080, 1920) if a.quality == "1080" else (720, 1280)
    k = W / 1080
    y = int(H * a.pos_y)
    sz = {"glow": 106, "clean": 116, "bold": 138, "box-white": 94, "box-yellow": 94}[style]
    maxc = {"glow": 20, "clean": 20, "bold": 14, "box-white": 16, "box-yellow": 16}[style]

    def S(name, font, size, prim, bold, italic, border, outline, shadow, outc, back, spacing):
        return (f"Style: {name},{font},{int(size * k)},{prim},{prim},{outc},{back},{bold},{italic},0,0,100,100,"
                f"{spacing},0,{border},{outline},{shadow},5,40,40,0,1")

    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2

[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
{S('glow', 'Poppins', sz, '&H00FFFFFF', -1, -1, 1, 0, int(7 * k), '&H00000000', '&HC0000000', 7)}
{S('glowbg', 'Poppins', sz, '&H00FFFFFF', -1, -1, 1, 0, 0, '&H00FFFFFF', '&H00000000', 7)}
{S('clean', 'Poppins', sz, '&H00FFFFFF', -1, 0, 1, 0, int(7 * k), '&H00000000', '&HC0000000', 4)}
{S('bold', 'Poppins', sz, '&H0000E6FF', -1, 0, 1, int(10 * k), int(2 * k), '&H00000000', '&H80000000', 1)}
{S('box-white', 'Poppins', sz, '&H00FFFFFF', -1, 0, 3, int(14 * k), 0, '&H00000000', '&H00000000', 1)}
{S('box-yellow', 'Poppins', sz, '&H00000000', -1, 0, 3, int(14 * k), 0, '&H0000E6FF', '&H00000000', 1)}
{S('handle', 'Poppins', 42, '&H00FFFFFF', -1, 0, 1, 0, 2, '&H00000000', '&H80000000', 1)}

[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
    words = load_words(a.captions, a.start, a.dur)
    lines, n_events = [], 0
    groups = phrases(words, maxc)
    for gi, grp in enumerate(groups):
        phrase_text = " ".join(x[1] for x in grp)
        is_callout = "*" in phrase_text
        col = GREEN if is_callout else PALETTE[gi % len(PALETTE)]
        phrase_end = min(a.dur, grp[-1][0] + 0.9)
        if gi + 1 < len(groups):
            phrase_end = min(phrase_end, groups[gi + 1][0][0])

        for j, (ts, _) in enumerate(grp):
            end = grp[j + 1][0] if j + 1 < len(grp) else phrase_end
            if end - ts < 0.05:
                continue
            parts = []
            for q in range(j + 1):
                w = grp[q][1]
                newest = q == j
                if is_callout or style == "glow":
                    c = col
                elif style == "clean":
                    c = YELLOW if newest else WHITE
                else:
                    c = None
                pre = "{\\alpha&HB0&\\fscx116\\fscy116\\t(0,110,\\alpha&H00&\\fscx100\\fscy100)" if newest else "{\\alpha&H00&\\fscx100\\fscy100"
                pre += (f"\\1c{c}" if c else "") + "}"
                parts.append(pre + w)
            text = " ".join(parts)
            fade = "\\fad(0,120)" if j + 1 == len(grp) else ""
            pos = f"{{\\pos({W // 2},{y}){fade}}}"
            if style == "glow" or is_callout:
                glow = text.replace("\\1c" + col, f"\\1c{col}\\3c{col}\\bord{int(9 * k)}\\blur{int(14 * k)}")
                lines.append(f"Dialogue: 0,{t(ts)},{t(end)},glowbg,,0,0,0,,{pos}{glow}")
            lines.append(f"Dialogue: 1,{t(ts)},{t(end)},{style},,0,0,0,,{pos}{text}")
            n_events += 1

    handle = a.handle.strip()
    if handle and not a.no_handle:
        lines.append(f"Dialogue: 2,{t(0)},{t(a.dur)},handle,,0,0,0,,{{\\pos({W // 2},{int(H * 0.85)})\\alpha&H65&}}{handle}")

    open(a.out, "w", encoding="utf-8").write(head + "\n".join(lines) + "\n")
    print(f"{a.out}: style={style}, {len(groups)} phrases, {n_events} events, watermark={handle or 'none'}")


if __name__ == "__main__":
    main()
