#!/usr/bin/env python3
"""Render crisp 9:16 short: DEAGZ CC/unsharp polish, zoompan, freeze, narrator+typing SFX, arrows, BGM & SFX."""
import argparse, json, shutil, subprocess, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

SKILL = Path(__file__).resolve().parent.parent
FPS = 30


def probe(path):
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height", "-of", "json", str(path)],
        capture_output=True, text=True
    )
    s = json.loads(r.stdout)["streams"][0]
    return int(s["width"]), int(s["height"])


def find_bold_font(px):
    for p in sorted((SKILL / "fonts").glob("*.[to]tf")):
        if "emoji" not in p.name.lower():
            try:
                return ImageFont.truetype(str(p), px)
            except Exception:
                pass
    return ImageFont.load_default()


def emoji_png(ch, dest, px):
    font = ImageFont.truetype(str(SKILL / "fonts" / "NotoColorEmoji.ttf"), 109)
    im = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((10, 10), ch, font=font, embedded_color=True)
    im = im.crop(im.getbbox()).resize((px, px), Image.LANCZOS)
    im.save(dest)


def arrow_png(dest, W, label=""):
    sz = int(0.22 * W)
    im = Image.new("RGBA", (sz * 2, sz), (0, 0, 0, 0))
    tx, ty = int(sz * 1.85), int(sz * 0.80)
    sx, sy = int(sz * 1.15), int(sz * 0.25)
    dx, dy = tx - sx, ty - sy
    L = max(1.0, (dx ** 2 + dy ** 2) ** 0.5)
    ux, uy = dx / L, dy / L
    px, py = -uy, ux

    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    head_base = (tx - ux * sz * 0.24, ty - uy * sz * 0.24)
    sd.line([(sx, sy), head_base], fill=(0, 0, 0, 220), width=max(10, int(W * 0.016)))
    p1 = (head_base[0] + px * sz * 0.16, head_base[1] + py * sz * 0.16)
    p2 = (head_base[0] - px * sz * 0.16, head_base[1] - py * sz * 0.16)
    sd.polygon([(tx, ty), p1, p2], fill=(0, 0, 0, 220))
    sh = sh.filter(ImageFilter.GaussianBlur(5))
    im = Image.alpha_composite(im, sh)

    d = ImageDraw.Draw(im)
    d.line([(sx, sy), head_base], fill=(255, 55, 55, 255), width=max(8, int(W * 0.012)))
    d.polygon([(tx, ty), p1, p2], fill=(255, 55, 55, 255), outline=(255, 255, 255, 255))

    if label:
        font = find_bold_font(max(24, int(W * 0.036)))
        bbox = d.textbbox((0, 0), label, font=font)
        tw = bbox[2] - bbox[0]
        lx = max(6, min(sx - tw // 2, im.width - tw - 10))
        ly = max(4, sy - (bbox[3] - bbox[1]) - 10)
        d.text((lx + 2, ly + 2), label, font=font, fill=(0, 0, 0, 220))
        d.text((lx, ly), label, font=font, fill=(80, 255, 110, 255))

    im.save(dest)
    return tx, ty


def label_png(dest, W, text):
    font = find_bold_font(max(28, int(W * 0.044)))
    im = Image.new("RGBA", (W, int(W * 0.14)), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    bbox = d.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    x, y = (W - tw) // 2, (im.height - th) // 2

    glow = Image.new("RGBA", im.size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.text((x, y), text, font=font, fill=(60, 255, 90, 200))
    glow = glow.filter(ImageFilter.GaussianBlur(7))
    im = Image.alpha_composite(im, glow)

    d = ImageDraw.Draw(im)
    d.text((x + 3, y + 3), text, font=font, fill=(0, 0, 0, 220))
    d.text((x, y), text, font=font, fill=(90, 255, 110, 255))
    im.save(dest)


def vignette_png(dest, W, H):
    yy, xx = np.mgrid[0:H, 0:W]
    r = np.sqrt(((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2) / 1.41
    a = (np.clip((r - 0.25) / 0.75, 0, 1) ** 1.5 * 0.80 * 255).astype("uint8")
    im = np.zeros((H, W, 4), dtype="uint8"); im[..., 3] = a
    Image.fromarray(im, "RGBA").save(dest)


def find_sfx(sfx_dir, name):
    for ext in (".mp3", ".wav", ".m4a", ".ogg"):
        p = Path(sfx_dir) / f"{name}{ext}"
        if p.exists():
            return p
    return None


def build(a, W, H, sw, sh, dur, fx, mplan, tmp):
    cover = lambda w, h, f: (
        f"scale={w}:{h}:force_original_aspect_ratio=increase,"
        f"crop={w}:{h}:x='(in_w-out_w)*{f}':y='(in_h-out_h)/2'"
    )
    ev = [e for e in fx.get("events", []) if e["t"] < dur]
    by = lambda tp: sorted(e["t"] for e in ev if e["type"] == tp)

    flashes = by("flash")
    cam_flashes = by("camera_flash")
    booms = by("boom")
    zooms = sorted(by("zoom") + booms)
    shakes = sorted(by("shake") + booms)
    reds = by("red")
    greens = by("green")
    dizzies = [(e["t"], float(e.get("dur", dur))) for e in ev if e["type"] == "dizzy"]
    if a.dizzy and not dizzies:
        dizzies = [(0.0, dur)]

    highs = [
        (float(e["t"]), min(float(e.get("hold", 2.0)), max(0.3, dur - float(e["t"]) - 0.05)), e.get("kind", "funny"))
        for e in ev if e["type"] == "highlight" and e["t"] < dur - 0.35
    ]

    inputs = ["-fflags", "+genpts", "-ss", str(a.start), "-t", str(dur), "-i", str(a.src)]
    n_in = 0
    chains = [f"[0:v]fps={FPS},setsar=1[f0]"]
    src = "f0"

    grades, pushes = [], []
    for idx, (t, hold, kind) in enumerate(highs):
        fr_png = tmp / f"freeze_{idx}.png"
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{a.start + t:.3f}",
             "-i", a.src, "-frames:v", "1", str(fr_png)],
            check=False
        )
        if fr_png.exists():
            n_in += 1
            inputs += ["-framerate", "1", "-loop", "1", "-i", str(fr_png)]
            chains.append(f"[{n_in}:v]scale={sw}:{sh},setsar=1[fr{idx}]")
            chains.append(f"[{src}][fr{idx}]overlay=0:0:shortest=1:enable='between(t,{t:.3f},{t + hold:.3f})'[fz{idx}]")
            src = f"fz{idx}"
            grades.append((t, hold, kind))
            pushes.append((t, hold))
            flashes.append(t)

    if (sw, sh) == (W, H):
        chains.append(f"[{src}]setsar=1[v0]")
        layout = "per-segment auto"
    elif a.facecam:
        fx_, fy_, fw, fh = (int(float(v)) for v in a.facecam.split(","))
        fx_, fy_ = max(0, fx_), max(0, fy_)
        fw, fh = min(fw, sw - fx_), min(fh, sh - fy_)
        ht = int(round(H * a.split / 2)) * 2
        hb = H - ht
        chains.append(f"[{src}]split=2[a][b]")
        chains.append(f"[a]crop={fw}:{fh}:{fx_}:{fy_},{cover(W, ht, 0.5)}[top]")
        chains.append(f"[b]{cover(W, hb, a.focus)}[bot]")
        chains.append(f"[top][bot]vstack=inputs=2,drawbox=x=0:y={ht - 2}:w={W}:h=4:color=white@0.85:t=fill[v0]")
        layout = f"split {ht}+{hb}"
    else:
        chains.append(f"[{src}]{cover(W, H, a.focus)}[v0]")
        layout = "full-frame"

    last = "v0"
    if not a.no_effects:
        T = f"((on-1)/{FPS})"
        z = f"(1.02+0.025*(0.5-0.5*cos(2*PI*{T}/8.0))"
        for te in zooms:
            z += f"+0.055*between({T},{te},{te + 0.30})*(1-({T}-{te})/0.30)"
        for te, hold in pushes:
            z += f"+0.08*between({T},{te},{te + hold})*({T}-{te})/{hold}"
        if dizzies:
            dz_en = "+".join(f"between({T},{t0},{t0 + d})" for t0, d in dizzies)
            z += f"+0.055*({dz_en})"
        z += ")"

        sh_en = "+".join(f"between({T},{te},{te + 0.22})" for te in shakes) or "0"
        sh_x = f"0.010*iw*sin({T}*65)*({sh_en})"
        sh_y = f"0.010*ih*cos({T}*78)*({sh_en})"
        sway_x, sway_y = "0", "0"
        if dizzies:
            dz_en = "+".join(f"between({T},{t0},{t0 + d})" for t0, d in dizzies)
            sway_x = f"0.015*iw*(sin({T}*3.8)+0.5*cos({T}*6.1))*({dz_en})"
            sway_y = f"0.015*ih*(cos({T}*3.3)+0.5*sin({T}*5.4))*({dz_en})"

        zx = f"max(0,min(iw-iw/zoom,(iw-iw/zoom)/2+{sh_x}+{sway_x}))"
        zy = f"max(0,min(ih-ih/zoom,(ih-ih/zoom)/2+{sh_y}+{sway_y}))"
        up_w, up_h = int(W * 1.25) // 2 * 2, int(H * 1.25) // 2 * 2
        polish = "" if a.no_polish else ",eq=contrast=1.06:saturation=1.10:brightness=0.01,unsharp=5:5:0.45:5:5:0.0"
        chains.append(
            f"[{last}]scale={up_w}:{up_h}:flags=bilinear,"
            f"zoompan=z='{z}':x='{zx}':y='{zy}':d=1:s={W}x{H}:fps={FPS},setsar=1{polish}[v1]"
        )
        last = "v1"

        fl = []
        box = lambda c, t0, t1: f"drawbox=x=0:y=0:w=iw:h=ih:color={c}:t=fill:enable='between(t,{t0:.3f},{t1:.3f})'"
        for te in flashes:
            fl += [box("white@0.70", te, te + 0.05), box("white@0.30", te + 0.05, te + 0.11)]
        for te in cam_flashes:
            fl += [box("white@0.88", te, te + 0.06), box("white@0.42", te + 0.06, te + 0.14)]
        for te in reds:
            fl += [box("red@0.32", te, te + 0.15), box("red@0.15", te + 0.15, te + 0.32)]
        for te in greens:
            fl += [box("green@0.28", te, te + 0.14), box("green@0.12", te + 0.14, te + 0.28)]
        for te, hold, kind in grades:
            t0, t1 = te, te + hold
            sat = 0.0 if kind == "sad" else 0.42
            fl.append(f"eq=saturation={sat}:contrast=1.12:brightness=-0.07:enable='between(t,{t0:.3f},{t1:.3f})'")
        if fl:
            chains.append(f"[{last}]" + ",".join(fl) + "[v2]")
            last = "v2"
    elif not a.no_polish:
        chains.append(f"[{last}]eq=contrast=1.06:saturation=1.10:brightness=0.01,unsharp=5:5:0.45:5:5:0.0[v1p]")
        last = "v1p"

    if grades and not a.no_effects:
        vp = tmp / "vignette.png"
        vignette_png(vp, W, H)
        n_in += 1
        inputs += ["-framerate", "1", "-loop", "1", "-i", str(vp)]
        en = "+".join(f"between(t,{te:.3f},{te + hold:.3f})" for te, hold, _ in grades)
        chains.append(f"[{last}][{n_in}:v]overlay=0:0:shortest=1:enable='{en}'[vv]")
        last = "vv"

    for idx, ar in enumerate(fx.get("arrows", []) if not a.no_effects else []):
        if ar["t"] >= dur:
            continue
        apng = tmp / f"arrow_{idx}.png"
        tx_off, ty_off = arrow_png(apng, W, ar.get("label", ""))
        n_in += 1
        te, ad = ar["t"], ar.get("dur", 2.0)
        inputs += ["-framerate", "1", "-loop", "1", "-i", str(apng)]
        ox = max(0, min(W - int(0.44 * W), int(ar["x"] * W) - tx_off))
        oy = max(0, min(H - int(0.22 * W), int(ar["y"] * H) - ty_off))
        chains.append(f"[{last}][{n_in}:v]overlay=x={ox}:y={oy}:shortest=1:enable='between(t,{te},{te + ad})'[var{idx}]")
        last = f"var{idx}"

    for idx, sl in enumerate(fx.get("scene_labels", []) if not a.no_effects else []):
        if sl["t"] >= dur or not sl.get("text"):
            continue
        lpng = tmp / f"label_{idx}.png"
        label_png(lpng, W, sl["text"])
        n_in += 1
        te, ld = sl["t"], sl.get("dur", 2.0)
        inputs += ["-framerate", "1", "-loop", "1", "-i", str(lpng)]
        chains.append(f"[{last}][{n_in}:v]overlay=x=0:y={int(H * 0.11)}:shortest=1:enable='between(t,{te},{te + ld})'[vlb{idx}]")
        last = f"vlb{idx}"

    emojis = [e for e in fx.get("emoji", []) if e["t"] < dur] if not a.no_effects else []
    esz = int(0.16 * W)
    for e in emojis:
        n_in += 1
        png = tmp / f"emoji{n_in}.png"
        emoji_png(e["char"], png, esz)
        te, ed = e["t"], e.get("dur", 1.3)
        inputs += ["-framerate", "1", "-loop", "1", "-i", str(png)]
        chains.append(f"[{last}][{n_in}:v]overlay=x='(W-w)/2':y='{int(H * 0.38)}-h/2':shortest=1:enable='between(t,{te},{te + ed})'[ve{n_in}]")
        last = f"ve{n_in}"

    if a.captions:
        shutil.copy(a.captions, tmp / "cap.ass")
        chains.append(f"[{last}]ass=cap.ass:fontsdir=fonts[vc]")
        last = "vc"
    chains.append(f"[{last}]format=yuv420p[vout]")

    a_labels = ["[v_main]"]
    chains.append("[0:a]aformat=sample_rates=44100:channel_layouts=stereo[v_main]")

    if a.bgm and Path(a.bgm).exists():
        n_in += 1
        inputs += ["-t", str(dur), "-i", str(Path(a.bgm).resolve())]
        m_chain = f"[{n_in}:a]aformat=sample_rates=44100:channel_layouts=stereo"
        muff = (mplan or {}).get("muffle_ranges", [])
        if muff:
            en = "+".join(f"between(t,{t0},{t1})" for t0, t1 in muff)
            m_chain += f",lowpass=f=1850:enable='{en}'"
        m_chain += "[a_bgm]"
        chains.append(m_chain)
        a_labels.append("[a_bgm]")

    if a.sfx_dir and Path(a.sfx_dir).exists():
        sfx_events = [e for e in ev if e.get("sfx")]
        for idx, se in enumerate(sfx_events):
            sp = find_sfx(a.sfx_dir, se["sfx"])
            if not sp:
                continue
            n_in += 1
            inputs += ["-i", str(sp.resolve())]
            ms = int(round(se["t"] * 1000))
            if se["sfx"] == "typing":
                # Trim 10s keyboard clip to crisp 1.4s narrator burst with smooth fade-out
                chains.append(
                    f"[{n_in}:a]aformat=sample_rates=44100:channel_layouts=stereo,"
                    f"atrim=0:1.4,asetpts=PTS-STARTPTS,afade=t=out:st=1.0:d=0.4,"
                    f"volume=0.42,adelay={ms}|{ms}[sfx{idx}]"
                )
            else:
                vol = "0.48" if se["sfx"] in ("riser", "alert_ping") else ("0.60" if se["sfx"] in ("boom", "wasted_boom") else "0.65")
                chains.append(
                    f"[{n_in}:a]aformat=sample_rates=44100:channel_layouts=stereo,"
                    f"volume={vol},adelay={ms}|{ms}[sfx{idx}]"
                )
            a_labels.append(f"[sfx{idx}]")

    if len(a_labels) == 1:
        chains.append("[v_main]loudnorm=I=-14:TP=-1.5:LRA=11[aout]")
    else:
        chains.append("".join(a_labels) + f"amix=inputs={len(a_labels)}:duration=first:dropout_transition=0:normalize=0,"
                      "loudnorm=I=-14:TP=-1.5:LRA=11[aout]")

    return inputs, chains, layout, len(grades)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--start", type=float, required=True)
    ap.add_argument("--dur", type=float, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--quality", choices=["1080", "720"], default="1080")
    ap.add_argument("--facecam")
    ap.add_argument("--split", type=float, default=0.5)
    ap.add_argument("--focus", type=float, default=0.5)
    ap.add_argument("--captions")
    ap.add_argument("--fx")
    ap.add_argument("--bgm")
    ap.add_argument("--music-plan")
    ap.add_argument("--sfx-dir")
    ap.add_argument("--dizzy", action="store_true")
    ap.add_argument("--no-effects", action="store_true")
    ap.add_argument("--no-polish", action="store_true")
    ap.add_argument("--preview", action="store_true")
    a = ap.parse_args()

    W, H = (1080, 1920) if a.quality == "1080" else (720, 1280)
    a.src = str(Path(a.src).resolve())
    out = Path(a.out).resolve()
    sw, sh = probe(a.src)
    dur = min(a.dur, 3.0) if a.preview else a.dur
    out.parent.mkdir(parents=True, exist_ok=True)

    fx = json.load(open(a.fx, encoding="utf-8")) if a.fx and not a.no_effects else {"events": [], "emoji": []}
    mplan = json.load(open(a.music_plan, encoding="utf-8")) if a.music_plan else {}

    tmp = out.parent / ".render_tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir()
    shutil.copytree(SKILL / "fonts", tmp / "fonts", ignore=shutil.ignore_patterns("NotoColorEmoji.ttf"))

    inputs, chains, layout, n_freezes = build(a, W, H, sw, sh, dur, fx, mplan, tmp)
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error", "-threads", "4", *inputs,
        "-filter_complex", ";".join(chains),
        "-map", "[vout]", "-map", "[aout]", "-r", str(FPS), "-t", str(dur),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-profile:v", "high",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
        "-max_muxing_queue_size", "2048", "-movflags", "+faststart", str(out)
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=tmp)
    shutil.rmtree(tmp, ignore_errors=True)
    if r.returncode != 0:
        sys.exit("ffmpeg failed:\n" + r.stderr[-1800:])

    ow, oh = probe(out)
    if (ow, oh) != (W, H) or oh <= ow or ow % 2 or oh % 2:
        sys.exit(f"FAILED CHECK: output is {ow}x{oh}, expected {W}x{H} (9:16 vertical).")
    print(f"OK {out}  {ow}x{oh} (9:16 vertical)  layout: {layout}  freeze:{n_freezes}")


if __name__ == "__main__":
    main()
