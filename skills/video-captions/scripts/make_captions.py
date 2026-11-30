#!/usr/bin/env python3
"""Render animated word-by-word captions for a video from an Amazon Transcribe JSON.

Groups words into short phrases, places each phrase where the frame is least busy,
and renders any of: the video with captions burned in, a captions-only greenscreen
video, a captions-only ProRes 4444 with alpha, and an .srt file.

Renders in headless Chrome (caption_page.html, driven by render_captions.mjs), so it runs
on macOS, Windows and Linux. Needs ffmpeg/ffprobe, Node 18+ and Chrome or Chromium.
--quality high captures at 2-4x resolution and downscales, for the steadiest letters.

Examples:
  make_captions.py ad.mp4 --transcript ad.transcript.json --phrases-only --replace "neighbou?rs=nAIghbors"
  make_captions.py ad.mp4 --transcript ad.transcript.json --replace "neighbou?rs=nAIghbors" \\
      --highlight "nAIghbors:1:2:#FF481C" --skip 37.8- --preview
"""
import argparse, hashlib, json, math, os, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
sys.path.insert(0, str(HERE))
import group_words  # noqa: E402
import place_captions  # noqa: E402

OUTPUTS = ("burned", "greenscreen", "alpha", "srt")


def die(msg):
    sys.exit(f"make_captions: {msg}")


def run(cmd, **kw):
    r = subprocess.run(cmd, **kw)
    if r.returncode:
        die(f"command failed ({r.returncode}): {' '.join(map(str, cmd[:6]))} ...")
    return r


def probe(video):
    out = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
               "stream=width,height,r_frame_rate:format=duration", "-of", "json", str(video)],
              capture_output=True, text=True).stdout
    j = json.loads(out)
    s = j["streams"][0]
    num, den = s["r_frame_rate"].split("/")
    has_audio = bool(json.loads(run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries",
                                     "stream=index", "-of", "json", str(video)],
                                    capture_output=True, text=True).stdout).get("streams"))
    return int(s["width"]), int(s["height"]), float(num) / float(den), float(j["format"]["duration"]), has_audio


def find_node():
    node = shutil.which("node")
    if not node:
        die("node not found. Install Node.js 18 or later (https://nodejs.org)")
    v = run([node, "--version"], capture_output=True, text=True).stdout.strip().lstrip("v")
    if int(v.split(".")[0]) < 18:
        die(f"Node {v} is too old; the renderer needs Node 18 or later")
    return node


def find_chrome():
    """Chrome or Chromium: $CHROME_PATH, else the usual install locations for this OS."""
    env = os.environ.get("CHROME_PATH")
    if env:
        if not Path(env).exists():
            die(f"CHROME_PATH points at a missing file: {env}")
        return env
    candidates = {
        "darwin": ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                   "/Applications/Chromium.app/Contents/MacOS/Chromium"],
        "win32": [os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
                  os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
                  os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe")],
    }.get(sys.platform, [])
    for c in candidates:
        if Path(c).exists():
            return c
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome"):
        if shutil.which(name):
            return shutil.which(name)
    die("Chrome or Chromium not found. Install Google Chrome, or set CHROME_PATH to its executable")


def supersample(quality, H):
    """Capture scale. Chrome snaps text to whole device pixels as it scales, about 1 px per snap
    whatever the resolution, so lower resolutions need more supersampling to hide it."""
    if quality == "default":
        return 1
    return max(2, min(4, math.ceil(2880 / H)))


def resolve_style(args, work):
    style = json.load(open(SKILL / "assets" / "default-style.json"))
    base = SKILL / "assets"
    if args.style:
        style.update(json.load(open(args.style)))
        base = Path(args.style).resolve().parent
    if args.font:
        style["font"], base = str(Path(args.font).resolve()), Path("/")
    font = Path(style["font"])
    if not font.is_absolute():
        font = (base / font) if (base / font).exists() else (SKILL / "assets" / font)
    if not font.exists():
        die(f"font not found: {font}")
    style["font"] = str(font.resolve())
    if args.size_ratio:
        style["sizeRatio"] = args.size_ratio
    for h in args.highlight:
        try:
            text, start, length, color = h.rsplit(":", 3)
            style["highlights"].append({"text": text, "start": int(start), "length": int(length), "color": color})
        except ValueError:
            die(f"--highlight needs TEXT:START:LENGTH:#RRGGBB, got {h!r}")
    path = work / "style.json"
    json.dump(style, open(path, "w"), indent=1)
    return style, path


