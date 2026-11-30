# Pitfalls and their fixes

Symptoms first. Each of these has happened.

| Symptom | Cause | Fix |
|---|---|---|
| An element "pulses" or shimmers long after its animation should have ended | Animated `scale` steps in whole pixels; a spring's tiny tail keeps crossing a rounding boundary | Round instead of truncate, use even layer sizes, snap the value to exactly 1 once it's within half a pixel (`compositing.md`) |
| A settled, still element is slightly soft | It's always being resampled (odd size, or a scale a hair under 1) | Even sizes; scale exactly 1 at rest |
| Motion added in a 60 fps render only updates 30 times a second | The animated branch was still at the source's 30 fps | `fps=60` on the branch before `eval=frame` filters |
| Regular stutter in a capture of a live app | Real-time screencast in headless Chrome drops and doubles frames; it isn't GPU or load | Don't capture live apps in real time: use the user's recording, or a frame-steppable page |
| Captured page shows the wrong video frame now and then | Seek times fall exactly on frame boundaries | Seek to the middle of the source frame |
| Captured page "hangs" on an early frame after many frames | A timeout helper that never clears its timer fires later for a frame that already finished | Clear timers when the race resolves (`capture_page.mjs` does) |
| Page timers don't run during capture | Using Chrome's virtual time, which pauses `setTimeout` | Don't depend on page timers: derive everything from `t` in `__seek` |
| Colours slightly off (oranges too yellow, greens shifted) | BT.601 conversion and/or untagged BT.709 output | Explicit BT.709 matrices in and out, and tag the file (`compositing.md`) |
| `ffprobe` shows primaries/transfer `unknown` despite `-color_primaries bt709` | The output flags were dropped | End the graph with `setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv` |
| Video starts a frame late against audio after joining | The concat demuxer keeps the first section's encoder delay as a start offset | `-bsf:v setts=pts=PTS-STARTPTS:dts=DTS-STARTPTS` when joining (`join_sections.py` does) |
| Layout of a captured page looks different from the browser preview | Different CSS viewport or pixel ratio; `px` and `clamp()` caps behave differently | Capture at the viewport the design targets (`page-capture.md`) |
| Sound in a captured section is out of sync | Audio taken from elsewhere than the clip's own timeline position | Place clip audio from the same timing constants the page uses (`audio.md`) |
| ffmpeg can't open a recording ("moov atom not found", detected as captions) | It's an editor's private capture format | Ask the user for a plain, unedited export |
| `drawtext` not found | ffmpeg built without it | Put text in a captured page or a native renderer (`compositing.md`) |
| Headless Chrome won't start in the agent sandbox | Sandbox blocks its mach ports and sockets | Run that command outside the sandbox, and say so |
| 24 fps clips judder slightly at 30 fps | 24→30 pulldown repeats one frame in five | Expected. Render at 60 (repeats are evenly spread) or match 24 where the clip dominates |
| Strings in a filter graph break | Commas and colons in expressions | Quote expressions with `'…'` inside the graph, and build the graph in Python, not shell |
