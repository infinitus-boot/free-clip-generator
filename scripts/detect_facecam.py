#!/usr/bin/env python3
"""Automatically detect whether a video has a corner/edge webcam overlay.

usage:
  python detect_facecam.py --src work/window.mp4 --out work/facecam.json [--preview work/facecam_check.jpg]
"""
import argparse, json, subprocess, tempfile
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw


def probe(path):
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height,duration", "-of", "json", str(path)],
        capture_output=True, text=True, check=True
    )
    s = json.loads(r.stdout)["streams"][0]
    return int(s["width"]), int(s["height"]), float(s.get("duration") or 10.0)


def extract_frames(src, dur, n=5, width=640):
    frames = []
    with tempfile.TemporaryDirectory() as td:
        for i in range(n):
            t = max(0.2, dur * (i + 0.5) / n)
            p = Path(td) / f"f{i}.png"
            subprocess.run(
                ["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{t:.2f}", "-i", str(src),
                 "-frames:v", "1", "-vf", f"scale={width}:-2", str(p)],
                check=False
            )
            if p.exists():
                frames.append(np.asarray(Image.open(p).convert("RGB"), dtype=np.float32))
    return frames


def detect_box(frames):
    """Look for a persistent rectangular overlay anchored near a corner."""
    if len(frames) < 2:
        return None
    stack = np.stack(frames, axis=0)
    N, H, W, _ = stack.shape

    gray = 0.299 * stack[..., 0] + 0.587 * stack[..., 1] + 0.114 * stack[..., 2]
    dy = np.abs(np.diff(gray, axis=1, prepend=gray[:, :1, :]))
    dx = np.abs(np.diff(gray, axis=2, prepend=gray[:, :, :1]))
    pdy = np.percentile(dy, 25, axis=0)
    pdx = np.percentile(dx, 25, axis=0)

    best = None
    best_score = 0.0

    w_min, w_max = int(0.16 * W), int(0.44 * W)
    h_min, h_max = int(0.18 * H), int(0.52 * H)

    margins_x = [0, int(0.015 * W), int(0.03 * W)]
    margins_y = [0, int(0.015 * H), int(0.03 * H)]

    for corner in ("tl", "tr", "bl", "br"):
        for mx in margins_x:
            for my in margins_y:
                if corner in ("tl", "bl"):
                    xs = range(mx + w_min, min(W - 4, mx + w_max), 4)
                else:
                    xs = range(max(4, W - mx - w_max), W - mx - w_min, 4)

                if corner in ("tl", "tr"):
                    ys = range(my + h_min, min(H - 4, my + h_max), 4)
                else:
                    ys = range(max(4, H - my - h_max), H - my - h_min, 4)

                best_x, best_xe = None, 0.0
                for x in xs:
                    y0 = my if corner in ("tl", "tr") else max(0, H - my - h_max)
                    y1 = min(H, my + h_max) if corner in ("tl", "tr") else H - my
                    e = float(pdx[y0:y1, max(0, x - 1):min(W, x + 2)].max(axis=1).mean())
                    if e > best_xe:
                        best_xe, best_x = e, x

                best_y, best_ye = None, 0.0
                for y in ys:
                    x0 = mx if corner in ("tl", "bl") else max(0, W - mx - w_max)
                    x1 = min(W, mx + w_max) if corner in ("tl", "bl") else W - mx
                    e = float(pdy[max(0, y - 1):min(H, y + 2), x0:x1].max(axis=0).mean())
                    if e > best_ye:
                        best_ye, best_y = e, y

                if best_x is None or best_y is None:
                    continue

                if corner == "tl":
                    bx, by, bw, bh = mx, my, best_x - mx, best_y - my
                elif corner == "tr":
                    bx, by, bw, bh = best_x, my, (W - mx) - best_x, best_y - my
                elif corner == "bl":
                    bx, by, bw, bh = mx, best_y, best_x - mx, (H - my) - best_y
                else:
                    bx, by, bw, bh = best_x, best_y, (W - mx) - best_x, (H - my) - best_y

                if bw < w_min or bh < h_min:
                    continue
                aspect = bw / max(1, bh)
                if not (0.85 <= aspect <= 2.2):
                    continue

                if corner in ("tl", "tr"):
                    h_line = pdy[max(0, by + bh - 1):min(H, by + bh + 2), bx:bx + bw].max(axis=0)
                else:
                    h_line = pdy[max(0, by - 1):min(H, by + 2), bx:bx + bw].max(axis=0)

                if corner in ("tl", "bl"):
                    v_line = pdx[by:by + bh, max(0, bx + bw - 1):min(W, bx + bw + 2)].max(axis=1)
                else:
                    v_line = pdx[by:by + bh, max(0, bx - 1):min(W, bx + 2)].max(axis=1)

                h_cov = float((h_line > 10.0).mean())
                v_cov = float((v_line > 10.0).mean())
                edge_strength = min(float(h_line.mean()), float(v_line.mean()))

                face_boost = 0.0
                try:
                    import cv2
                    mid = stack[N // 2, by:by + bh, bx:bx + bw].astype(np.uint8)
                    g_crop = cv2.cvtColor(mid, cv2.COLOR_RGB2GRAY)
                    cas = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
                    faces = cas.detectMultiScale(g_crop, 1.15, 3, minSize=(20, 20))
                    if len(faces) > 0:
                        face_boost = 15.0
                except Exception:
                    pass

                score = edge_strength * (h_cov * v_cov) + face_boost
                if h_cov >= 0.65 and v_cov >= 0.65 and score > best_score:
                    best_score = score
                    best = (bx, by, bw, bh, W, H, round(score, 2), corner)

    return best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--preview", default="work/facecam_check.jpg")
    a = ap.parse_args()

    sw, sh, dur = probe(a.src)
    if sh >= sw:
        res = {"has_webcam": False, "reason": "source is already vertical", "source": [sw, sh]}
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        json.dump(res, open(a.out, "w"), indent=2)
        print(json.dumps(res))
        return

    frames = extract_frames(a.src, dur, n=5, width=640)
    det = detect_box(frames)

    has_cam = det is not None and det[6] >= 12.0
    res = {"has_webcam": bool(has_cam), "source": [sw, sh]}

    if has_cam:
        bx, by, bw, bh, W, H, score, corner = det
        sx, sy = sw / W, sh / H
        rx, ry = int(round(bx * sx)), int(round(by * sy))
        rw, rh = int(round(bw * sx)) // 2 * 2, int(round(bh * sy)) // 2 * 2
        split = 0.40 if (rw * rh) / (sw * sh) < 0.08 else 0.50
        res.update({
            "facecam": f"{rx},{ry},{rw},{rh}",
            "box": [rx, ry, rw, rh],
            "corner": corner,
            "split": split,
            "confidence": score
        })

    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    json.dump(res, open(a.out, "w"), indent=2)

    if frames:
        im = Image.fromarray(frames[len(frames) // 2].astype(np.uint8))
        d = ImageDraw.Draw(im)
        if has_cam:
            bx, by, bw, bh = det[:4]
            d.rectangle([bx, by, bx + bw, by + bh], outline=(0, 255, 80), width=4)
            d.text((bx + 6, by + 6), f"WEBCAM ({res['facecam']})", fill=(0, 255, 80))
        else:
            d.text((16, 16), "NO WEBCAM DETECTED -> FULL-FRAME 9:16", fill=(255, 220, 0))
        Path(a.preview).parent.mkdir(parents=True, exist_ok=True)
        im.save(a.preview, quality=85)

    print(json.dumps(res))


if __name__ == "__main__":
    main()

