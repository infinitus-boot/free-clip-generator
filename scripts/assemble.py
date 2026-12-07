#!/usr/bin/env python3
"""Per-segment assembler: auto webcam split, duo_split, smart-track/wide-fit (never blind center-crop), + slow-mo."""
import argparse, glob, json, subprocess, sys, tempfile
from pathlib import Path
import numpy as np

from detect_facecam import detect_box, extract_frames, probe


def pick_media_urls(info, quality="1080"):
    max_h = 1080 if str(quality) == "1080" else 720
    fmts = info.get("formats") or []
    vids = [f for f in fmts if f.get("url") and f.get("vcodec") not in (None, "none") and (f.get("height") or 0) <= max_h]
    vids.sort(key=lambda f: (-(f.get("height") or 0), 0 if f.get("protocol") in ("https", "http") else 1, -(f.get("tbr") or 0)))
    auds = [f for f in fmts if f.get("url") and f.get("acodec") not in (None, "none") and f.get("vcodec") in (None, "none")]
    auds.sort(key=lambda f: (0 if f.get("protocol") in ("https", "http") else 1, -(f.get("abr") or f.get("tbr") or 0)))

    if vids and vids[0].get("acodec") not in (None, "none"):
        return vids[0]["url"], None
    if vids and auds:
        return vids[0]["url"], auds[0]["url"]
    if vids:
        return vids[0]["url"], None
    sys.exit("no suitable video format found in info.json")


def find_captions(explicit):
    if explicit and Path(explicit).exists():
        return explicit
    for pat in ("work/captions*.json3", "captions*.json3"):
        hits = sorted(glob.glob(pat))
        if hits:
            return hits[0]
    return None


def slice_captions(cap_path, segments, out_path):
    events = json.load(open(cap_path, encoding="utf-8")).get("events", [])
    new_events = []
    cur_offset = 0.0
    for seg in segments:
        s0, dur = float(seg["start"]), float(seg["dur"])
        spd = max(0.5, min(2.0, float(seg.get("speed", 1.0))))
        out_dur = dur / spd
        s1 = s0 + dur
        words = []
        for ev in events:
            base = ev.get("tStartMs", 0)
            for sg in ev.get("segs", []) or []:
                w = (sg.get("utf8") or "")
                if not w or w == "\n":
                    continue
                ts = (base + sg.get("tOffsetMs", 0)) / 1000.0
                if s0 <= ts < s1:
                    local_t = (ts - s0) / spd + cur_offset
                    words.append((int(round(local_t * 1000)), w))
        if words:
            t_start = words[0][0]
            segs_out = [{"utf8": w, "tOffsetMs": max(0, t_ms - t_start)} for t_ms, w in words]
            new_events.append({"tStartMs": t_start, "dDurationMs": int(out_dur * 1000), "segs": segs_out})
        cur_offset += out_dur
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    json.dump({"events": new_events}, open(out_path, "w"), ensure_ascii=False)


