---
name: motion-graphics-video
description: >
  Builds finished videos without a video editor: screen recordings, stills and
  generated clips composited and animated in code (ffmpeg filter graphs and
  frame-by-frame captured HTML pages), with a synced soundtrack, rendered straight to a
  file. Use whenever the user wants a product demo, promo, ad, explainer, launch or
  social video, title cards, animated callouts, window or app "pop-in" shots, lower
  thirds, transitions or an end card, wants to assemble or re-cut a video from screen
  recordings and a voiceover, or asks to "make a video" of an app, even if they never
  say "motion graphics" or mention ffmpeg.
compatibility: Kiro IDE, Claude Code, Codex, Cursor. Needs ffmpeg/ffprobe and Python 3; Node 18+ and Google Chrome for captured motion-graphics pages. Tested on macOS.
metadata:
  author: ks-ai-coding-kit
  version: "0.2"
---

# Motion-graphics video

Make a video the way a motion designer would, but with code as the editor: every
shot is a small script or page, every timing is a named number, and the finished
file comes out of one command. Changes are cheap, so the user can direct by
reacting to renders instead of operating a timeline.

This skill is about *how* to build and check such a video. It deliberately has no
house style: the look, the motion and the pacing come from the user. Where this
file or its references mention a specific treatment (rounded window cards, spring
pop-ins), treat it as one worked example of a technique, not a default.

## How the work goes

The user directs, you build and check. Work in short rounds: propose, render the
smallest thing that answers the question, show it, change only what they asked
for. Ask before anything that costs money (paid APIs, transcription), touches an
account, or switches to a substantially different or more complex approach than
the one agreed. A stuck approach is a reason to report and offer options, not to
quietly build something bigger.

- **Stop often.** Finish one reviewable piece (a storyboard, one shot, one
  transition, the soundtrack of one section), show it, and wait for feedback
  before starting the next. A long run of unreviewed work is where rework comes
  from: a late request (captions, a title card, a different background) can
  invalidate everything built on the old layout.
- **Preview by default.** Every render is a fast preview of just the part under
  review (half size, quick encode, the exact slice of the soundtrack) until the
  user says it's final. Only then render full-quality masters. See
  `references/review-loop.md`.
- **Guide with a few options.** At each decision, ask one or two focused questions
  and offer two to four concrete options with your recommendation first. Show
  visual choices as rendered stills side by side, not descriptions. Stay open to
  the user's own idea; the options are a starting point, not a menu.
- **Build only what was asked.** Don't add elements the brief didn't ask for (a
  sound effect, music, an extra caption, a decorative layer). Offer them as an
  option instead.
- **Keep a `NOTES.md`** in the project: the agreed shot list, every decision with
  its reason, and open issues (a rights question, a missing asset). Update it as
  you go, so nothing raised once gets lost and a later session can pick up.

Still frames are your eyes, but they can't show how motion *feels*. Check
everything you can measure, then say plainly that the user needs to watch it.

## 1. Pin down the video before building it

There is usually no finished cut to copy, so the first job is a plan the user
agrees to. Ask, or propose defaults and let them correct you:

- **Purpose and audience**: what should someone know or do after watching?
- **Length, aspect ratio(s), platforms**: 16:9 only, or also 9:16 / 1:1? This
  changes layout decisions, so settle it early.
- **Frame rate**: render at the highest rate anyone might want (60 fps is a good
  working rate) and derive lower-rate exports at the end. Note that 30 fps screen
  recordings stay 30 fps content; only the motion you add gets the higher rate.
- **Script and voiceover**: if there is narration, it usually sets the timing of
  everything else. Get the takes (or the script, if voice will be generated) first.
- **Look and feel**: fonts, colours, brand assets, references the user likes, how
  lively the motion should be. If they have no opinion, offer two or three distinct
  directions as quick still frames rather than picking one silently.
- **Sources**: which recordings, stills, clips and music exist, and which must
  still be made.
