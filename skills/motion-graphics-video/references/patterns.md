# Patterns that have worked

These are examples from past videos, to borrow from or to spark ideas. None of them
is a default: the look and motion of each video come from its user.

## Visual treatments

**Window card.** A recorded app or browser window cropped tight, with its own
rounded corners and a soft drop shadow over a new background (gradient, brand
colour, blurred texture). It makes a screen recording look like a designed
object, hides the desktop clutter, and lets the window move independently of its
content. Variations: no shadow and a thin outline; device frames; tilt.

**Pop-in.** An element scales up from slightly smaller (85–95%) with a quick fade
and a gentle spring overshoot. Reads as playful and light. Keep the overshoot small
for UI; let it settle in well under a second, and make sure it actually stops.

**Push or slide.** A full-frame card (a title) slides away to reveal the next
section underneath, accelerating as it leaves (ease-in). Clear hand-off between
sections without a cut.

**Hold, then fade.** Long footage sections often need no motion at all: the
window just sits there while the voice talks. Restraint reads as confidence; add
motion where the narration changes subject.

**Docking.** Two windows side by side (the product next to the thing it works
alongside) tell the "fits into your workflow" story without words. Let them arrive
one after the other.

**Comic panel and speech bubble.** Generated clips in a bordered, slightly tilted
panel with a typed "prompt" bubble beside them: a way to show input → output.
Typing with uneven, human timing (faster inside words, a beat after commas) feels
far more natural than a constant rate.

**End card.** Logo, a row of small characters or features popping in one after
another (staggered by under 0.1 s), a short tagline, then the call to action, which
holds still so it can be read. Things that move invite the eye; things meant to be
read should stop moving.

**Captions as a layer.** Word-by-word captions, highlight on the spoken word,
placed where they cover the least important part of each shot and moving only at
cuts. Showing all words of a phrase (rather than revealing them one at a time)
reads better.

## Process habits

- **Measure, don't eyeball.** Find window bounds, clip offsets and sync points by
  measuring pixels and audio. It's faster than iterating by eye and the numbers go
  straight into constants.
- **Prove a risky technique small first.** Before a five-minute capture, render two
  seconds and check every frame. Before a full section, render the one frame where
  the design is most likely to break.
- **One change per round.** When the user says "subtler" or "a bit smaller", change
  that one thing, re-render, and show it. Many small rounds beat one big one.
- **Show options as frames, not words.** For a design question, render two or three
  stills or a short strip.
- **Keep the old render** next to the new one when trying an alternative, so the
  user can compare.
- **Never overwrite sources.** Outputs go in their own folder with clear names.
- **Separate the slow from the fast.** Cache captured frames and masks; re-encodes
  and joins should take seconds.
- **Say what you can't see.** Motion feel, timing against speech and sound balance
  need the user's eyes and ears.
