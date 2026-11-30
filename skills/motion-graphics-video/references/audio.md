# The soundtrack

Build the soundtrack from its sources in one ffmpeg command (a `mix_audio.py`),
then lay it over the joined video. Never record sound from a browser or from your
own renders: the sources are better and their timing is known.

## Placing things

- **Voiceover takes**: `adelay=MS:all=1` each take to its start time, `amix` them
  with `normalize=0` (otherwise amix lowers every input).
- **Sound inside clips** (an app recording's UI sounds, a generated clip's audio):
  use the clip file's own audio, delayed to the moment your timeline starts showing
  the clip. If a page plays the clip `lag` seconds after its panel appears, the
  audio starts then too. Trim with `atrim` and fade the tail (`afade=t=out`) if the
  clip leaves the screen early.
- **Music**: trim, fade in and out, and duck it under speech: either a volume curve
  (`volume='expr':eval=frame`) around the known speech times, or
  `sidechaincompress` keyed from the voice.
- **Effects** (whooshes, pops): place them at the frame their motion starts; take
  the time from the same constant the animation uses, so they can't drift apart.
- Finish with `loudnorm` (about −16 LUFS integrated for web and social, −14 for some
  platforms) and a true-peak limit.

## Letting the voice drive the picture

When narration exists, find when each line (or key word) is spoken and build the
shot list from those times:

- **Word timings**: a speech-to-text service with word timestamps (Amazon
  Transcribe, Whisper). The captions step needs these anyway. These cost money or
  setup; ask first.
- **Cheaper, coarse**: silence detection (`silencedetect=n=-35dB:d=0.3`) gives the
  gaps between lines, often enough to place sections.
- Put the resulting times in the shot list and in each section's constants
  ("logo lands on 'today'"), not as magic numbers.

## Finding where a known sound is

To find where a take or clip sits inside a longer mix (to line up with an existing
cut, or to check sync), cross-correlate them: decode both to mono 8 kHz PCM
(`-ac 1 -ar 8000 -f s16le`) and take the peak of the FFT cross-correlation. The
peak's position is the offset; the least-squares gain at that offset tells you how
loud it was mixed. A weak peak means the take was edited or processed.
