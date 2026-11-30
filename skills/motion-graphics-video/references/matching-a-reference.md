# Working from an existing cut

Sometimes there is a finished video to recreate in code, re-cut, update, or stay
consistent with. That's the easy case: measure it, and the measurements become your
constants. (Usually there is no reference, and these numbers come from the user's
direction instead; see SKILL.md step 1.)

## What to measure

- **Section boundaries**: hard cuts show up with `ffmpeg -vf "select='gt(scene,0.2)',showinfo"`.
  Slides and fades don't; find them by tracking a region's mean brightness or an
  element's edge per frame.
- **Where each source starts**: match a small downscaled grey crop of the reference
  against the source frame by frame (minimum mean absolute difference over a 5–10 s
  window). The best offset gives `ref_t = source_t + offset`; check a few points
  later to confirm there's no drift.
- **Where each audio take sits**: cross-correlation (`audio.md`).
- **Positions and sizes**: scan rows and columns of a still for the element's edges
  against the background. Compare with the source's bounds to get the scale.
- **Motion curves**: track an edge per frame through a move, then compare its shape
  with candidate curves (linear, ease-in `u^k`, spring) to find the one in use.
- **Layout of web-based graphics**: if text in a captured page is the wrong size
  relative to the reference, the reference was probably recorded at a different
  CSS viewport or pixel ratio. Work out which from a capped size (a `clamp()`
  maximum, a `px` border).

## What to watch for

- References recorded in real time carry real-time quirks: a clip that started a
  quarter-second after its panel appeared, timers that ran slightly uneven. If the
  reference soundtrack is reused, keep those quirks so sound stays in sync, as named
  settings ("clip lag, as recorded"), and remove them when the audio is rebuilt.
- An edited take (gain far from 1, weak correlation peak) means the reference audio
  isn't just the takes. Reusing its finished mix is a fine stopgap; say so.
- Compare side by side at several times per section, not just one, and report the
  remaining differences in numbers ("hand-off 30 ms early").
