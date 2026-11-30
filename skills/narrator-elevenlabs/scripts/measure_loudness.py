#!/usr/bin/env python3
"""Measure each catalog voice's loudness and store a per-voice gain.

Voices on ElevenLabs come out at noticeably different levels, so a session
that draws a soft voice sounds quieter than one that draws a loud voice.
This script evens that out:

1. Generates the same short, neutral sample (no audio tags) for each voice in
   voices.yaml, with the model and voice settings from config.yaml.
2. Measures its integrated loudness in LUFS (ITU-R BS.1770 / EBU R128, via
   ffmpeg's ebur128 filter), which weights frequencies the way hearing does
   and ignores pauses, unlike a plain peak or RMS level.
3. Stores ``loudness`` (LUFS), ``peak`` (true peak, dBTP) and ``gain_db``
   (target minus loudness) on each voice in voices.yaml. Soft voices get
   boosted and loud ones cut, toward one shared target: by default the
   median loudness of all measured voices, so the overall level stays about
   where it was. A boost never exceeds --max-boost or pushes a sample's true
   peak above -1 dBTP. Every measured voice's gain is recomputed on each run,
   so adding voices or changing --target keeps them all consistent. Your
   own voices (see voices.py add) are measured too, against the same target.

speak.py and orchestrate_open.py then apply each voice's gain_db at
playback. Voices without one play at their natural level.

Samples are cached (one MP3 per model and voice), so re-running, for example
with a different --target, doesn't spend credits again. Only voices without a
measurement are generated unless you pass --remeasure.

Usage:
    .venv/bin/python3 scripts/measure_loudness.py              # new voices only
    .venv/bin/python3 scripts/measure_loudness.py --dry-run    # show, don't write
    .venv/bin/python3 scripts/measure_loudness.py --only giles samara
    .venv/bin/python3 scripts/measure_loudness.py --target -24      # fixed LUFS target

Requires ffmpeg on PATH and ELEVENLABS_API_KEY. Cost: about 150 characters
per voice.

Compatibility: Kiro IDE, Claude Code, Codex, Cursor
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import yaml

import voices  # same directory

API_BASE = "https://api.elevenlabs.io/v1"
SAMPLE_TEXT = (
    "Here's a quick update on the build. The tests finished a few minutes ago, "
    "and most of them passed. I'll look into the two that failed and report back shortly."
)
DEFAULT_MAX_BOOST = 16.0  # dB; the true-peak ceiling is what really prevents clipping
MAX_CUT = 12.0  # dB
PEAK_CEILING = -1.0  # dBTP
CACHE_DIR = Path(tempfile.gettempdir()) / "narrator-elevenlabs-loudness"


def load_config() -> dict:
    try:
        return yaml.safe_load((voices.SKILL_ROOT / "config.yaml").read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return {}


def sample_path(model_id: str, voice_id: str) -> Path:
    return CACHE_DIR / model_id / f"{voice_id}.mp3"


def generate(voice: voices.Voice, config: dict, api_key: str, client: httpx.Client) -> Path:
    """Generate (or reuse) a voice's sample MP3 and return its path."""
    model_id = config.get("model_id", "eleven_multilingual_v2")
    path = sample_path(model_id, voice.id)
    if path.exists() and path.stat().st_size > 0:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    body = {
        "text": SAMPLE_TEXT,
        "model_id": model_id,
        "voice_settings": {
            "stability": config.get("stability", 0.5),
            "similarity_boost": config.get("similarity_boost", 0.75),
        },
    }
    response = client.post(
        f"{API_BASE}/text-to-speech/{voice.id}",
        params={"output_format": "mp3_44100_128"},
        headers={"xi-api-key": api_key},
        json=body,
    )
    if response.status_code != 200:
        raise RuntimeError(f"ElevenLabs returned {response.status_code}: {response.text[:200]}")
    tmp = path.with_name(path.name + ".part")
    tmp.write_bytes(response.content)
    tmp.replace(path)
    return path


def measure(path: Path) -> tuple[float, float]:
    """Return (integrated loudness in LUFS, true peak in dBTP) using ffmpeg."""
    result = subprocess.run(
        ["ffmpeg", "-nostats", "-hide_banner", "-i", str(path),
         "-af", "ebur128=peak=true", "-f", "null", "-"],
        capture_output=True, text=True, check=False,
    )
    summary = result.stderr[result.stderr.rfind("Summary:"):]
    loud = re.search(r"I:\s+(-?[\d.]+|-inf) LUFS", summary)
    peak = re.search(r"True peak:\s+Peak:\s+(-?[\d.]+|-inf) dBFS", summary)
    if not loud or not peak or "inf" in loud.group(1):
        raise RuntimeError(f"could not measure {path.name}: {result.stderr[-300:]}")
    return float(loud.group(1)), float(peak.group(1)) if "inf" not in peak.group(1) else -99.0


def gain_for(loudness: float, peak: float, target: float, max_boost: float) -> float:
    gain = target - loudness
    gain = min(gain, max_boost, PEAK_CEILING - peak)
    return round(max(gain, -MAX_CUT), 1)


FIELDS = ("loudness", "peak", "gain_db")


def write_measurements(results: dict[str, tuple[float, float, float]], path: Path = voices.CATALOG_FILE) -> None:
    """Set ``loudness``, ``peak`` and ``gain_db`` on each voice in results,
    editing voices.yaml in place so its comments and layout survive."""
    lines = path.read_text(encoding="utf-8").split("\n")
    out: list[str] = []
    key = None
    pending: tuple[float, float] | None = None

    def flush():
        if pending is not None:
            out.extend(f"  {field}: {value}" for field, value in zip(FIELDS, pending))

    for line in lines:
        top = re.match(r"^([a-z0-9][a-z0-9_-]*):\s*$", line)
        if top or (line.strip() == "" and key is not None):
            flush()
            pending = None
            key = top.group(1) if top else None
            if key in results:
                pending = results[key]
            out.append(line)
            continue
        if key in results and re.match(r"^  (loudness|peak|gain_db):", line):
            continue  # replaced by the new values
        out.append(line)
    flush()
    path.write_text("\n".join(out), encoding="utf-8")


