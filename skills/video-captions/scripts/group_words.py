#!/usr/bin/env python3
"""Turn an Amazon Transcribe JSON into caption phrases with word timings.

Usage:
  group_words.py transcript.json out.json [--srt out.srt]
      [--replace REGEX=TEXT ...] [--max-words 4] [--max-chars 24] [--gap 0.45]

--replace fixes misheard words: REGEX must match a whole word (case-insensitive);
trailing punctuation is kept. Example: --replace "neighbou?rs=nAIghbors"
"""
import argparse, json, re


def load_words(path):
    """Word list from Transcribe output; punctuation is attached to the previous word."""
    items = json.load(open(path))["results"]["items"]
    words = []
    for it in items:
        alt = it["alternatives"][0]["content"]
        if it["type"] == "punctuation":
            if words:
                words[-1]["text"] += alt
                words[-1]["punct"] = alt
            continue
        words.append({"text": alt, "start": float(it["start_time"]),
                      "end": float(it["end_time"]), "punct": ""})
    return words


def apply_replacements(words, reps):
    for w in words:
        for src, dst in reps:
            m = re.fullmatch(rf"({src})([^\w]*)", w["text"], re.I)
            if m:
                w["text"] = dst + m.group(2)
    return words


def group(words, max_words=4, max_chars=24, gap=0.45, hold=0.35):
    """Split words into phrases at sentence/comma breaks, pauses, or length limits."""
    phrases, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        nxt = words[i + 1] if i + 1 < len(words) else None
        chars = len(" ".join(x["text"] for x in cur))
        # Don't strand a lone sentence-final word on its own card.
        orphan = bool(nxt and nxt["punct"] in (".", "!", "?") and len(cur) < max_words + 1
                      and chars + 1 + len(nxt["text"]) <= max_chars + 8)
        brk = (nxt is None or (w["punct"] and w["punct"] in ".!?,")
               or (len(cur) >= max_words and not orphan)
               or (nxt and nxt["start"] - w["end"] > gap)
               or (nxt and chars + 1 + len(nxt["text"]) > max_chars and not orphan))
        if brk:
            phrases.append(cur)
            cur = []
    out = []
    for i, p in enumerate(phrases):
        end = p[-1]["end"] + hold
        if i + 1 < len(phrases):
            end = min(end, phrases[i + 1][0]["start"])
        out.append({"start": round(p[0]["start"], 3), "end": round(end, 3),
                    "words": [{"text": w["text"], "start": w["start"], "end": w["end"]} for w in p]})
    return out


def _ts(t):
    h, r = divmod(t, 3600); m, s = divmod(r, 60)
    return f"{int(h):02}:{int(m):02}:{s:06.3f}".replace(".", ",")


def write_srt(phrases, path):
    with open(path, "w") as f:
        for i, p in enumerate(phrases, 1):
            f.write(f"{i}\n{_ts(p['start'])} --> {_ts(p['end'])}\n"
                    f"{' '.join(w['text'] for w in p['words'])}\n\n")


def parse_replacements(items):
    reps = []
    for r in items:
        if "=" not in r:
            raise SystemExit(f"--replace needs REGEX=TEXT, got {r!r}")
        reps.append(tuple(r.split("=", 1)))
    return reps


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("transcript"); ap.add_argument("out")
    ap.add_argument("--srt"); ap.add_argument("--replace", action="append", default=[])
    ap.add_argument("--max-words", type=int, default=4)
    ap.add_argument("--max-chars", type=int, default=24)
    ap.add_argument("--gap", type=float, default=0.45)
    a = ap.parse_args()
    words = apply_replacements(load_words(a.transcript), parse_replacements(a.replace))
    phrases = group(words, a.max_words, a.max_chars, a.gap)
    json.dump({"phrases": phrases}, open(a.out, "w"), indent=1)
    if a.srt:
        write_srt(phrases, a.srt)
    for p in phrases:
        print(f"{p['start']:6.2f}-{p['end']:6.2f}  {' '.join(w['text'] for w in p['words'])}")


if __name__ == "__main__":
    main()
