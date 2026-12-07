#!/usr/bin/env python3
"""Flash-speed stream scanner (10x40s parallel probes with 18s timeout)."""
import argparse, glob, json, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import numpy as np

SR = 8000
REACT = {"no", "way", "bro", "what", "wait", "yo", "dude", "omg", "god", "bruh", "nah",
         "crazy", "insane", "scream", "screaming", "ahh", "ohh", "oh", "hell", "damn",
         "shit", "fuck", "go", "let's", "lets", "wtf", "stop", "run", "help", "dead"}


def fmt(t):
    t = int(t); h, m, s = t // 3600, t % 3600 // 60, t % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def rolling_median(arr, k=91):
    pad = np.pad(arr, (k // 2, k // 2), mode="edge")
    win = np.lib.stride_tricks.sliding_window_view(pad, k)
    out = np.empty(len(arr), dtype=np.float32)
    for i in range(0, len(arr), 10000):
        out[i:i + 10000] = np.median(win[i:i + 10000], axis=1)
    return out + 1e-6


def pick_best_audio_url(info):
    fmts = info.get("formats") or []
    audio_only = [
        f for f in fmts
        if f.get("url") and f.get("acodec") not in (None, "none") and f.get("vcodec") in (None, "none")
    ]
    if not audio_only:
        audio_only = [f for f in fmts if f.get("url") and f.get("acodec") not in (None, "none")]
    if not audio_only:
        return None
    audio_only.sort(key=lambda f: (0 if f.get("protocol") in ("https", "http") else 1, f.get("abr") or f.get("tbr") or 9999))
    return audio_only[0]["url"]


def find_captions_file(explicit):
    if explicit and Path(explicit).exists():
        return explicit
    for pat in ("work/captions*.json3", "captions*.json3"):
        hits = sorted(glob.glob(pat))
        if hits:
            return hits[0]
    return None


def rms_seconds(media, start=0.0, dur=None, allow_fail=False, timeout=18):
    cmd = ["ffmpeg", "-loglevel", "error"]
    if str(media).startswith("http"):
        cmd += ["-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "4"]
    if start:
        cmd += ["-ss", str(start)]
    if dur:
        cmd += ["-t", str(dur)]
    cmd += ["-i", str(media), "-vn", "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"]

    if dur is not None:
        try:
            r = subprocess.run(cmd, capture_output=True, timeout=timeout)
            raw = r.stdout
        except subprocess.TimeoutExpired:
            return None if allow_fail else sys.exit(f"ffmpeg timed out at {start}s")
        n = len(raw) // (SR * 2)
        if n < 5:
            return None if allow_fail else sys.exit("empty audio window")
        blk = np.frombuffer(raw[:n * SR * 2], dtype=np.int16).astype(np.float32).reshape(n, SR) / 32768.0
        return np.sqrt((blk * blk).mean(axis=1)) + 1e-6

    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    bps, out, buf, done, nxt = SR * 2, [], b"", 0, 1800
    while True:
        b = p.stdout.read(bps * 30)
        if not b:
            break
        buf += b
        n = len(buf) // bps
        if n:
            blk = np.frombuffer(buf[: n * bps], dtype=np.int16).astype(np.float32).reshape(n, SR) / 32768.0
            out.append(np.sqrt((blk * blk).mean(axis=1)))
            buf = buf[n * bps:]
            done += n
            if done >= nxt:
                print(f"  ... scanned {fmt(done)}", file=sys.stderr, flush=True)
                nxt += 1800
    p.wait()
    if not out:
        return None if allow_fail else sys.exit("could not decode audio from " + str(media))
    return np.concatenate(out) + 1e-6


def load_words(path):
    if not path:
        return []
    data = json.load(open(path, encoding="utf-8"))
    words = []
    for ev in data.get("events", []):
        base = ev.get("tStartMs", 0)
        for seg in ev.get("segs", []) or []:
            w = (seg.get("utf8") or "").strip()
            if w and w != "\n":
                words.append(((base + seg.get("tOffsetMs", 0)) / 1000.0, w))
    return words


def download_temp_audio(url, out_dir):
    out_tmpl = str(Path(out_dir) / "temp_audio.%(ext)s")
    for p in Path(out_dir).glob("temp_audio.*"):
        p.unlink(missing_ok=True)
    print("No heatmap/captions -> fast parallel worstaudio download (-N 16)...", file=sys.stderr, flush=True)
    subprocess.run(
        ["python", "-m", "yt_dlp", "-f", "worstaudio/bestaudio", "-N", "16",
         "--no-playlist", "-o", out_tmpl, url],
        check=True
    )
    files = sorted(Path(out_dir).glob("temp_audio.*"))
    if not files:
        sys.exit("failed to download temp audio")
    return str(files[0])


def main():
    t_start = time.time()
    ap = argparse.ArgumentParser()
    ap.add_argument("media", nargs="?")
    ap.add_argument("--info", help="yt-dlp info.json")
    ap.add_argument("--url", help="original video URL for fast -N 16 fallback")
    ap.add_argument("--captions")
    ap.add_argument("--n", type=int, default=5)
    ap.add_argument("--clip-len", type=float, default=40)
    ap.add_argument("--min-gap", type=float, default=60)
    ap.add_argument("--out", default="work/candidates.json")
    ap.add_argument("--expect-duration", type=float)
    ap.add_argument("--shortlist", type=int, default=10)
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--auto-shortlist-hours", type=float, default=0.20)
    a = ap.parse_args()

    info = json.load(open(a.info, encoding="utf-8")) if a.info and Path(a.info).exists() else {}
    dur_meta = a.expect_duration or info.get("duration")
    heatmap = info.get("heatmap") or []
    cap_path = find_captions_file(a.captions)
    media = a.media or pick_best_audio_url(info)
    words = load_words(cap_path)

    has_signals = bool(heatmap or words)
    use_short = bool(a.shortlist > 0 and has_signals and dur_meta and float(dur_meta) > a.auto_shortlist_hours * 3600)
    L = int(a.clip_len)
    temp_file = None

    if use_short:
        dur = float(dur_meta)
        sec = int(dur)
        skip = min(max(300.0, 0.10 * dur), 0.25 * dur)
        WL = 40

        heat = np.zeros(sec, dtype=np.float32)
        if heatmap:
            for h in heatmap:
                s0 = max(0, int(h.get("start_time", 0)))
                s1 = min(sec, int(np.ceil(h.get("end_time", s0 + 1))))
                heat[s0:s1] = np.maximum(heat[s0:s1], float(h.get("value", 0.0)))

        cnt = np.zeros(sec + 1, dtype=np.float32)
        rea = np.zeros(sec + 1, dtype=np.float32)
        lau = np.zeros(sec + 1, dtype=np.float32)
        for t0, w in words:
            i = int(t0)
            if 0 <= i < sec:
                lw = w.lower()
                if lw in ("[laughter]", "[applause]", "[cheering]"):
                    lau[i] += 1.0
                else:
                    cnt[i] += 1.0
                    if re.sub(r"[^a-z']", "", lw) in REACT:
                        rea[i] += 1.0

        cs = lambda v: np.concatenate([[0.0], np.cumsum(v)])
        H_cs, C_cs, R_cs, LA_cs = cs(heat), cs(cnt), cs(rea), cs(lau)
        starts = np.arange(int(skip), max(int(skip) + 1, sec - WL), 15)

        sig = np.zeros(len(starts), dtype=np.float32)
        if heatmap:
            sig += 4.5 * ((H_cs[starts + WL] - H_cs[starts]) / WL)
        if words:
            sig += ((C_cs[starts + WL] - C_cs[starts]) / WL - 2.0).clip(0, 3) \
                   + 0.5 * np.sqrt((R_cs[starts + WL] - R_cs[starts]).clip(0)) \
                   + 1.0 * (LA_cs[starts + WL] - LA_cs[starts])

        K = max(a.n * 2, a.shortlist)
        chosen = []
        edges = np.linspace(skip, max(skip + 1, dur - WL), a.n + 1)
        for p in range(a.n):
            mask = (starts >= edges[p]) & (starts < edges[p + 1])
            p_idx = np.where(mask)[0]
            if len(p_idx):
                p_idx = p_idx[np.argsort(-sig[p_idx])]
                for idx in p_idx:
                    if sig[idx] <= 0:
                        break
                    s0 = int(starts[idx])
                    if all(abs(s0 - c) >= max(60, a.min_gap) for c in chosen):
                        chosen.append(s0)
                        if sum(1 for c in chosen if edges[p] <= c < edges[p + 1]) >= max(2, K // a.n):
                            break
        for idx in np.argsort(-sig):
            if len(chosen) >= K or sig[idx] <= 0:
                break
            s0 = int(starts[idx])
            if all(abs(s0 - c) >= max(60, a.min_gap) for c in chosen):
                chosen.append(s0)

        if not chosen:
            use_short = False

    if use_short:
        if not media:
            sys.exit("need media audio URL or file")
        rms = np.full(sec, 1e-6, dtype=np.float32)
        fetched = np.zeros(sec, dtype=bool)
        print(f"FLASH SHORTLIST: probing {len(chosen)} windows x {WL}s ({a.workers} threads, 18s timeout)...",
              file=sys.stderr, flush=True)

        def probe_win(s0):
            return s0, rms_seconds(media, s0, WL + 5, allow_fail=True, timeout=18)

        with ThreadPoolExecutor(max_workers=a.workers) as ex:
            futs = [ex.submit(probe_win, s0) for s0 in chosen]
            for fut in as_completed(futs):
                f0, r = fut.result()
                if r is not None:
                    n = min(len(r), sec - f0)
                    rms[f0:f0 + n] = r[:n]
                    fetched[f0:f0 + n] = True

        if not fetched.any():
            sys.exit("parallel probes timed out/failed; run with --shortlist 0 --url <url> for local -N 16 download")
        base_g = float(np.median(rms[fetched])) + 1e-6
        spike = np.where(fetched, rms / base_g, 0.0)
        mode = f"flash shortlist ({len(chosen)} windows, {time.time() - t_start:.1f}s)"
    else:
        cache = Path(a.out).with_suffix(".energy.npy")
        if cache.exists() and (not dur_meta or abs(len(np.load(cache)) - float(dur_meta)) <= 0.02 * float(dur_meta)):
            rms = np.load(cache)
            print(f"(using cached loudness {cache})")
        else:
            if a.url and (not media or str(media).startswith("http")):
                temp_file = download_temp_audio(a.url, Path(a.out).parent)
                media = temp_file
            elif not media:
                sys.exit("need media file/URL or --url")
            rms = rms_seconds(media, timeout=None)
            Path(a.out).parent.mkdir(parents=True, exist_ok=True)
            np.save(cache, rms)
            if temp_file:
                Path(temp_file).unlink(missing_ok=True)
        sec = len(rms); dur = float(sec)
        if dur_meta and dur < 0.98 * float(dur_meta):
            sys.exit(f"INCOMPLETE AUDIO: got {fmt(dur)} vs {fmt(dur_meta)}")
        if sec < 20:
            sys.exit("audio shorter than 20 s")
        base = rolling_median(rms, 91)
        spike = rms / base
        fetched = np.ones(sec, dtype=bool)
        skip = min(max(300.0, 0.10 * dur), 0.25 * dur)
        heat = np.zeros(sec, dtype=np.float32)
        if heatmap:
            for h in heatmap:
                s0 = max(0, int(h.get("start_time", 0)))
                s1 = min(sec, int(np.ceil(h.get("end_time", s0 + 1))))
                heat[s0:s1] = np.maximum(heat[s0:s1], float(h.get("value", 0.0)))
        mode = f"fast local scan ({time.time() - t_start:.1f}s)"

    wps = np.zeros(sec, dtype=np.float32)
    react = np.zeros(sec, dtype=np.float32)
    for t0, w in words:
        i = int(t0)
        if 0 <= i < sec:
            wps[i] += 1.0
            if re.sub(r"[^a-z']", "", w.lower()) in REACT:
                react[i] += 1.0

    scores = np.full(sec, -1.0, dtype=np.float32)
    n_win = max(0, sec - L)
    if n_win > 0:
        cs = lambda v: np.concatenate([[0.0], np.cumsum(v)])
        F_cs = cs(fetched.astype(np.int32))
        W_cs = cs(wps)
        R_cs = cs(react)
        Q_cs = cs((rms < 0.004).astype(np.float32))
        H_cs = cs(heat if len(heat) == sec else np.zeros(sec, dtype=np.float32))

        sw = np.lib.stride_tricks.sliding_window_view(spike, L)
        for i in range(0, n_win, 5000):
            j = min(n_win, i + 5000)
            idx = np.arange(i, j)
            ok = (F_cs[idx + L] - F_cs[idx]) == L
            if not ok.any():
                continue
            chunk = sw[i:j][ok]
            ok_idx = idx[ok]
            top8 = np.partition(chunk, -min(8, L), axis=1)[:, -min(8, L):].mean(axis=1)
            mx = chunk.max(axis=1)
            sc = 0.6 * top8 + 0.4 * mx
            sc += 0.25 * np.clip((W_cs[ok_idx + L] - W_cs[ok_idx]) / L - 2.0, 0.0, 3.0)
            sc += 0.15 * np.sqrt((R_cs[ok_idx + L] - R_cs[ok_idx]).clip(0.0))
            if heatmap:
                sc += 1.2 * ((H_cs[ok_idx + L] - H_cs[ok_idx]) / L)
            quiet = (Q_cs[ok_idx + L] - Q_cs[ok_idx]) / L
            scores[ok_idx] = sc * (1.0 - 0.8 * quiet)

    valid = scores >= 0
    if not valid.any():
        sys.exit("no valid windows found")

    best = float(scores[valid].max())
    bar = max(1.6, 0.55 * best)

    def best_in(lo, hi, taken):
        lo_i, hi_i = max(0, int(lo)), min(sec, int(hi))
        if hi_i <= lo_i:
            return None
        sub = scores[lo_i:hi_i]
        cand = np.where((sub >= bar))[0] + lo_i
        if not len(cand):
            return None
        cand = cand[np.argsort(-scores[cand])]
        for t in cand:
            t = int(t)
            if all(abs(t - u) >= a.min_gap for u in taken):
                return t
        return None

    picks = []
    edges = np.linspace(skip, max(skip + 1, dur - L), a.n + 1)
    for p in range(a.n):
        t = best_in(edges[p], edges[p + 1], [c[0] for c in picks])
        if t is not None:
            picks.append((t, p))

    rest = np.where((np.arange(sec) >= int(skip)) & valid & (scores >= bar))[0]
    rest = rest[np.argsort(-scores[rest])]
    for t in rest:
        if len(picks) >= a.n:
            break
        t = int(t)
        if all(abs(t - c[0]) >= a.min_gap for c in picks):
            picks.append((t, int((t - skip) / max(1.0, (dur - L - skip)) * a.n)))

    it = np.where((np.arange(sec) < int(skip)) & valid & (scores >= bar))[0]
    intro_note = None
    if len(it):
        t = int(it[np.argmax(scores[it])])
        non_intro_best = max([float(scores[c[0]]) for c in picks], default=0.0)
        if float(scores[t]) >= 1.5 * non_intro_best and len(picks) < a.n + 1:
            picks.append((t, -1))
            intro_note = "intro moment kept (clearly the best in the video)"

    picks.sort(key=lambda c: -scores[c[0]])
    picks = picks[: a.n]
    out = []
    for i, (t, part) in enumerate(picks, 1):
        sc0 = float(scores[t])
        pk = t + int(np.argmax(spike[t:min(sec, t + L)]))
        t = int(max(0, min(sec - L, pk - 0.35 * L)))
        e = min(sec, t + L)
        qwords = [w for ts, w in words if t <= ts < e][:14]
        out.append({
            "id": i, "start": float(t), "end": float(e), "peak": float(pk),
            "start_hms": fmt(t), "score": round(sc0, 2), "part": part,
            "reason": f"loudness {spike[t:e].max():.1f}x above normal around {fmt(pk)}"
                      + (f", {wps[t:e].mean():.1f} words/s" if words else "")
                      + (f", replay heat {heat[t:e].max():.2f}" if heatmap else ""),
            "quote": " ".join(qwords),
        })

    res = {"duration": dur, "mode": mode, "elapsed_sec": round(time.time() - t_start, 2),
           "scanned": [0.0, dur], "skipped_intro_until": skip,
           "parts": a.n, "min_gap": a.min_gap, "note": intro_note, "candidates": out}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    json.dump(res, open(a.out, "w"), indent=2)

    print(f"SCANNED 0:00 -> {fmt(dur)} (whole video) in {res['elapsed_sec']}s by {mode}. Intro skipped until {fmt(skip)}.")
    for c in out:
        print(f"{c['id']}. [{c['start_hms']}] score {c['score']} | {c['reason']} | {c['quote'][:70]}")


if __name__ == "__main__":
    main()