def parse_skips(items, duration):
    spans = []
    for s in items:
        a, _, b = s.partition("-")
        try:
            spans.append((float(a or 0), float(b) if b else duration + 1))
        except ValueError:
            die(f"--skip needs START-END or START- (seconds), got {s!r}")
    return spans


def renderer_cmd(node, *args):
    return [node, str(HERE / "render_captions.mjs"), *map(str, args)]


def render_alpha(node, chrome, caps, style_path, style, W, H, fps, dur, scale, work):
    """Render the captions once, as ProRes 4444 with alpha; every video output is made from it.
    Cached on everything that changes the pixels, so re-exporting is instant."""
    h = hashlib.sha256()
    for f in (caps, style_path, style["font"], HERE / "caption_page.html", HERE / "render_captions.mjs"):
        h.update(Path(f).read_bytes())
    h.update(f"{W}x{H}@{fps:.6f}/{dur:.6f}/x{scale}".encode())
    out = work / f"captions-alpha-{h.hexdigest()[:12]}.mov"
    if out.exists():
        print("Captions unchanged: reusing the last render.", file=sys.stderr)
        return out
    for old in work.glob("captions-alpha-*.mov"):
        old.unlink()
    frames = round(dur * fps)
    print(f"Rendering {frames} frames at {W * scale}x{H * scale}"
          f"{f' ({scale}x supersampled, then scaled to {W}x{H})' if scale > 1 else ''}...", file=sys.stderr)
    # Downscale with premultiplied alpha, so transparent pixels don't darken the edges.
    vf = (f"premultiply=inplace=1,scale={W}:{H}:flags=area,unpremultiply=inplace=1,format=yuva444p10le"
          if scale > 1 else "format=yuva444p10le")
    tmp = out.with_suffix(".partial.mov")
    gen = subprocess.Popen(renderer_cmd(node, "render", caps, style_path, W, H, f"{fps:.6f}", f"{dur:.6f}", scale),
                           stdout=subprocess.PIPE, env={**os.environ, "CHROME_PATH": chrome})
    ff = subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "image2pipe", "-c:v", "png", "-framerate", f"{fps:.6f}",
                         "-i", "-", "-vf", vf, "-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le",
                         "-r", f"{fps:.6f}", str(tmp)], stdin=gen.stdout)
    gen.stdout.close()
    if gen.wait() or ff.returncode:
        tmp.unlink(missing_ok=True)
        die(f"rendering failed (renderer {gen.returncode}, ffmpeg {ff.returncode})")
    tmp.rename(out)
    return out


