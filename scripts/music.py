#!/usr/bin/env python3
"""Dialogue-first BGM engine: keeps speech crisp & dominant, muffles music vocals during talking."""
import argparse, hashlib, json, re, subprocess, wave
from pathlib import Path
import numpy as np

SR = 44100
EMOTIONAL_WORDS = {"mom", "dad", "mother", "father", "brother", "sister", "family", "proud", "love", "miss", "wish", "always", "cry", "tears", "thank"}
DRAMA_COMEDY_WORDS = {"sold", "quicksell", "ronaldo", "messi", "apologize", "sorry", "slap", "revenge", "mania", "wwe", "knuckles", "betray", "hug"}
HYPE_WORDS = {"bro", "chat", "what", "crazy", "insane", "bark", "scream", "fast", "run", "race", "lift", "cube", "win", "aura", "slipped"}


def decode_audio(path):
    raw = subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-i", str(path),
         "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"],
        capture_output=True, check=True
    ).stdout
    return np.frombuffer(raw, dtype=np.float32).reshape(-1, 2)


def write_wav(path, audio):
    pcm = np.clip(audio * 32767.0, -32768, 32767).astype(np.int16)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())


def crossfade_concat(chunks, cf_sec=0.18):
    if not chunks:
        return np.zeros((0, 2), dtype=np.float32)
    cf = int(cf_sec * SR)
    out = chunks[0].copy()
    for nxt in chunks[1:]:
        n = min(cf, len(out) // 3, len(nxt) // 3)
        if n > 16:
            fade_out = np.linspace(1.0, 0.0, n, dtype=np.float32)[:, None]
            fade_in = np.linspace(0.0, 1.0, n, dtype=np.float32)[:, None]
            out[-n:] = out[-n:] * fade_out + nxt[:n] * fade_in
            out = np.vstack([out, nxt[n:]])
        else:
            out = np.vstack([out, nxt])
    return out


def analyze_clip(clip_wav):
    raw = subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-i", str(clip_wav),
         "-ac", "1", "-ar", "8000", "-f", "f32le", "-"],
        capture_output=True, check=True
    ).stdout
    x = np.frombuffer(raw, dtype=np.float32)
    step = 4000
    n = len(x) // step
    if n < 2:
        return np.array([0.05]), None, False
    rms = np.sqrt(np.mean(x[:n * step].reshape(n, step) ** 2, axis=1)) + 1e-6
    med = float(np.median(rms))
    is_energetic = float(np.percentile(rms, 92) / max(med, 1e-4)) >= 2.2

    boom_t = None
    best_jump = 0.0
    for i in range(6, max(7, n - 4)):
        prev = float(np.mean(rms[max(0, i - 6):i]))
        after = float(np.mean(rms[i:min(n, i + 4)]))
        jump = after / max(prev, 1e-4)
        if after > 1.7 * med and jump > 2.0 and jump > best_jump:
            best_jump = jump
            boom_t = round(i * 0.5, 2)
    return rms, boom_t, is_energetic


def scan_words(cap_path):
    words = set()
    if cap_path and Path(cap_path).exists():
        for ev in json.load(open(cap_path, encoding="utf-8")).get("events", []):
            for sg in ev.get("segs", []) or []:
                w = re.sub(r"[^a-z]", "", (sg.get("utf8") or "").lower())
                if w:
                    words.add(w)
    return words