def analyze_subject_tracking(raw_seg, dur):
    """Detect faces/motion across 16:9 segment: choose wide_fit if 2+ distant subjects, else smooth pan points."""
    n_samples = min(8, max(3, int(round(dur / 2.5))))
    frames = extract_frames(raw_seg, dur, n=n_samples, width=480)
    if not frames:
        return "track", [(0.0, 0.5)]

    H, W, _ = frames[0].shape
    has_cv2 = False
    try:
        import cv2
        cas = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        has_cv2 = True
    except Exception:
        pass

    pts = []
    wide_votes = 0

    for i, fr in enumerate(frames):
        t = dur * (i + 0.5) / len(frames)
        cx = None
        if has_cv2:
            g = cv2.cvtColor(fr.astype(np.uint8), cv2.COLOR_RGB2GRAY)
            faces = cas.detectMultiScale(g, 1.12, 3, minSize=(24, 24))
            if len(faces) >= 2:
                xs = sorted((x + w * 0.5) / W for (x, y, w, h) in faces)
                if xs[-1] - xs[0] > 0.34:
                    wide_votes += 1
                big = max(faces, key=lambda b: b[2] * b[3])
                cx = (big[0] + big[2] * 0.5) / W
            elif len(faces) == 1:
                x, y, w, h = faces[0]
                cx = (x + w * 0.5) / W

        if cx is None:
            if i > 0:
                diff = np.abs(fr[:int(H * 0.8)] - frames[i - 1][:int(H * 0.8)]).mean(axis=(0, 2))
            else:
                diff = np.abs(np.diff(fr[:int(H * 0.8)], axis=1, prepend=fr[:int(H * 0.8), :1])).mean(axis=(0, 2))
            left_e = float(diff[:int(W * 0.35)].mean())
            right_e = float(diff[int(W * 0.65):].mean())
            mid_e = float(diff[int(W * 0.35):int(W * 0.65)].mean())
            if left_e > 1.3 * mid_e and right_e > 1.3 * mid_e and min(left_e, right_e) > 5.0:
                wide_votes += 1
            weights = np.maximum(0.0, diff - np.percentile(diff, 45))
            if weights.sum() > 1e-3:
                cx = float((np.arange(W) * weights).sum() / weights.sum() / W)
            else:
                cx = 0.5

        focus = max(0.0, min(1.0, (cx - 0.16) / 0.68))
        pts.append((round(t, 2), round(focus, 3)))

    if wide_votes >= max(2, len(frames) // 3):
        return "wide_fit", pts

    smoothed = []
    for i, (t, f) in enumerate(pts):
        lo, hi = max(0, i - 1), min(len(pts), i + 2)
        avg_f = sum(pts[k][1] for k in range(lo, hi)) / (hi - lo)
        smoothed.append((t, round(avg_f, 3)))
    return "track", smoothed


def build_pan_expr(pts):
    if len(pts) <= 1:
        return f"{pts[0][1]:.3f}"
    expr = f"{pts[-1][1]:.3f}"
    for i in range(len(pts) - 2, -1, -1):
        t0, f0 = pts[i]
        t1, f1 = pts[i + 1]
        dt = max(0.05, t1 - t0)
        seg_ex = f"({f0:.3f}+({f1 - f0:.3f})*(t-{t0:.2f})/{dt:.2f})"
        expr = f"if(lt(t,{t0:.2f}),{f0:.3f},if(lt(t,{t1:.2f}),{seg_ex},{expr}))"
    return f"clip({expr},0,1)"


def layout_filter(seg, sw, sh, W, H, raw_seg):
    cover = lambda w, h, f: (
        f"scale={w}:{h}:force_original_aspect_ratio=increase,"
        f"crop={w}:{h}:x='(in_w-out_w)*{f}':y='(in_h-out_h)/2'"
    )
    spd = max(0.5, min(2.0, float(seg.get("speed", 1.0))))
    spd_v = f",setpts=PTS/{spd:.3f}" if abs(spd - 1.0) > 0.02 else ""

    if sh >= sw:
        return f"[0:v]fps=30,{cover(W, H, float(seg.get('focus', 0.5)))}{spd_v},setsar=1[v]", f"vertical-source@{spd}x"

    mode = seg.get("layout", "auto")
    facecam = seg.get("facecam")
    split_r = float(seg.get("split", 0.5))

    if mode == "duo_split":
        lw = int(sw * float(seg.get("duo_divider", 0.5))) // 2 * 2
        rw = (sw - lw) // 2 * 2
        ht = int(round(H / 4)) * 2
        hb = H - ht
        fc = (
            f"[0:v]fps=30,split=2[a][b];"
            f"[a]crop={lw}:{sh}:0:0,{cover(W, ht, 0.5)}[top];"
            f"[b]crop={rw}:{sh}:{lw}:0,{cover(W, hb, 0.5)}[bot];"
            f"[top][bot]vstack=inputs=2,drawbox=x=0:y={ht - 2}:w={W}:h=4:color=white@0.85:t=fill{spd_v},setsar=1[v]"
        )
        return fc, f"duo-split {ht}+{hb}"

    if mode not in ("full", "wide_fit") and not facecam:
        frames = extract_frames(raw_seg, float(seg["dur"]), n=3, width=640)
        det = detect_box(frames)
        if det is not None and det[6] >= 12.0:
            bx, by, bw, bh, fW, fH, _, _ = det
            sx, sy = sw / fW, sh / fH
            rx, ry = int(round(bx * sx)), int(round(by * sy))
            rw, rh = int(round(bw * sx)) // 2 * 2, int(round(bh * sy)) // 2 * 2
            facecam = f"{rx},{ry},{rw},{rh}"
            split_r = 0.42 if (rw * rh) / (sw * sh) < 0.08 else 0.50

    if facecam and mode not in ("full", "wide_fit"):
        fx_, fy_, fw, fh = (int(float(v)) for v in str(facecam).split(","))
        fx_, fy_ = max(0, fx_), max(0, fy_)
        fw, fh = min(fw, sw - fx_), min(fh, sh - fy_)
        ht = int(round(H * split_r / 2)) * 2
        hb = H - ht
        focus = float(seg.get("focus", 0.5))
        fc = (
            f"[0:v]fps=30,split=2[a][b];"
            f"[a]crop={fw}:{fh}:{fx_}:{fy_},{cover(W, ht, 0.5)}[top];"
            f"[b]{cover(W, hb, focus)}[bot];"
            f"[top][bot]vstack=inputs=2,drawbox=x=0:y={ht - 2}:w={W}:h=4:color=white@0.85:t=fill{spd_v},setsar=1[v]"
        )
        return fc, f"split {ht}+{hb}@{spd}x"

    # No webcam -> smart face-tracking pan OR wide_fit (never blind static center-crop!)
    if mode == "wide_fit":
        track_mode, pts = "wide_fit", []
    elif "focus" in seg:
        track_mode, pts = "track", [(0.0, float(seg["focus"]))]
    else:
        track_mode, pts = analyze_subject_tracking(raw_seg, float(seg["dur"]))

    if track_mode == "wide_fit":
        fc = (
            f"[0:v]fps=30,split=2[bg][fg];"
            f"[bg]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=22:2,eq=brightness=-0.12[bgb];"
            f"[fg]scale={W}:-2:force_original_aspect_ratio=decrease[fgb];"
            f"[bgb][fgb]overlay=(W-w)/2:(H-h)/2{spd_v},setsar=1[v]"
        )
        return fc, f"wide-fit@{spd}x"

    pan_ex = build_pan_expr(pts)
    fc = (
        f"[0:v]fps=30,scale={W}:{H}:force_original_aspect_ratio=increase,"
        f"crop={W}:{H}:x='(in_w-{W})*({pan_ex})':y='(in_h-{H})/2'{spd_v},setsar=1[v]"
    )
    return fc, f"smart-track ({len(pts)} pts)@{spd}x"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--segments", required=True)
    ap.add_argument("--info")
    ap.add_argument("--src", help="optional local source video")
    ap.add_argument("--captions")
    ap.add_argument("--quality", default="1080")
    ap.add_argument("--out", default="work/window.mp4")
    ap.add_argument("--cuts-out", default="work/cuts.json")
    ap.add_argument("--cap-out", default="work/captions.json3")
    a = ap.parse_args()

    segs = json.load(open(a.segments, encoding="utf-8"))
    if not segs:
        sys.exit("segments.json is empty")

    W, H = (1080, 1920) if str(a.quality) == "1080" else (720, 1280)
    if a.src and Path(a.src).exists():
        v_url, a_url = str(Path(a.src).resolve()), None
    else:
        info = json.load(open(a.info, encoding="utf-8"))
        v_url, a_url = pick_media_urls(info, a.quality)

    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    cuts = []
    cur_t = 0.0

    with tempfile.TemporaryDirectory() as td:
        fmt_files = []
        for i, seg in enumerate(segs):
            s0, dur = float(seg["start"]), float(seg["dur"])
            spd = max(0.5, min(2.0, float(seg.get("speed", 1.0))))
            out_dur = dur / spd
            raw_seg = Path(td) / f"raw_{i:02d}.mp4"
            fmt_seg = Path(td) / f"fmt_{i:02d}.mp4"

            cmd = ["ffmpeg", "-y", "-loglevel", "error", "-fflags", "+genpts"]
            if str(v_url).startswith("http"):
                cmd += ["-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "5"]
            cmd += ["-ss", f"{s0:.3f}", "-t", f"{dur:.3f}", "-i", v_url]

            if a_url:
                if str(a_url).startswith("http"):
                    cmd += ["-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "5"]
                cmd += ["-ss", f"{s0:.3f}", "-t", f"{dur:.3f}", "-i", a_url, "-map", "0:v:0", "-map", "1:a:0"]
            else:
                cmd += ["-map", "0:v:0", "-map", "0:a:0?"]

            cmd += [
                "-vf", "fps=30,scale=trunc(iw/2)*2:trunc(ih/2)*2,setsar=1",
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "18", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-ar", "44100", "-ac", "2", "-b:a", "192k", str(raw_seg)
            ]
            subprocess.run(cmd, check=True)

            sw, sh, _ = probe(raw_seg)
            fc, lay_name = layout_filter(seg, sw, sh, W, H, raw_seg)
            af = f"aresample=async=1:first_pts=0,atempo={spd:.3f}" if abs(spd - 1.0) > 0.02 else "aresample=async=1:first_pts=0"
            subprocess.run(
                ["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw_seg),
                 "-filter_complex", fc, "-map", "[v]", "-map", "0:a?",
                 "-af", af, "-t", f"{out_dur:.3f}",
                 "-c:v", "libx264", "-preset", "ultrafast", "-crf", "16", "-pix_fmt", "yuv420p",
                 "-c:a", "aac", "-ar", "44100", "-ac", "2", "-b:a", "192k", str(fmt_seg)],
                check=True
            )
            fmt_files.append(fmt_seg)
            print(f"  segment {i + 1}/{len(segs)}: {s0:.1f}s+{dur:.1f}s -> {lay_name}")

            lbl = (seg.get("label") or "").strip()
            trans = seg.get("transition") or ("camera_flash" if i > 0 else None)
            if i > 0 or lbl:
                cuts.append({"t": round(cur_t, 2), "dur": round(min(2.2, out_dur), 2), "label": lbl, "transition": trans})
            cur_t += out_dur

        if len(fmt_files) == 1:
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(fmt_files[0]), "-c", "copy", str(a.out)], check=True)
        else:
            ins = []
            for f in fmt_files:
                ins += ["-i", str(f)]
            streams = "".join(f"[{k}:v][{k}:a]" for k in range(len(fmt_files)))
            subprocess.run(
                ["ffmpeg", "-y", "-loglevel", "error", *ins,
                 "-filter_complex", f"{streams}concat=n={len(fmt_files)}:v=1:a=1[vout][aout]",
                 "-map", "[vout]", "-map", "[aout]",
                 "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p",
                 "-c:a", "aac", "-ar", "44100", "-ac", "2", "-b:a", "192k", "-movflags", "+faststart", str(a.out)],
                check=True
            )

    json.dump({"total_dur": round(cur_t, 2), "cuts": cuts, "pre_formatted": True}, open(a.cuts_out, "w"), indent=2)
    cap_src = find_captions(a.captions)
    if cap_src:
        slice_captions(cap_src, segs, a.cap_out)
        print(f"Assembled {len(segs)} segments ({cur_t:.1f}s) -> {a.out} | sliced captions -> {a.cap_out}")
    else:
        print(f"Assembled {len(segs)} segments ({cur_t:.1f}s) -> {a.out}")


if __name__ == "__main__":
    main()