def preview(video, phrases, out):
    """Contact sheet: one frame per phrase (up to 12), shortly after its first word."""
    if not phrases:
        return
    step = max(1, len(phrases) // 12 + (len(phrases) % 12 > 0))
    picks = phrases[::step][:12]
    with tempfile.TemporaryDirectory() as td:
        for i, p in enumerate(picks):
            t = min(p["end"] - 0.05, p["words"][0]["start"] + 0.2)
            run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1",
                 "-vf", "scale=640:-2", f"{td}/f{i:02}.jpg"])
        cols = min(4, len(picks))
        rows = (len(picks) + cols - 1) // cols
        run(["ffmpeg", "-v", "error", "-y", "-i", f"{td}/f%02d.jpg", "-vf", f"tile={cols}x{rows}:padding=6",
             "-frames:v", "1", str(out)])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--transcript", required=True, help="Amazon Transcribe JSON (from transcribe.py)")
    ap.add_argument("--out-dir", help="where outputs go (default: next to the video)")
    ap.add_argument("--outputs", default="burned,greenscreen,srt",
                    help=f"comma list of {', '.join(OUTPUTS)} (default: burned,greenscreen,srt)")
    ap.add_argument("--replace", action="append", default=[], metavar="REGEX=TEXT",
                    help="fix a misheard word (whole word, case-insensitive); repeatable")
    ap.add_argument("--skip", action="append", default=[], metavar="START-END",
                    help="no captions for phrases starting in this span (seconds; 'START-' = to the end); repeatable")
    ap.add_argument("--position", choices=place_captions.POSITIONS, default="auto")
    ap.add_argument("--style", help="JSON overriding assets/default-style.json")
    ap.add_argument("--font", help="TTF/OTF/WOFF2 font file (overrides the style's font)")
    ap.add_argument("--size-ratio", type=float, help="font size as a fraction of video height (default 0.078)")
    ap.add_argument("--highlight", action="append", default=[], metavar="TEXT:START:LENGTH:#RRGGBB",
                    help="recolour characters inside a word, e.g. nAIghbors:1:2:#FF481C; repeatable")
    ap.add_argument("--max-words", type=int, default=4)
    ap.add_argument("--max-chars", type=int, default=24)
    ap.add_argument("--gap", type=float, default=0.45, help="pause (s) that starts a new phrase")
    ap.add_argument("--phrases-only", action="store_true", help="print the phrases and stop (for review)")
    ap.add_argument("--quality", choices=("default", "high"), default="default",
                    help="high: capture at 2-4x and downscale, for the steadiest letters (3-4x slower)")
    ap.add_argument("--preview", action="store_true", help="also write a contact sheet of caption frames")
    a = ap.parse_args()

    video = Path(a.video).resolve()
    if not video.exists():
        die(f"video not found: {video}")
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            die(f"{tool} not found. Install ffmpeg (macOS: brew install ffmpeg; Linux: your package manager;"
                " Windows: winget install ffmpeg)")
    outputs = [o.strip() for o in a.outputs.split(",") if o.strip()]
    bad = [o for o in outputs if o not in OUTPUTS]
    if bad:
        die(f"unknown output(s): {', '.join(bad)}")

    words = group_words.apply_replacements(group_words.load_words(a.transcript),
                                           group_words.parse_replacements(a.replace))
    phrases = group_words.group(words, a.max_words, a.max_chars, a.gap)
    if a.phrases_only:
        for p in phrases:
            print(f"{p['start']:6.2f}-{p['end']:6.2f}  {' '.join(w['text'] for w in p['words'])}")
        return

    W, H, fps, dur, has_audio = probe(video)
    out_dir = Path(a.out_dir).resolve() if a.out_dir else video.parent
    work = out_dir / f".{video.stem}-captions-work"
    work.mkdir(parents=True, exist_ok=True)
    style, style_path = resolve_style(a, work)
    node, chrome = find_node(), find_chrome()

    skips = parse_skips(a.skip, dur)
    shown = [p for p in phrases if not any(s <= p["start"] < e for s, e in skips)]
    json.dump({"phrases": shown}, open(work / "phrases.json", "w"), indent=1)
    size = round(H * style["sizeRatio"])
    m = json.loads(run(renderer_cmd(node, "measure", work / "phrases.json", style_path, size),
                       capture_output=True, text=True, env={**os.environ, "CHROME_PATH": chrome}).stdout)
    print(f"Placing {len(shown)} phrases ({len(phrases) - len(shown)} skipped)...", file=sys.stderr)
    placed = place_captions.place(shown, m, str(video), W, H, a.position, log=lambda s: print(s, file=sys.stderr))
    caps = work / "captions.json"
    json.dump({"phrases": placed}, open(caps, "w"), indent=1)

    made = []
    if any(o in outputs for o in ("burned", "greenscreen", "alpha")):
        layer = render_alpha(node, chrome, caps, style_path, style, W, H, fps, dur, supersample(a.quality, H), work)
    if "burned" in outputs:
        out = out_dir / f"{video.stem}-captioned.mp4"
        audio = ["-map", "0:a", "-c:a", "copy"] if has_audio else []
        run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-i", str(layer), "-filter_complex",
             "[0:v][1:v]overlay=0:0:eof_action=pass,format=yuv420p[v]",
             "-map", "[v]", *audio, "-c:v", "libx264", "-crf", "17", "-preset", "slow",
             "-movflags", "+faststart", str(out)])
        made.append(out)
    if "greenscreen" in outputs:
        out = out_dir / f"{video.stem}-captions-greenscreen.mp4"
        run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=0x00FF00:s={W}x{H}:r={fps:.6f}:d={dur:.6f}",
             "-i", str(layer), "-filter_complex", "[0:v][1:v]overlay=0:0:eof_action=pass,format=yuv420p[v]",
             "-map", "[v]", "-an", "-c:v", "libx264", "-crf", "12", "-preset", "slow",
             "-movflags", "+faststart", str(out)])
        made.append(out)
    if "alpha" in outputs:
        out = out_dir / f"{video.stem}-captions-alpha.mov"
        shutil.copyfile(layer, out)
        made.append(out)
    if "srt" in outputs:
        out = out_dir / f"{video.stem}.srt"
        group_words.write_srt(phrases, out)   # every phrase, including skipped ones
        made.append(out)
    if a.preview:
        src = next((p for p in made if p.suffix in (".mp4", ".mov")), None)
        if src:
            out = out_dir / f"{video.stem}-captions-preview.jpg"
            preview(src, shown, out)
            made.append(out)
    for p in made:
        print(p)


if __name__ == "__main__":
    main()