def choose_song(songs, mood, has_boom, is_energetic, words, dur, requested_id):
    available = {s["id"]: s for s in songs}
    if requested_id and requested_id != "auto" and requested_id in available:
        return available[requested_id]

    is_emotional = len(words & EMOTIONAL_WORDS) >= 2
    is_drama_comedy = len(words & DRAMA_COMEDY_WORDS) >= 2
    is_hype = is_energetic or has_boom or len(words & HYPE_WORDS) >= 3

    if mood == "auto":
        if is_drama_comedy and "hymn_for_the_weekend" in available:
            return available["hymn_for_the_weekend"]
        if is_emotional and "blue_yung_kai" in available:
            return available["blue_yung_kai"]
        if is_hype:
            pool = [s for s in songs if s["id"] in ("memphis_drift_phonk", "passo_bem_solto", "hymn_for_the_weekend")]
            if pool:
                idx = int(hashlib.md5(f"{dur:.2f}_{len(words)}".encode()).hexdigest(), 16) % len(pool)
                return pool[idx]
        mood = "chill"

    scored = []
    for s in songs:
        sc = 2.0 if mood in s.get("moods", []) else 0.0
        if mood in ("emotional", "wholesome", "family", "sad", "heartfelt") and s["id"] == "blue_yung_kai":
            sc += 3.0
        elif mood in ("betrayal", "comedy", "wwe", "revenge") and s["id"] == "hymn_for_the_weekend":
            sc += 3.0
        elif has_boom and s["id"] in ("memphis_drift_phonk", "passo_bem_solto"):
            sc += 1.5
        scored.append((sc, s))
    scored.sort(key=lambda x: -x[0])
    return scored[0][1]


