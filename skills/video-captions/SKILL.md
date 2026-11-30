---
name: video-captions
description: >
  Adds animated word-by-word captions to a video: gets word timings from Amazon
  Transcribe, groups them into short phrases, places each phrase where it covers the
  least important part of the frame, and renders the video with captions burned in,
  a captions-only greenscreen or alpha (ProRes 4444) layer, and an .srt file. Use
  when the user wants subtitles, captions, karaoke-style or social-video text on a
  video, word timings for a voiceover, or a caption layer to composite in an editor.
compatibility: Kiro IDE, Claude Code, Codex, Cursor. macOS, Windows and Linux (tested on macOS); needs ffmpeg, Node 18+, Google Chrome or Chromium, and the AWS CLI for transcription.
metadata:
  author: ks-ai-coding-kit
  version: "1.0"
---

# Video Captions

Animated captions in a bold comic style (Bangers font, dark outline, hard shadow).
Each phrase springs in, the word being spoken pops to the accent colour and grows
slightly, and the phrase disappears as soon as it's done.

## Requirements

- `ffmpeg` and `ffprobe`. No libass or drawtext needed.
- Node.js 18 or later, and Google Chrome or Chromium. Captions are drawn by a web
  page in headless Chrome, one exact frame at a time. The script finds Chrome in its
  usual install location; otherwise set `CHROME_PATH` to its executable.
- For transcription: the AWS CLI with credentials that can use Amazon Transcribe and
  one S3 bucket.
- Python 3.10+, no packages.

Scripts are in `scripts/`; run them with `python3`. Paths below are relative to this
skill's directory.

## Workflow

### 1. Get the word timings

Skip this step if the user already has a Transcribe JSON.

Transcription calls AWS and costs money (billed per second of audio). Before running
it, confirm with the user:

- which AWS profile and region to use;
- which S3 bucket the audio may go in, or whether to create a private one
  (`--create-bucket`, public access blocked).

```bash
python3 scripts/transcribe.py VIDEO --bucket BUCKET [--create-bucket] --profile PROFILE --region REGION
```

This writes `VIDEO.transcript.json` next to the video and prints the transcript.
The uploaded audio and job output are deleted from S3 afterwards unless you pass
`--keep-s3`. Use `--language` for non-English speech (for example `de-DE`).

### 2. Check the phrases

```bash
python3 scripts/make_captions.py VIDEO --transcript VIDEO.transcript.json --phrases-only
```

Show the user the phrases. Transcribe misspells names and brands, so look for them and
fix each with `--replace REGEX=TEXT` (whole word, case-insensitive, punctuation kept):
for example, `--replace "neighbou?rs=nAIghbors"`. Repeat until the text is right.
Phrase length is set with `--max-words` (default 4) and `--max-chars` (default 24).

### 3. Agree the look and the outputs

Ask the user about anything they haven't already said:

- **Outputs** (`--outputs`, comma-separated; default `burned,greenscreen,srt`):
  - `burned`: `VIDEO-captioned.mp4`, the video with captions, original audio kept.
  - `greenscreen`: `VIDEO-captions-greenscreen.mp4`, captions only on pure `#00FF00`,
    no audio, for chroma keying.
  - `alpha`: `VIDEO-captions-alpha.mov`, captions only, ProRes 4444 with real
    transparency and no audio. Better than greenscreen when the editor supports it.
  - `srt`: `VIDEO.srt`, a plain subtitle file with every phrase.
- **Sections to leave uncaptioned**, such as an end card or title card that says it
  all: `--skip START-END` in seconds, or `--skip START-` to run to the end.
- **Placement**: `--position auto` (default) or a fixed `bottom`, `top`, `left` or
  `right`.
- **Brand colouring inside a word**: `--highlight TEXT:START:LENGTH:#RRGGBB`. For
  example, `nAIghbors:1:2:#FF481C` draws its "AI" red.
