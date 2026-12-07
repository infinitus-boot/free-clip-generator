#!/usr/bin/env python3
"""Momentum-preserving effects: Narrator+typing, Wasted B&W fail flash, Ending freeze, shutters, alerts, boom, arrows."""
import argparse, json, re, subprocess
from pathlib import Path
import numpy as np

SR = 8000
EMOJI_RULES = [
    ({"haha", "lol", "funny", "laugh", "laughing", "joke", "hahaha", "lmao", "lesson", "aura", "bark", "apple"}, "😂"),
    ({"no", "way", "what", "omg", "god", "wait", "bro", "crazy", "insane", "look"}, "😱"),
    ({"fuck", "shit", "damn", "hate", "stop", "mad", "angry", "nah"}, "🤬"),
    ({"dad", "mom", "love", "proud", "always", "cry", "sad", "sorry", "hurt", "gift", "loved"}, "❤️‍🩹"),
    ({"fire", "win", "won", "clutch", "yes", "let's", "lets", "go", "sheesh"}, "🔥"),
    ({"fastest", "cold", "freeze", "ice"}, "🥶"),
    ({"wasted", "rip", "revenge", "sold", "quicksell", "knocked", "died", "dead", "skull", "slowmotion"}, "💀"),
]
PHOTO_WORDS = {"picture", "pic", "photo", "camera", "cheese", "smile", "posing", "pose", "taking"}
ALERT_WORDS = {"wait", "realized", "look", "check", "who", "meanwhile", "mom", "fastest", "challenge"}
BOOM_WORDS = {"worst", "nah", "dead", "cooked", "crazy", "insane", "bro", "wtf", "damn", "never", "lesson", "aura", "apple", "sold", "crashed", "slapped"}
SAD_WORDS = {"sorry", "why", "cry", "crying", "miss", "lost", "hurt", "alone", "dead", "died", "sad", "pain", "wasted", "disappointed"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--start", type=float, default=0)
    ap.add_argument("--dur", type=float, required=True)
    ap.add_argument("--captions")
    ap.add_argument("--cap-start", type=float, default=0)
    ap.add_argument("--music-plan")
    ap.add_argument("--cuts", help="work/cuts.json from assemble.py")
    ap.add_argument("--intensity", choices=["normal", "high"], default="normal")
    ap.add_argument("--dizzy", action="store_true")
    ap.add_argument("--dizzy-range", action="append", default=[])
    ap.add_argument("--riser", action="append", type=float, default=[])
    ap.add_argument("--arrow", action="append", default=[])
    ap.add_argument("--narrator", action="append", default=[], help="T,DUR,*CHAPTER TEXT* (auto-adds typing SFX)")
    ap.add_argument("--wasted", action="append", default=[], help="T[,DUR] for B&W Wasted fail hit + wasted_boom SFX")
    ap.add_argument("--freeze", help="explicit ending punchline freeze: T[,DUR[,funny|sad]]")
    ap.add_argument("--no-freeze", action="store_true")
    ap.add_argument("--allow-emoji", action="store_true")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    hi = a.intensity == "high"

    raw = subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-ss", str(a.start), "-t", str(a.dur), "-i", a.src,
         "-vn", "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"],
        capture_output=True
    ).stdout
    x = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    step = SR // 4
    n = len(x) // step
    rms = np.sqrt(np.mean(x[:n * step].reshape(n, step) ** 2, axis=1)) + 1e-6 if n else np.array([1e-6])
    base = float(np.median(rms))
    spike = rms / max(base, 1e-4)

    words = []
    asterisk_times = []
    if a.captions:
        for ev in json.load(open(a.captions, encoding="utf-8")).get("events", []):
            b = ev.get("tStartMs", 0)
            ev_text = "".join((sg.get("utf8") or "") for sg in (ev.get("segs", []) or []))
            if "*" in ev_text:
                ts_ast = b / 1000.0 - a.cap_start
                if 0 <= ts_ast < a.dur:
                    asterisk_times.append(round(ts_ast, 2))
            for sg in ev.get("segs", []) or []:
                w = (sg.get("utf8") or "").strip().lower()
                if w:
                    words.append(((b + sg.get("tOffsetMs", 0)) / 1000.0 - a.cap_start, re.sub(r"[^a-z'*]", "", w)))

    t_fx = 2.0 if hi else 2.4
    gap = 1.8 if hi else 2.3
    max_peaks = max(3, min(14, int(a.dur // 5.5)))
    peaks = []
    for i in np.argsort(-spike):
        t = i * 0.25
        if spike[i] < t_fx or t < 0.8 or t > a.dur - 0.6:
            continue
        if all(abs(t - p[0]) >= gap for p in peaks):
            peaks.append((t, float(spike[i]), int(i)))
        if len(peaks) >= max_peaks:
            break

    events = []
    scene_labels = []
    typing_times = []

    def add_typing(ts):
        if all(abs(ts - tt) >= 2.2 for tt in typing_times) and len(typing_times) < 5:
            events.append({"t": round(max(0.0, ts), 2), "type": "typing", "sfx": "typing"})
            typing_times.append(ts)

    if a.cuts and Path(a.cuts).exists():
        cuts_data = json.load(open(a.cuts, encoding="utf-8"))
        for c in cuts_data.get("cuts", []):
            ct = float(c["t"])
            if c.get("transition") == "camera_flash" and ct > 0.2:
                events.append({"t": round(ct, 2), "type": "camera_flash", "sfx": "camera_shutter"})
            if c.get("label"):
                lt = round(ct + 0.05, 2)
                scene_labels.append({"t": lt, "dur": round(float(c.get("dur", 2.0)), 2), "text": c["label"]})
                add_typing(lt)

    for nr in a.narrator:
        ps = nr.split(",", 2)
        nt, nd, ntxt = float(ps[0]), float(ps[1]), ps[2].strip()
        scene_labels.append({"t": round(nt, 2), "dur": round(nd, 2), "text": ntxt})
        add_typing(nt)

    for at in asterisk_times:
        add_typing(at)

    for rt in a.riser:
        events.append({"t": round(max(0.0, rt), 2), "type": "riser", "sfx": "riser"})

    # B&W Wasted fail hits (used on Attempt 1 / Attempt 2 fails inside Attempt Ladder stories)
    for ws in a.wasted:
        ps = ws.split(",")
        wt = float(ps[0])
        wd = float(ps[1]) if len(ps) > 1 else 1.0
        events.append({"t": round(wt, 2), "type": "highlight", "hold": round(wd, 2), "kind": "sad"})
        events.append({"t": round(wt, 2), "type": "boom", "sfx": "wasted_boom"})
        scene_labels.append({"t": round(wt + 0.05, 2), "dur": round(wd, 2), "text": "WASTED"})

    freeze_ev = None
    if not a.no_freeze:
        if a.freeze:
            parts = a.freeze.split(",")
            ft = float(parts[0])
            fd = float(parts[1]) if len(parts) > 1 else min(2.2, max(1.4, a.dur - ft - 0.10))
            fmode = parts[2] if len(parts) > 2 else "funny"
            freeze_ev = {"t": round(ft, 2), "type": "highlight", "hold": round(fd, 2), "kind": fmode}
        elif a.dur >= 14.0:
            end_peaks = [p for p in peaks if a.dur * 0.85 <= p[0] <= a.dur - 1.5]
            if end_peaks:
                pick_p = max(end_peaks, key=lambda p: p[1])
                ft = round(pick_p[0], 2)
                near = {w for ts, w in words if ft - 2.0 <= ts <= ft + 1.5}
                fmode = "sad" if len(near & SAD_WORDS) >= 1 else "funny"
                hold = round(min(2.0, max(1.4, a.dur - ft - 0.08)), 2)
                freeze_ev = {"t": ft, "type": "highlight", "hold": hold, "kind": fmode}

    if freeze_ev:
        events.append(freeze_ev)

    boom_t = None
    if a.music_plan:
        mp = json.load(open(a.music_plan, encoding="utf-8"))
        boom_t = mp.get("boom_t")
        if boom_t and 1.0 < boom_t < a.dur - 0.5:
            events.append({"t": round(boom_t, 2), "type": "flash"})
            events.append({"t": round(boom_t, 2), "type": "zoom"})
            if not a.riser and boom_t >= 2.0:
                events.append({"t": round(max(0.0, boom_t - 1.4), 2), "type": "riser", "sfx": "riser"})

    sfx_used = [e["t"] for e in events if e.get("sfx") and e["sfx"] != "typing"]
    def can_sfx(ts):
        return all(abs(ts - s) >= 2.8 for s in sfx_used) and len(sfx_used) < 6

    for ts, w in words:
        if 1.5 <= ts <= a.dur - 1.0 and w in PHOTO_WORDS and can_sfx(ts):
            events.append({"t": round(ts, 2), "type": "camera_flash", "sfx": "camera_shutter"})
            sfx_used.append(ts)
            break

    arrows = []
    for ar in a.arrow:
        ps = ar.split(",", 4)
        at = float(ps[0])
        arrows.append({
            "t": at, "dur": float(ps[1]),
            "x": float(ps[2]), "y": float(ps[3]),
            "label": ps[4].strip() if len(ps) > 4 else ""
        })
        if can_sfx(at):
            events.append({"t": round(at, 2), "type": "zoom", "sfx": "alert_ping"})
            sfx_used.append(at)

    if freeze_ev and can_sfx(freeze_ev["t"]):
        sfx_name = "wasted_boom" if freeze_ev["kind"] == "sad" else "boom"
        events.append({"t": freeze_ev["t"], "type": "boom", "sfx": sfx_name})
        sfx_used.append(freeze_ev["t"])

    for idx_p, (t, sp, _) in enumerate(sorted(peaks)):
        if freeze_ev and freeze_ev["t"] - 0.35 <= t <= freeze_ev["t"] + freeze_ev["hold"] + 0.15:
            continue
        te = round(max(0.4, t - 0.05), 2)
        near = {w for ts, w in words if t - 1.5 <= ts <= t + 1.0}
        events.append({"t": te, "type": "zoom"})

        if (sp >= 3.3 or (near & BOOM_WORDS and sp >= 2.5)) and can_sfx(t):
            events.append({"t": te, "type": "boom", "sfx": "boom"})
            sfx_used.append(t)
        elif (near & ALERT_WORDS) and can_sfx(t) and sp >= 2.5:
            events.append({"t": te, "type": "flash", "sfx": "alert_ping"})
            sfx_used.append(t)
        elif idx_p % 2 == 1 and can_sfx(t) and sp >= 2.8:
            events.append({"t": te, "type": "camera_flash", "sfx": "camera_shutter"})
            sfx_used.append(t)

        if near & {"worst", "mad", "stop", "angry", "nah", "no", "apple", "what", "sold", "crashed"}:
            events.append({"t": te, "type": "red"})
        elif near & {"yes", "yeah", "win", "go", "good", "lesson", "aura"}:
            events.append({"t": te, "type": "green"})
        elif sp >= 2.8:
            events.append({"t": te, "type": "flash"})

    if a.dizzy:
        events.append({"t": 0.0, "type": "dizzy", "dur": round(a.dur, 2)})
    for r in a.dizzy_range:
        ts, d = (float(v) for v in r.split(","))
        events.append({"t": ts, "type": "dizzy", "dur": d})

    events.sort(key=lambda e: e["t"])

    emoji = []
    if freeze_ev:
        near = {w for ts, w in words if freeze_ev["t"] - 2.0 <= ts <= freeze_ev["t"] + 1.5}
        pick = next((e for ws, e in EMOJI_RULES if near & ws), "💀" if freeze_ev["kind"] == "sad" else "😂")
        emoji.append({"t": freeze_ev["t"], "char": pick, "dur": min(1.8, freeze_ev["hold"])})

    if a.allow_emoji:
        for t, sp, _ in sorted(peaks):
            if len(emoji) >= 3:
                break
            if any(abs(t - e["t"]) < 5.0 for e in emoji):
                continue
            near = {w for ts, w in words if t - 1.5 <= ts <= t + 1.5}
            pick = next((e for ws, e in EMOJI_RULES if near & ws), None)
            if pick and sp >= 2.8:
                emoji.append({"t": round(max(0.0, t - 0.1), 2), "char": pick, "dur": 1.3})

    emoji.sort(key=lambda e: e["t"])
    res = {
        "intensity": a.intensity,
        "freeze": freeze_ev,
        "peaks": [{"t": round(t, 2), "x_normal": round(s, 1)} for t, s, _ in sorted(peaks)],
        "events": events,
        "arrows": arrows,
        "scene_labels": scene_labels,
        "emoji": emoji,
        "highlight_candidates": []
    }
    json.dump(res, open(a.out, "w"), ensure_ascii=False, indent=2)
    print(f"{a.out}: freeze={freeze_ev}, labels={len(scene_labels)}, typing={len(typing_times)}, sfx={len(sfx_used)}")


if __name__ == "__main__":
    main()
