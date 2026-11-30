# Motion graphics as frame-steppable pages

For designed sections (titles, panels, typed text, end cards), build an HTML page
and capture it one exact frame at a time. You get real layout and typography, CSS
and the Web Animations API, and video elements, without any real-time playback, so
no frame can be dropped or doubled.

## The contract

A capturable page defines two things on `window`:

- `__ready`: a promise that resolves once fonts, images and video metadata are
  loaded.
- `__seek(t)`: an async function that puts the whole page into its state at `t`
  seconds and resolves once that state is drawn.

`scripts/capture_page.mjs` loads the page, awaits `__ready`, then for each frame
calls `__seek(n / fps)` and takes a screenshot. `scripts/page_template.html` is a
minimal working page to copy.

## Writing `__seek`

The page must be a pure function of `t`. Everything that normally runs on timers
has to be derived from `t` instead:

- **Animations**: create every Web Animation up front with its `delay` set to its
  moment on the timeline, then in `__seek` pause all of them and set
  `currentTime = t*1000`: `for (const a of document.getAnimations()) { a.pause(); a.currentTime = t*1000; }`.
  This also catches CSS animations and transitions, but only those that exist when
  you call it, so apply any class changes for time `t` first and flush style
  (`getComputedStyle(document.body).opacity`).
- **Exits and entrances on one element**: give the exit `fill: 'forwards'` (not
  `'both'`), or its first keyframe overrides the entrance before the exit begins.
- **Looping motion** (a bob, a pulse): an `iterations: Infinity` animation whose
  `delay` is when it starts; offset its phase with `iterationStart` rather than a
  negative delay. If the original was CSS `@keyframes`, put the easing on each
  keyframe: an `easing` in the options applies across the whole iteration.
- **Anything sequential** (typing, counters, staggered reveals): precompute the
  schedule (character k appears at time T_k), then render the state for `t`. For a
  human feel, use randomness from a seeded generator, so every render is the same.
- **Video**: hold it paused and set `currentTime` for `t`, then wait for `seeked`.
  Aim at the *middle* of the source frame: `(floor(vt*fps)+0.5)/fps`. A time exactly
  on a frame boundary can round either way and show the wrong frame.
- **Before resolving**, wait two `requestAnimationFrame`s so the new state is
  painted before the screenshot.

Make timings configurable from the URL hash (`#lead=0.5&hold=4`) so the build script
can line the page up with the rest of the video without editing it, and so a change
of timing changes the cache key.

## Capturing

```
node scripts/capture_page.mjs page.html 0 9.3 out/frames/intro --fps 60 --size 1920x1080 --dpr 1 --hash 'lead=0.2'
```

- `--size` is the CSS viewport and `--dpr` the pixel ratio. Output pixels are size ×
  dpr. They matter for layout: anything sized in `px` or capped with `clamp()`/`min()`
  looks different at 1280×720 @2x than at 2560×1440 @1x, even though both make
  2560×1440 frames. Pick the viewport the design was made for.
- Capture writes PNGs and skips frames already on disk, so a failed run resumes.
  A frame that doesn't settle in time is retried and the page's `__state()` (if you
  define one) is logged.
- Expect roughly 0.3–0.6 s a frame at 1440p. Capture once, cache the frames keyed on
  the page contents, its hash options, size and frame rate, and re-encode freely.
- Encode the frames with the frame rate as the input rate:
  `ffmpeg -framerate 60 -i f%05d.png ...` plus the colour arguments from
  `compositing.md`.
- Chrome needs `--allow-file-access-from-files` to load local fonts, images and
  video from a `file://` page (the script passes it). Point asset URLs at absolute
  `file://` paths.

## Sandbox note

Headless Chrome often won't start inside an agent's command sandbox (mach-port and
socket errors). Run the capture outside it if your environment allows, and say so.
The debugging port binds to 127.0.0.1 only.

## Sound

The page is captured silently. Mix any sound its videos carry from the clip files,
at the times the page shows them (`audio.md`).