- **Captions and on-screen text**: will there be captions? Burned in or a separate
  file? Over which sections (title and end cards usually don't need them)? Decide
  now, because captions need space: reserve a caption zone in every section's
  layout from the first storyboard, rather than re-laying out every shot later.
  If there will be captions, check now that the `video-captions` skill is
  installed. Look for a `video-captions/SKILL.md` under `.agents/skills/`,
  `.kiro/skills/`, `.claude/skills/` or `.cursor/skills/`, in the project and in
  the home directory. If it isn't there, tell the user before going further. It
  renders with the same Node and Chrome this skill uses. Give them the install command,
  `npx skills add Krxtopher/ks-ai-coding-kit --skill video-captions --agent <agent> -y`,
  and offer two alternatives: captions drawn in captured pages using this skill's
  own text rendering, or no captions. Don't plan around a skill that isn't there.
- **Opening and closing**: is there a title card, an end card or a call to action,
  and what goes on each (logo, URL, credit line)?
- **Sound beyond the voice**: the app's own sound, music, effects? Only what the
  user asks for.

Then write a **shot list** (a short table: section, time range, what's on screen,
source, motion, audio) and get a yes. When narration exists, time the sections to
it (see `references/audio.md`), so that the picture follows the words rather than
the other way round.

Before animating anything, render a **storyboard**: one still per section at the
final frame size, showing the settled layout, backgrounds and caption zones. It's
quick, it settles layout and look before motion makes changes expensive, and it
gives the user something concrete to react to. **Stop here for a yes**; don't
animate on an unapproved storyboard. Recording requests to the user (what to
record, window size, what should be on screen) can go out at the same time.

If there *is* an existing cut to recreate or stay consistent with, measure it
instead: `references/matching-a-reference.md`.

## 2. Gather and probe the sources

Probe every input with `ffprobe` (size, frame rate, duration, colour tags, audio)
and keep a note of it; most later surprises trace back to an unprobed source.

**Check each source against the brief, and report problems at once**, before
building on it:

- Audio that should be there: measure it (`volumedetect`). A track at about
  −90 dB is silence: the recorder didn't capture system audio. Tell the user now,
  not when that sound is needed.
- Every asset the brief mentions (a reference screenshot, a logo, narration takes)
  is actually present. A file that's missing or looks like the wrong take
  (unexpected length, wrong window, empty folder) is a question for the user, not
  something to work around silently.
- A contact sheet of each recording, so you know what happens when (which states,
  which moments are busy) before you choose in and out points.

**Preflight the toolchain** in the same pass, so setup problems don't surface
mid-task: headless Chrome can start (it usually needs to run outside an agent
sandbox), a project virtual environment for any Python packages (never the system
Python), and network access for anything that downloads models or packages. Note
what needed special handling in `NOTES.md`.

- **Screen recordings** are best made by the user in a real, visible window with
  the system's own recorder or their usual tool, exported *unedited* at full
  resolution (ProRes or high-quality H.264). Editors often save raw recordings in
  private formats that ffmpeg can't read; ask for a plain export rather than
  trying to decode them.
- **Don't screen-record a live app from a headless browser in real time.** It drops
  and doubles frames (video elements especially), and no flag fixes it. Live
  footage of an app comes from the user's recording; generated graphics come from
  frame-steppable pages (below), which can't drop frames.
- **Stills and art**: use the largest version available and scale down.
- **Find the region you need** in each recording (the browser window, the panel)
  by measuring pixels, not by eye: see `references/compositing.md`.

## 3. Choose a renderer for each section

Split the video into sections and render each one the simplest way that gives
full control. Mixing renderers is normal.

| Need | Renderer | Why |
|---|---|---|
| Footage cropped, masked, positioned, scaled, faded; simple animated moves | **ffmpeg filter graph** (Python script that builds it) | Fast, exact, no extra tools. Expressions in `t` animate anything. |
| Designed motion graphics: text, layout, panels, typing, many timed elements | **HTML/CSS page, captured frame by frame** in headless Chrome | Real layout and type, the whole web animation toolkit, and each frame is set exactly, so nothing stutters. |
| Text when ffmpeg has no `drawtext` (common in Homebrew builds) | the page approach, or a small native renderer piping raw frames into ffmpeg | Avoids fighting a crippled ffmpeg. |
| Captions | this kit's `video-captions` skill (confirmed installed in step 1), applied last, placed in the caption zones the layout reserved | Timed to the final soundtrack, over everything else. Designed zones beat auto-placement when the layout was built for them (`references/review-loop.md`). |

Read `references/compositing.md` for the ffmpeg recipes (window crops, rounded
masks, shadows, animated scale and position, colour handling) and
`references/page-capture.md` for the frame-steppable page contract and the
capture script.

## 4. Build it as small scripts with named settings

Lay the project out so any one change re-renders one thing:

```
project/
  raw/                   user-supplied recordings and art (never modified)
  build/
    section_<name>.py    one script per section; times, sizes, colours as constants at the top
    pages/<name>.html    frame-steppable pages for captured sections
    mix_audio.py         the soundtrack, from its sources
    join.py              sections + soundtrack -> one file
    out/                 renders, cached frames, previews
```

- Put every timing and size in named constants with a comment saying where it
  came from ("VO line 3 starts here", "user asked for subtler"). The user's
  feedback is usually one of these numbers.
- One shared frame-rate constant and frame size; everything reads them. Express
  layout relative to the frame where it's natural, so another aspect ratio is a
  re-layout of constants, not a rewrite.
- Each section script makes a fast preview by default (half size, same frame
  rate, quickest encode, its own file name) and the full-quality master with
  `--master`. Previews are for judging timing and layout; check fine detail on
  full-resolution crops.
- Add a `review.py` that renders only the named section(s), mixes the soundtrack
  on the master timeline, and lays the exact slice of it over them. A review of
  one shot then takes seconds, with timing identical to the full cut. See
  `references/review-loop.md`.
- Cache expensive work (captured frames) keyed on everything that affects it, and
  let it resume after a failure. `scripts/capture_page.mjs` keys its frames on the
  page's contents, its folder's `.html`/`.css`/`.js` files, the hash options, size
  and frame rate, and clears stale frames itself; pass `--deps` for other inputs
  (images, clips) whose changes should also invalidate it.
- Encode each section once, then join without re-encoding
  (`scripts/join_sections.py`), laying one continuous soundtrack over the whole
  thing so there are no audio seams at section boundaries.
- Keep the deliverable's encode settings in one place; see `references/delivery.md`.

## 5. Sound

Never take audio from a browser or a screen capture of your own renders. Mix it
in ffmpeg from the sources: voiceover takes, the audio inside clips (placed at the
exact times your timeline plays them), music and effects with volume curves, then
loudness-normalise. Prefer one static gain to the target (measure, then apply)
over dynamic `loudnorm`, which can reshape the balance you mixed: a bed the user
asked for at "full volume" should stay that way. `references/audio.md` covers
placement, ducking and finding when things are spoken.

## 6. Check every render before showing it

Look at it, and measure it. `scripts/check_render.py` does the common checks:

- **Contact sheets** at chosen times (each section's key moments, both sides of
  every transition) to see layout and continuity.
- **Frame strips** across a motion (every frame of a 0.5 s pop) to see its shape.
- **Full-resolution crops** of edges, corners, outlines and text.
- **Motion checks**: during an animation every output frame should differ from the
  last; after it settles, nothing should change (a still element that keeps
  changing is a bug, usually rounding — see `references/pitfalls.md`).
- **Timing checks**: when a sync point matters (a word and the thing it names), find
  both times and compare them, rather than trusting the plan.

Two of these are **required before anything reaches the user**, because scaled-down
contact sheets hide exactly these bugs:

- a settle check (`check_render.py motion` over the second after it lands) on
  **every** animation you add: a spring's tail that keeps a window wiggling
  shows up here as "changed" frames;
- a full-resolution crop of every new piece of fine detail: outlines, pointers and
  joins (a speech-bubble tail that overlaps its box instead of meeting it), small
  text.

When the user is choosing **a moment** (a still for a thumbnail, an in point, a
pose), don't pick it by arithmetic alone: show a strip of candidate frames with
their times and let them point. Times on a video player are approximate and the
content can change within a fraction of a second.

Report what you checked and what you couldn't (how motion feels, sound balance),
and ask the user to watch.

## 7. Deliver

Render the master, then derive exports (lower frame rate, other aspect ratios,
platform limits) from it. `references/delivery.md` has codec settings and the
one-line conversions.

## Reference files

Read the one that matches the step you're on:

| File | Read it when |
|---|---|
| `references/compositing.md` | Building a section in ffmpeg: crops, masks, shadows, animated transforms, colour |
| `references/page-capture.md` | Building a section as an HTML page and capturing it frame by frame |
| `references/audio.md` | Placing voiceover, clip audio and music; finding sync points |
| `references/patterns.md` | Looking for ideas: visual treatments and working habits that worked before (examples, not defaults) |
| `references/pitfalls.md` | Something looks wrong: flicker, stutter, colour shift, sync drift, hangs |
| `references/matching-a-reference.md` | The user has an existing cut to recreate, re-cut or stay consistent with |
| `references/delivery.md` | Encoding the master and exports |
| `references/review-loop.md` | Setting up fast previews and single-section review renders; caption zones; local word timings |

## Scripts

| Script | What it does |
|---|---|
| `scripts/capture_page.mjs` | Captures a frame-steppable page to PNG frames in headless Chrome, exactly one frame per time step; retries and resumes |
| `scripts/page_template.html` | A minimal frame-steppable page to start from (the `__ready` / `__seek(t)` contract, seeded randomness, video seeking) |
| `scripts/mg.py` | Python helpers for ffmpeg sections: probing, rounded-rectangle masks and soft shadows, damped-spring expressions, standard encode arguments |
| `scripts/join_sections.py` | Joins section files without re-encoding and lays one soundtrack over them |
| `scripts/check_render.py` | Contact sheets, frame strips, crops, and motion checks (which frames in a span changed) |
