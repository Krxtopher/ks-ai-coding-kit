# The review loop: fast previews, one section at a time

Most of a video's turnaround is waiting for renders. Make the default render the
cheapest one that answers the user's current question, and keep its timing
identical to the full cut, so what they approve is what ships.

## Contents
- Preview mode in every section script
- Single-section review renders
- When the slow part is page capture
- Caption zones
- Word timings without the cloud

## Preview mode in every section script

Put the switch in the shared constants module, so every section script agrees:

```python
PREVIEW = '--master' not in sys.argv          # preview unless asked for the master
SUFFIX = '' if not PREVIEW else '_preview'     # previews never overwrite masters
# End every section's graph with FINAL instead of mg.BT709_OUT.
FINAL = (f"scale={W // 2}:{H // 2}:flags=bicubic," if PREVIEW else '') + mg.BT709_OUT
PRESET = 'ultrafast' if PREVIEW else 'slow'
```

- Keep the **frame rate** the same in previews: halving size is safe; changing the
  rate changes which frames exist and can hide a stutter or a sync slip.
- All layout stays in full-frame coordinates; only the last step scales. Nothing
  about positions or timing differs between preview and master.
- Write previews to `section<name>_preview.mp4`, masters to `section<name>.mp4`, so
  joining a master can never pick up a stale preview.

Render masters only when the user says the section is final, and then only the
sections that changed since the last master.

## Single-section review renders

A `review.py` renders just the named sections and gives them their exact share of
the soundtrack:

```
python review.py s2              -> review/review-s2_preview.mp4
python review.py s1 s2           -> both, joined: for judging a transition
python review.py s2 --master     -> full quality
```

What it does:

1. Runs each named section script (passing `--master` through if given).
2. Runs `mix_audio.py`. The soundtrack is always mixed on the **master timeline**;
   never mix a section's audio on its own, or level and timing drift from the
   full cut.
3. Concatenates the section files (stream copy) and lays
   `-ss START -t LENGTH` of the soundtrack over them, where START and LENGTH come
   from the same section-boundary constants the scripts use.
4. Resets timestamps (`-bsf:v setts=pts=PTS-STARTPTS:dts=DTS-STARTPTS`) and prints
   the master time range it covers, so the user can relate it to the full cut.

Check a review file the same way as a master (sync points, settle checks); its
timing is the master's.

Typical numbers from a 1080p60 project: a full-quality 8 s section with two 1440p
ProRes inputs took about 35 s; the same section as a review took about 18 s,
soundtrack included. Most of the remaining cost was decoding the ProRes source,
so pre-transcode very large sources to a proxy if reviews still feel slow.

## When the slow part is page capture

Captured pages are the slowest step (roughly 0.3–0.6 s a frame, more with video
elements). Keep them off the review path:

- `capture_page.mjs` caches frames keyed on the page and its inputs and only
  re-captures when one of them changes. Changing a timing in a section script or
  the mix never needs a recapture.
- When iterating on a page's look, capture a single still at a few key times
  first (`from` to `from + 1/fps`), show those, and capture the whole range only
  once the look is agreed.
- Run long captures in the background while you work on something else.

## Caption zones

When captions are planned from the start, the layout already leaves room for
them, and a designed zone per section beats generic "least busy" placement:

```python
# (master start, master end, centre x, centre y, max line width)
CAPTION_ZONES = [
    (2.0, 16.2, 406, 540, 670),    # tall window right of centre: captions in the space to its left
    (16.2, 24.6, 1170, 905, 1300), # wide content: over its quiet lower part
    (24.6, 34.0, 960, 945, 1600),  # band below the main element
]
```

With this kit's `video-captions` skill (step 1 of `SKILL.md` confirms it's
installed), keep its phrase grouping and renderer and replace only its
placement: put its `scripts/` folder on `sys.path`, import `make_captions`, set
`make_captions.place_captions.place` to a function that wraps each phrase to the
zone's width (`place_captions._wrap`) and centres the lines in the zone for the
phrase's start time, then call `make_captions.main()`. Skip title and end cards
(`--skip`) when they already show what is being said.

## Word timings without the cloud

Amazon Transcribe batch jobs need the audio in S3. To avoid the cloud entirely,
time the words locally with `faster-whisper` (word timestamps; a small English
model is about 150 MB) and take the **words from the script**, since you
usually have it:

1. Transcribe each voiceover take on its own, with `word_timestamps=True`.
2. Align the script's words to the heard words with `difflib.SequenceMatcher` on
   normalised text; copy times for matches, spread a heard span across replaced
   words, and interpolate anything unheard. Report every mismatch.
3. Offset each take by its start on the master timeline and write the result in
   Transcribe's JSON shape (`results.items` with `start_time`, `end_time`,
   `alternatives[0].content`, and `type` of `pronunciation` or `punctuation`), which
   the captions skill reads directly.

Notes: install it in its own virtual environment on a Python that has wheels for
it (3.12 was safe when 3.15 was the system default). If its bundled audio decoder
fails, decode with ffmpeg to 16 kHz mono float32 and pass the array. Model
downloads may need to run outside an agent sandbox (TLS certificate checks fail
inside some sandboxes).