- **Font, colours, size**: `--font FILE` (TTF, OTF or WOFF2), `--size-ratio`
  (fraction of the video height; default 0.078), or a `--style` JSON overriding any
  field in `assets/default-style.json`. See [Style fields](#style-fields).
- **Quality** (`--quality`). Always ask the user to choose, and recommend `default`:
  - `default`: renders at the video's own resolution. It looks good for nearly all
    videos and is the fast option.
  - `high`: renders at 2–4× resolution and scales down. Choose it only if the user
    has watched a `default` render and sees letters shimmer or shift by a pixel
    while a word pops, which is most visible at 720p and below. Warn them first that
    it's about 3–4× slower to render.

  Suggest starting with `default` and switching to `high` only if they aren't happy
  with the result. Only the render step is slower; transcription and placement
  aren't affected.

To find section boundaries, such as when an end card starts, sample frames:

```bash
ffmpeg -v error -ss 37.5 -i VIDEO -frames:v 1 -vf scale=640:-1 frame.jpg
```

### 4. Render and review

```bash
python3 scripts/make_captions.py VIDEO --transcript VIDEO.transcript.json \
  --replace "neighbou?rs=nAIghbors" --highlight "nAIghbors:1:2:#FF481C" \
  --skip 37.8- --preview
```

The script prints each phrase's chosen position and how busy that spot is, the
render progress, and then the paths it wrote. As a rough guide, on an Apple-silicon
laptop a 720p video renders at about 18 frames a second with `default` and about 5
with `high`. Video outputs all come from one render, which is cached, so asking for
another output or re-running with the same captions doesn't render again.

Headless Chrome usually can't start inside an agent's command sandbox. Run the
render outside it if your environment allows, and tell the user you're doing so. Outputs go next to the video unless you pass `--out-dir`, and
intermediate files go in a hidden `.VIDEO-captions-work/` folder beside them.

Use a source video with no captions burned in. Existing on-screen captions count as
busy content, which pushes the new captions elsewhere, and they show up twice in
`burned`.

Review before you hand it over:

- Open `VIDEO-captions-preview.jpg`, which has one frame per phrase. Check that no
  caption covers the main subject, on-screen text or UI.
- A high `busy=` value in the log means the phrase had nowhere quiet to go. Look at
  that frame. If the spot is bad, try a fixed `--position`, a `--skip`, or shorter
  phrases.
- Look at a full-resolution crop of a few frames (outline quality, keying edges).
- Tell the user what you checked. Still frames don't show motion, so say they
  should watch it.

## How placement works

`place_captions.py` measures how busy each part of the frame is: edges, which catch
detail and text, plus motion between frames. It then scores a centred band at many
heights and a wrapped column in the left and right margins. A smoothing pass keeps
captions in place unless moving is clearly better, and moving is cheap at a scene
cut. The result is that captions sit in empty margins and backgrounds, and jump
only when the shot changes.

## Style fields

`assets/default-style.json`. Sizes in em are fractions of the font size.

| Field | Default | Meaning |
|---|---|---|
| `font` | `fonts/Bangers-Regular.woff2` | Font file, relative to the style file or `assets/` |
| `sizeRatio` | `0.078` | Font size / video height |
| `textColor` | `#FFFAF0` | Words already spoken |
| `upcomingOpacity` | `0.82` | Opacity of words not yet spoken |
| `activeColor` | `#FFD400` | The word being spoken (switches instantly, no fade) |
| `outlineColor` | `#1C1024` | Outline and shadow |
| `outlineWidth` | `0.20` | Outline width, em |
| `shadowOffset` | `[0.025, 0.055]` | Hard shadow offset `[right, down]`, em |
| `wordSpacing` / `lineHeight` / `kerning` | `0.36` / `1.08` / `0.02` | Spacing, em |
| `emphasisScale` / `emphasisLift` | `0.065` / `0.04` | How much the spoken word grows and rises (springy) |
| `uppercase` | `false` | Force capitals (Bangers is all-caps anyway) |
| `highlights` | `[]` | `{"text", "start", "length", "color"}`: recolour characters inside a word |

## Troubleshooting

- **"Chrome did not start".** You're probably in an agent sandbox. Run the render
  outside it. Otherwise, check `CHROME_PATH`.
- **Letters shimmer or shift by a pixel as a word pops.** Chrome snaps text to whole
  pixels as it scales. Re-render with `--quality high`.
- **Spiky outlines.** Don't switch the renderer to HTML text with
  `-webkit-text-stroke`. It always uses miter joins, which spike at sharp letter
  corners. The renderer uses SVG text, which supports round joins.
- **Greenscreen fringes in the user's editor.** Suggest the `alpha` output instead.

## Files

- `scripts/transcribe.py`: audio → S3 → Transcribe → JSON
- `scripts/make_captions.py`: the main entry point (group, place, render)
- `scripts/group_words.py`: phrase grouping, `--replace`, SRT; also runs on its own
- `scripts/place_captions.py`: placement; also runs on its own
- `scripts/render_captions.mjs`: drives headless Chrome; measures words, then streams one PNG per frame to ffmpeg
- `scripts/caption_page.html`: the caption renderer itself, as a frame-steppable page (SVG text)
- `assets/default-style.json`, `assets/fonts/Bangers-Regular.woff2` (SIL OFL 1.1, see `assets/fonts/OFL.txt`)
