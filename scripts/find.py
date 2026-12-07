#!/usr/bin/env python3
"""Option 6: find the moment the user typed.

usage: python find.py "<what the user typed>" --captions x.json3 [--audio file] [--top 3]

Understands three kinds of input:
  1. a timestamp   "1:23:45", "45:10", "at 2h5m"  -> used directly
  2. a quote       "just go rob a gas station"      -> matched against the transcript
  3. a description "he rages after losing the 1v4"  -> keyword overlap with the transcript
Prints up to --top hits as: [timestamp] score | text. No captions and no timestamp -> says so.
"""
import argparse, json, re
from collections import Counter

STOP = set("a an the and or but so to of in on at is it i you he she we they this that was were be been "
           "with for as from by my me his her our your do does did just then there here when part moment "
           "clip where what happens happen the".split())


def fmt(t):
    t = int(t); h, m, s = t // 3600, t % 3600 // 60, t % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def parse_ts(q):
    m = re.search(r"(?:(\d+)\s*h)?\s*(?:(\d+)\s*m)?\s*(?:(\d+)\s*s)?", q.lower())
    t = re.fullmatch(r"\s*(?:at\s*)?(\d{1,2}):(\d{2})(?::(\d{2}))?\s*", q.lower())
    if t:
        a, b, c = t.groups()
        return int(a) * 3600 + int(b) * 60 + int(c) if c else int(a) * 60 + int(b)
    if re.search(r"\d+\s*[hms]\b", q.lower()) and m and any(m.groups()):
        h, mi, s = (int(g or 0) for g in m.groups())
        return h * 3600 + mi * 60 + s
    return None


def toks(s):
    return [w for w in re.findall(r"[a-z0-9']+", s.lower()) if w not in STOP]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("query")
    ap.add_argument("--captions")
    ap.add_argument("--top", type=int, default=3)
    ap.add_argument("--window", type=float, default=12)
    a = ap.parse_args()

    ts = parse_ts(a.query)
    if ts is not None:
        print(f"TIMESTAMP [{fmt(ts)}] used directly")
        return
    if not a.captions:
        print("NO CAPTIONS: cannot search by words. Ask the user for a timestamp, "
              "or transcribe with faster-whisper first.")
        return

    data = json.load(open(a.captions, encoding="utf-8"))
    words = []
    for ev in data.get("events", []):
        base = ev.get("tStartMs", 0)
        for seg in ev.get("segs", []) or []:
            w = (seg.get("utf8") or "").strip()
            if w and w != "\n":
                words.append(((base + seg.get("tOffsetMs", 0)) / 1000.0, w))
    q = toks(a.query)
    if not q or not words:
        print("NO MATCH: query had no usable words or transcript is empty")
        return
    qset, qcount = set(q), Counter(q)
    hits, i = [], 0
    for i, (t, _) in enumerate(words):
        win = [w for ts_, w in words[i:i + 60] if ts_ - t <= a.window]
        wt = toks(" ".join(win))
        got = sum(1 for w in qset if w in wt)
        phrase = 1.0 if a.query.lower().strip(" .!?\"'") in " ".join(win).lower() else 0.0
        score = got / len(qset) + phrase
        if got >= max(1, round(0.5 * len(qset))):
            hits.append((score, t, " ".join(win)))
    hits.sort(key=lambda h: -h[0])
    picked = []
    for s, t, txt in hits:
        if all(abs(t - u) > 30 for _, u, _ in picked):
            picked.append((s, t, txt))
        if len(picked) >= a.top:
            break
    if not picked:
        print("NO MATCH: ask the user for one more detail (a quote, rough time, or what is on screen)")
        return
    for s, t, txt in picked:
        print(f"[{fmt(t)}] match {s:.2f} | {txt[:90]}")


if __name__ == "__main__":
    main()
