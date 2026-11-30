# Encoding and exports

## Sections and master

Encode each section once with high-quality H.264, then join without re-encoding:

```
-c:v libx264 -crf 16 -preset medium -pix_fmt yuv420p
-colorspace bt709 -color_primaries bt709 -color_trc bt709 -color_range tv
-c:a aac -b:a 256k
```

End each graph with the BT.709 conversion and `setparams` tags from
`compositing.md`, or the primaries and transfer tags may be missing.

CRF 16–18 is visually lossless for screen content; lower is larger. Use `-preset
veryfast` and half resolution for previews. If a later step must re-encode the
whole video (burning in captions), that's one more generation; keep it high quality
(CRF ≤ 17, `slow`).

An editing or archival master that someone may grade or re-cut: ProRes 422 HQ
(`-c:v prores_ks -profile:v 3`) or, with transparency, ProRes 4444
(`-profile:v 4 -pix_fmt yuva444p10le`).

## Exports from the master

- Lower frame rate: `ffmpeg -i master.mp4 -vf fps=30 -c:a copy out-30fps.mp4`
  (re-encode with the settings above; `fps` drops frames evenly).
- Other aspect ratios: these need layout decisions (crop, reframe, re-place
  captions), not just a crop. Plan them in step 1; ideally render each as its own
  set of sections from the same constants with a different frame size.
- Platform limits change; check the target's current upload specs (size, length,
  bitrate) rather than assuming.
- `-movflags +faststart` for files that will be streamed or previewed on the web.
