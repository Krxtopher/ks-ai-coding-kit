# Compositing footage in ffmpeg

Recipes for sections built as ffmpeg filter graphs. Write each section as a small
Python script that assembles the graph from named constants and runs ffmpeg once;
`scripts/mg.py` has helpers for the repetitive parts.

## Contents
- Measuring the region you need
- Crops, masks and shadows (a "window card")
- Animating: expressions, per-frame scale, anchoring
- Springs and other easing
- Frame rate
- Colour
- Text

## Measuring the region you need

Screen recordings contain more than you want (desktop, menu bar, other windows).
Find the exact pixel bounds of the part you'll use instead of guessing:

1. Grab a frame as raw RGB: `ffmpeg -ss 3 -i rec.mov -frames:v 1 -pix_fmt rgb24 f.ppm`
   (PPM is trivial to read in plain Python; no imaging library needed).
2. Sample the background colour away from the content, then scan a middle row and a
   middle column for where pixels stop matching it. Shadows blur the edge on
   coloured desktops; use a stricter threshold, or find the window's own title bar
   (a run of dark pixels) on a row just inside the top edge.
3. Crop a few pixels *inside* the measured edge so no desktop or native corner
   pixels survive, then draw your own corners (below).

Probe a frame from late in the recording too: windows sometimes move.

## Crops, masks and shadows (a "window card")

To present a recorded window as a clean card over a new background:

1. `crop=W:H:X:Y` the window, optionally `scale` it to its on-screen size
   (`flags=lanczos` for downscales).
2. Make an antialiased rounded-rectangle mask once, as a PNG, with `geq` and a
   signed-distance expression; `alphamerge` it onto the footage.
   `mg.rounded_mask(w, h, radius, path)` does this.
3. Make a soft shadow once: pad the mask, `gblur` it, scale its alpha, merge onto
   black. `mg.soft_shadow(mask, pad, blur, opacity, path)`.
4. `overlay` the shadow, then the window, on the background. Offset the shadow a
   few pixels down for a light-from-above look.

Making masks and shadows as stills (rather than per frame) keeps renders fast.
Corner radius, shadow size, softness and offset are design choices: ask, or show
two options.

## Animating

Most ffmpeg filters that place or fade things accept expressions in `t` (seconds):

- Position: `overlay=x='expr':y='expr':eval=frame`
- Fade: `fade=t=in:st=S:d=D:alpha=1` (on an RGBA stream) for simple linear fades.
- Scale: `scale=w='expr':h='expr':eval=frame` — this re-evaluates the output size
  every frame. Feed it a layer that already contains everything that should scale
  together (window + its shadow), so they stay in step.

**Anchoring a scale.** To grow a layer about a point (its centre, a corner), set the
overlay position from the scaled size: with `w`/`h` the scaled layer size and
`lw`/`lh` its unscaled size, a window at final position `(X, Y)` and size
`(Wn, Hn)` placed inside the layer at offset `(p, p)` stays centred with
`x = X + Wn/2 - (p + Wn/2) * w/lw` (and the same for `y`).

**Scale changes in whole pixels.** Animated scale steps in integer sizes, so:
- round (not truncate) the expression: `2*round(lw*S/2)`;
- make the layer's unscaled size even, so scale 1 is exactly the original size;
- snap the scale to exactly 1 once the motion is under half a pixel. Without this
  a spring's invisible tail keeps toggling the size by a pixel forever, which reads
  as pulsing. `mg.spring_expr(..., settle_px=0.5, size=...)` builds this in.

## Springs and other easing

A damped spring gives motion that overshoots and settles. As an ffmpeg expression
for a value going from `a` to 1, with `tau` the time since the motion started:

```
1 - (1-a) * exp(-z*w*tau) * (cos(wd*tau) + (z*w/wd) * sin(wd*tau))
w = 2*pi*frequency,  wd = w*sqrt(1-z^2),  z = damping ratio (0 < z < 1)
```

Frequency sets how fast it oscillates, damping how quickly it settles (around 0.5
is lively, 0.8 barely overshoots). Wrap `tau` in `max(tau,0)` so it holds before it
starts. Other curves are easy too: ease-in `pow(u, k)`, ease-out `1-pow(1-u, k)`
with `u = clip((t-start)/duration, 0, 1)`. Choosing curves and their constants is a
design decision; render a short strip of two or three options when the user is
unsure.

## Frame rate

- Set every looped still input with `-loop 1 -framerate FPS`, and the output with
  `-r FPS`.
- Convert footage to the working rate (`fps=FPS`) *before* any per-frame animation
  on it. A 30 fps branch animated with `eval=frame` only changes 30 times a second,
  even in a 60 fps output.
- Clips at 24 fps shown at 30 or 60 repeat frames in a fixed pattern; that's
  expected, not a bug.

## Colour

ffmpeg's RGB↔YUV conversions default to the older BT.601 matrix and often leave the
output untagged, which shifts colours (oranges and skin tones visibly) in players
that assume BT.709 for HD.

- Read YUV sources with `scale=in_color_matrix=bt709:in_range=tv` (if they are
  BT.709, as most HD/UHD footage is: check with `ffprobe`).
- Convert the final RGB composite and tag it at the end of the graph:
  `scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv`
  (`mg.BT709_OUT`). The `setparams` step matters: the `-color_primaries` and
  `-color_trc` output flags on their own are often silently dropped, leaving only
  the matrix tagged. Check with
  `ffprobe -v error -select_streams v -show_entries stream=color_space,color_primaries,color_transfer -of csv=p=0 out.mp4`
  (expect `bt709,bt709,bt709`).

`mg.encode_args()` adds the matching output flags as a belt-and-braces measure. When you compare colours by sampling pixels,
decode with the same matrix, or the comparison itself is wrong.

## Text

Many ffmpeg builds (Homebrew's included) have no `drawtext` or `libass`. Rather
than fight that, put text in a captured page (`page-capture.md`), or render it with
a small native program that writes raw BGRA frames to ffmpeg's stdin
(`-f rawvideo -pix_fmt bgra -s WxH -r FPS -i -`) and overlay it with
`overlay=format=auto` (premultiplied alpha: `overlay=alpha=premultiplied`).