def build_bgm(song_pcm, song_meta, dur, boom_t):
    total_samples = int(round(dur * SR))
    sl = lambda t0, t1: song_pcm[int(t0 * SR):int(t1 * SR)]

    chill_a, chill_b = song_meta["chill_loop"]
    drop_t = float(song_meta["drop_t"])
    build_start = float(song_meta.get("build_start", max(0.0, drop_t - 2.0)))
    g_a, g_b = song_meta["groove_loop"]

    muffle_ranges, drop_ranges = [], []

    if boom_t is not None and 2.5 < boom_t < dur - 2.0:
        lead = drop_t - build_start
        chill_target = max(0.0, boom_t - lead)
        pre_chunks = []

        if chill_target <= chill_b - chill_a:
            c_len = int(chill_target * SR)
            c0 = int(chill_a * SR)
            pre_chunks.append(song_pcm[c0:c0 + c_len])
        else:
            seg = sl(chill_a, chill_b)
            acc = 0
            need = int(chill_target * SR)
            while acc < need and len(seg) > 0:
                take = min(len(seg), need - acc)
                pre_chunks.append(seg[:take] if take < len(seg) else seg)
                acc += take

        pre_pcm = crossfade_concat(pre_chunks, cf_sec=0.15)
        build_pcm = sl(build_start, drop_t)
        intro_full = crossfade_concat([pre_pcm, build_pcm], cf_sec=0.10)

        rem_samples = max(0, total_samples - len(intro_full))
        post_chunks = [song_pcm[int(drop_t * SR):]]
        g_seg = sl(g_a, g_b)
        cur_len = len(post_chunks[0])
        while cur_len < rem_samples and len(g_seg) > 0:
            post_chunks.append(g_seg)
            cur_len += len(g_seg) - int(0.35 * SR)
        post_pcm = crossfade_concat(post_chunks, cf_sec=0.35)[:rem_samples]
        bgm = np.vstack([intro_full, post_pcm])[:total_samples]

        muffle_ranges.append([0.0, round(max(0.0, boom_t - 0.5), 2)])
        drop_ranges.append([round(boom_t, 2), round(dur, 2)])
    else:
        chunks = [song_pcm]
        g_seg = sl(g_a, g_b)
        cur_len = len(song_pcm)
        while cur_len < total_samples and len(g_seg) > 0:
            chunks.append(g_seg)
            cur_len += len(g_seg) - int(0.45 * SR)
        bgm = crossfade_concat(chunks, cf_sec=0.45)[:total_samples]

    if len(bgm) < total_samples:
        pad = np.zeros((total_samples - len(bgm), 2), dtype=np.float32)
        bgm = np.vstack([bgm, pad])

    fi = min(int(0.20 * SR), len(bgm) // 4)
    fo = min(int(0.40 * SR), len(bgm) // 4)
    if fi > 0:
        bgm[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)[:, None]
    if fo > 0:
        bgm[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)[:, None]

    return bgm, muffle_ranges, drop_ranges


def apply_speech_ducking(bgm, rms_05s, boom_t, dur, muffle_ranges):
    """Dialogue-first mix: keep BGM low (0.09-0.12) while voices talk, lift only on silent action."""
    n_samples = len(bgm)
    med = float(np.median(rms_05s))
    gain_05s = np.full(len(rms_05s), 0.11, dtype=np.float32)

    # Also build speech-active muffle windows so song vocals never clash with dialogue
    speech_muffles = []
    in_speech_start = None

    for i, r in enumerate(rms_05s):
        t = i * 0.5
        in_drop = boom_t is not None and t >= boom_t
        speaking = r > 0.35 * med
        if speaking:
            gain_05s[i] = 0.12 if in_drop else 0.09
            if in_speech_start is None:
                in_speech_start = round(t, 2)
        else:
            gain_05s[i] = 0.30 if in_drop else 0.20
            if in_speech_start is not None:
                if t - in_speech_start >= 0.5:
                    speech_muffles.append([in_speech_start, round(t, 2)])
                in_speech_start = None
    if in_speech_start is not None:
        speech_muffles.append([in_speech_start, round(dur, 2)])

    t_grid = np.linspace(0.0, dur, len(gain_05s), dtype=np.float32)
    s_grid = np.linspace(0.0, dur, n_samples, dtype=np.float32)
    env = np.interp(s_grid, t_grid, gain_05s).astype(np.float32)[:, None]

    merged_muffle = muffle_ranges if muffle_ranges else speech_muffles[:12]
    return bgm * env, merged_muffle


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clip-audio", required=True)
    ap.add_argument("--dur", type=float, required=True)
    ap.add_argument("--music-dir", required=True)
    ap.add_argument("--captions")
    ap.add_argument("--song", default="auto")
    ap.add_argument("--mood", default="auto")
    ap.add_argument("--boom-t", type=float, default=None)
    ap.add_argument("--out", default="work/bgm.wav")
    ap.add_argument("--plan", default="work/music_plan.json")
    a = ap.parse_args()

    mdir = Path(a.music_dir)
    manifest = json.load(open(mdir / "manifest.json", encoding="utf-8"))
    songs = manifest["songs"]

    rms_05s, auto_boom, is_energetic = analyze_clip(a.clip_audio)
    boom_t = a.boom_t if a.boom_t is not None else auto_boom
    words = scan_words(a.captions)
    chosen = choose_song(songs, a.mood, boom_t is not None, is_energetic, words, a.dur, a.song)

    song_path = mdir / chosen["file"]
    if not song_path.exists():
        avail_files = sorted(mdir.glob("*.mp3"))
        if not avail_files:
            raise SystemExit(f"No songs found in {mdir}")
        song_path = avail_files[0]

    song_pcm = decode_audio(song_path)
    bgm, muffle_ranges, drop_ranges = build_bgm(song_pcm, chosen, a.dur, boom_t)
    bgm, final_muffles = apply_speech_ducking(bgm, rms_05s, boom_t, a.dur, muffle_ranges)
    write_wav(a.out, bgm)

    plan = {
        "song_id": chosen["id"],
        "title": chosen["title"],
        "boom_t": boom_t,
        "muffle_ranges": final_muffles,
        "drop_ranges": drop_ranges,
        "dur": a.dur
    }
    Path(a.plan).parent.mkdir(parents=True, exist_ok=True)
    json.dump(plan, open(a.plan, "w"), indent=2)
    print(f"Music: {chosen['title']} ({song_path.name}) | boom_t={boom_t} -> {a.out}")


if __name__ == "__main__":
    main()