def measure_and_store(
    chosen: list[voices.Voice],
    target: float | None = None,
    max_boost: float = DEFAULT_MAX_BOOST,
    dry_run: bool = False,
    jobs: int = 4,
    verbose: bool = True,
) -> int:
    """Measure the chosen voices, recompute every measured voice's gain, and
    write the results to voices.yaml and the user's voices file.

    The default target is the median loudness of the built-in catalog, so
    adding your own voices never shifts the shipped gains.
    """
    if not shutil.which("ffmpeg"):
        print("Error: ffmpeg is required to measure loudness (brew install ffmpeg / apt install ffmpeg).", file=sys.stderr)
        return 1
    api_key = os.environ.get("ELEVENLABS_API_KEY", "")
    if chosen and not api_key:
        print("Error: ELEVENLABS_API_KEY is not set.", file=sys.stderr)
        return 1

    catalog = voices.load_catalog()
    config = load_config()
    if chosen:
        print(f"Measuring {len(chosen)} voice(s) with {config.get('model_id', 'eleven_multilingual_v2')}, "
              f"samples cached in {CACHE_DIR}")

    def work(voice: voices.Voice):
        try:
            with httpx.Client(timeout=60.0) as client:
                return voice, measure(generate(voice, config, api_key, client)), None
        except (httpx.HTTPError, RuntimeError, OSError) as e:
            return voice, None, e

    # Start from what the voice files already know, then add new measurements.
    by_id = {v.id: v for v in catalog.values()}
    measured: dict[str, tuple[float, float]] = {
        v.id: (v.loudness, v.peak if v.peak is not None else -99.0)
        for v in catalog.values() if v.loudness is not None
    }
    failures = 0
    with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        for voice, result, error in pool.map(work, chosen):
            if error:
                failures += 1
                print(f"  {voice.key:<24} FAILED: {error}")
            else:
                measured[voice.id] = (round(result[0], 1), round(result[1], 1))
                by_id.setdefault(voice.id, voice)
    if not measured:
        print("No voices measured.")
        return 1

    builtin = sorted(l for vid, (l, _) in measured.items() if not by_id[vid].user_provided)
    levels = builtin or sorted(l for l, _ in measured.values())
    mid = len(levels) // 2
    median = levels[mid] if len(levels) % 2 else (levels[mid - 1] + levels[mid]) / 2
    target = target if target is not None else round(median, 1)
    results = {vid: (loud, peak, gain_for(loud, peak, target, max_boost)) for vid, (loud, peak) in measured.items()}

    shown = results if verbose else {v.id: results[v.id] for v in chosen if v.id in results}
    for vid, (loud, peak, gain) in sorted(shown.items(), key=lambda kv: kv[1][0]):
        v = by_id[vid]
        mark = "  (user-provided)" if v.user_provided else ""
        print(f"  {v.key:<24} {loud:6.1f} LUFS  peak {peak:5.1f} dBTP  gain {gain:+5.1f} dB{mark}")
    if verbose:
        after = sorted(loud + gain for loud, _, gain in results.values())
        print(f"Target {target} LUFS. Before: {min(l for l, _ in measured.values())} to {max(l for l, _ in measured.values())} LUFS. "
              f"After: {after[0]:.1f} to {after[-1]:.1f} (spread {after[-1] - after[0]:.1f} dB).")
    if not dry_run:
        # Key each file's results by that file's own keys.
        # Only rewrite a file when one of its voices' values changed.
        user_file = voices.user_voices_file()
        for path, source in ((voices.CATALOG_FILE, "catalog"), (user_file, "user")):
            current = {v.id: v for v in voices._read_voice_file(path, source).values()}
            part = {
                v.key: results[vid] for vid, v in current.items()
                if vid in results and (v.loudness, v.peak, v.gain_db) != results[vid]
            }
            if part:
                write_measurements(part, path)
                print(f"Wrote loudness, peak and gain_db for {len(part)} voice(s) to {path}.")
    return 1 if failures else 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Measure voice loudness and store per-voice gain in voices.yaml and your voices file")
    parser.add_argument("--target", type=float, default=None, help="Target loudness in LUFS (default: the median of the built-in voices)")
    parser.add_argument("--max-boost", type=float, default=DEFAULT_MAX_BOOST, help=f"Largest boost in dB (default {DEFAULT_MAX_BOOST})")
    parser.add_argument("--only", nargs="+", metavar="VOICE", help="Measure only these voices (keys or names)")
    parser.add_argument("--remeasure", action="store_true", help="Also re-measure voices that already have a loudness")
    parser.add_argument("--dry-run", action="store_true", help="Print results without writing")
    parser.add_argument("--jobs", type=int, default=4, help="Parallel requests (default 4)")
    args = parser.parse_args()

    catalog = voices.load_catalog()
    if args.only:
        chosen = []
        for name in args.only:
            voice = voices.find(name, catalog)
            if voice is None:
                print(f"Error: unknown voice '{name}'.", file=sys.stderr)
                return 1
            chosen.append(voice)
    else:
        chosen = [v for v in catalog.values() if args.remeasure or v.loudness is None]
    return measure_and_store(chosen, args.target, args.max_boost, args.dry_run, args.jobs)


if __name__ == "__main__":
    sys.exit(main())
