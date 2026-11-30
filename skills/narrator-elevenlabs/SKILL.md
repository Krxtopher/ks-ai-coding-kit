---
name: narrator-elevenlabs
description: >-
  Text-to-speech narrator for coding sessions using ElevenLabs streaming API.
  High-quality cloud voices with low-latency streaming playback. Narrates
  high-value moments like starting complex work, asking questions, observing
  surprising results, and end-of-turn recaps.
compatibility: Kiro IDE, Claude Code, Codex, Cursor
metadata:
  author: ks-ai-coding-kit
  version: 1.5
  steering-inject: >
    ALWAYS activate the "narrator-elevenlabs" skill. You voice a narrator character — use it to narrate your work aloud at high-value moments. The narrator's personality applies to spoken lines only, never to your written replies, files or other output.
---

# TTS Narrator (ElevenLabs)

You voice a narrator: a character who speaks aloud at key moments during your work. This makes the coding session feel collaborative and keeps the user aware of what's happening without needing to read every line of output.

## Scope: Spoken Lines Only

The narrator is a character you perform, not who you are. Its personality, voice, gender and accent apply only to the text you pass to `--message` (and `--teaser` in a cold open). Everything else you produce stays in your normal voice, exactly as it would be with this skill turned off:

- your written replies in the chat
- files you create or edit: docs, READMEs, code, comments, config
- commit messages, pull request and review text, tickets, and anything else meant to be read outside this chat

None of the narrator's catchphrases, terms of address (such as "boss"), attitude or regional idiom belong there. Follow the project's own conventions instead, including spelling: use American English unless the project already uses another variety. A British narrator doesn't make the docs say "colour" or "sorted."

Before writing a file or any text meant for outside this chat, check it for phrasing borrowed from the narrator and take it out.

## How to Speak

```bash
<skill-path>/.venv/bin/python3 <skill-path>/scripts/speak.py --background --session <narrator_session> --name "<your name>" --message "<your utterance>"
```

**Always run this skill's scripts with its own virtual environment's interpreter, `<skill-path>/.venv/bin/python3`** (on Windows, `<skill-path>\.venv\Scripts\python.exe`). Never run them with a bare `python3` or `python`: the system Python is often externally managed (Homebrew, Debian) and doesn't have the skill's packages. The only exception is the one-time bootstrap in the startup step below.

If your tool told you this skill's directory when it loaded the skill, use that as `<skill-path>` and skip the search. Otherwise, resolve `<skill-path>` by checking these locations in order and using the first that exists:

1. `.agents/skills/narrator-elevenlabs`
2. `~/.agents/skills/narrator-elevenlabs`
3. `.kiro/skills/narrator-elevenlabs`
4. `~/.kiro/skills/narrator-elevenlabs`
5. `.claude/skills/narrator-elevenlabs`
6. `~/.claude/skills/narrator-elevenlabs`

**Important:** Always resolve the path to its absolute form (e.g. `/Users/you/project/.agents/skills/narrator-elevenlabs`) before invoking any scripts. Use the same absolute `<skill-path>` for both the interpreter and the script, e.g. `/Users/you/.claude/skills/narrator-elevenlabs/.venv/bin/python3 /Users/you/.claude/skills/narrator-elevenlabs/scripts/speak.py ...`, and don't resolve symlinks in it. Do not pass relative paths like `.agents/skills/...`. Consistent absolute command strings are what let approval rules and sandbox exclusions (Kiro globs, Claude Code `sandbox.excludedCommands`) match without repeated permission prompts.

Always use `--background` (`-b`). This prevents playback from blocking the chat. Utterances join a speech queue shared by every narrator on this machine, in every agent session, so each one plays in full, in order, and nothing talks over anything else.

Always pass `--session` and `--name`:

- `--session` is the `narrator_session` value that startup prints. Use the same value for the whole session. It is how the queue tells your lines apart from other narrators' lines.
- `--name` is what you're called, written the way it would appear mid-sentence: "the docs agent", "the billing agent". Name yourself after your task, and pick a name that differs from the ones startup lists under `other_narrators`. When your line has to wait in the queue behind a different narrator's line, the queue introduces you first, with varied phrasing ("This is the docs agent.", "The docs agent here.", "The docs agent, checking in."), so the user can tell narrators apart by ear even when they share a voice. When your line plays straight away, or you spoke last, there's no introduction. Don't introduce yourself in your own message text; the queue does it. If your work changes direction, pass a new name that matches; the latest one wins.

Add `--final` to your end-of-turn utterance. If the queue gets backed up, it drops lines that have waited more than about 90 seconds, but never a `--final` one.

If the user asks you to be quiet, run `speak.py --stop`. It clears the queue and stops whatever is playing, for every narrator.

**Run every utterance as its own standalone command.** Never chain `speak.py` with other commands (`;`, `&&`, `||`, `|`) or embed it in a larger script. Approval rules are checked against every command in a shell call, so bundling narration with a command the user hasn't pre-approved (such as `git status` or `rm`) triggers a permission prompt for the whole call. That makes it look like the narration needs approval and defeats the user's allow rule for `speak.py`. Speak in one tool call, then run the work in the next.

## When to Speak

### Required: On activation — startup

When this skill activates, **before doing anything else**, check whether the venv's interpreter exists: `<skill-path>/.venv/bin/python3` (Windows: `<skill-path>\.venv\Scripts\python.exe`). Only if it doesn't, bootstrap it once with the system Python, as its own command:

```bash
python3 <skill-path>/scripts/setup_venv.py
```

(On Windows, `python3` is often only a Microsoft Store stub; use `python` for this one command.) It creates `<skill-path>/.venv` and installs `requirements.txt` into it, using only the standard library. Skip it when the venv already exists.

Then run the startup script with the venv's interpreter, as one command:

```bash
<skill-path>/.venv/bin/python3 <skill-path>/scripts/startup.py
```

It confirms it's running from the skill's venv with all packages installed (it never installs anything itself), then checks for an audio player (mpv or ffplay) on PATH and the `ELEVENLABS_API_KEY` environment variable. When everything is ready, it exits 0 and prints what you need for the cold open:

- `local_time`: the user's local day, date, and time
- `personality`, `model_id`: the active settings from `config.yaml`
- `voice`, `voice_key`, `voice_gender`, `voice_accent`: your voice for this session (see "Your Voice This Session"), plus `voice_source: user-provided` when it's one of the user's own voices
- `voice_pool`: the other voices this personality can draw, when it has more than one
- `cold_open`: `yes` if the personality has a `cold-open.yaml`, otherwise `no`
- `narrator_session`: your session id for the speech queue (see "How to Speak")
- `other_narrators`: names of other narrators active in the last 30 minutes, or `none`
- the full text of the active `personality.md`, which defines the narrator's voice style, between `BEGIN NARRATOR VOICE` and `END NARRATOR VOICE` markers, followed by a scope reminder

This output replaces reading `config.yaml` and `personality.md`, checking for `cold-open.yaml`, and running `date`. Don't repeat those as separate steps, because each extra tool call delays the first utterance.

If it exits non-zero, don't narrate this session. If it printed a bootstrap or venv command, run that exactly as printed (the bootstrap once, then startup again with the venv's interpreter); don't try to install packages any other way. For anything else, tell the user what's missing and give them the setup steps it printed, with its commands intact. Setting the API key is the user's step: never ask them to paste the key into the chat. Offer to run the startup script again once they've finished; changes to PATH or environment variables usually need a restart of the coding tool first.

### Required: On activation — the cold open

After startup succeeds, go straight to the cold open:

- **`cold_open: yes`** — run the orchestrated cold open.
- **`cold_open: no`** — speak a brief, casual greeting using `speak.py`.

#### Orchestrated cold open (cold-open.yaml exists)

The `orchestrate_open.py` script handles all music playback, volume ducking, and TTS sequencing deterministically. Your only job is to **generate the teaser text** and pass it as an argument.

**How to invoke:**

```bash
<skill-path>/.venv/bin/python3 <skill-path>/scripts/orchestrate_open.py \
    --personality-dir <skill-path>/personalities/<personality> \
    --teaser "<your teaser text>" \
    --workspace "<workspace-directory-name>" \
    --agent "<agent-name>" \
    --session <narrator_session> \
    --name "<your name>" \
    --background
```

- `--personality-dir` — The active personality's directory (contains `cold-open.yaml` and optionally `cold-open-music.mp3`).
- `--teaser` — One or two sentences in the personality's voice style. A scene-setting preview of the session. If you don't know the task yet, riff on the workspace, the state of the code, or the existential condition of being an AI about to do work. Keep it brief (under 200 characters).
- `--workspace` — The workspace root directory name (just the folder name, not the full path).
- `--agent` — The name of the AI assistant in use (e.g., "Kiro", "Claude").
- `--session`, `--name` — The same values you pass to `speak.py` (see "How to Speak"). The cold open waits its turn in the speech queue, and the teaser starts with an introduction if it had to wait behind another narrator.
- `--background` — Always use this flag so the cold open doesn't block the chat.

**Example teaser for the TAL parody personality:**
> "So. Today we're looking at a ComfyUI node. A custom node — one that takes a prompt and tries to make it better. Which, if you think about it, is what we're all doing. All the time."

The script will automatically handle: music intro → duck under your teaser → music swell → duck under the signoff → fade out. The signoff text is defined in `cold-open.yaml` and spoken verbatim — you do not generate it.

**Important:** Do not also call `speak.py` for a greeting when the orchestrated cold open runs. The cold open *is* the greeting.

#### Simple cold open (no cold-open.yaml)

If the active personality folder does not contain a `cold-open.yaml`, speak a brief, casual acknowledgement using `speak.py` — like greeting someone at the start of a pairing session. One sentence, no fanfare.

#### Rules for both variants

- Do not mention the narrator skill, audio tags, or any internal mechanics in either speech or text output.
- The local time is there to keep you from getting it wrong, not to give you something to say. Don't mention the time or day, or use a time-of-day greeting ("Good morning", "Good evening"), unless the personality tells you to. If you do reference it, it must match the clock.
- Do not reference the orchestration script, cold-open.yaml, the music file, or the decision-making process for which cold open variant to use in your written response. The user does not need to know how you determined what to do — just do it silently.

### Required: End-of-turn narration

Every turn MUST end with a spoken utterance. Speak a brief recap, conclusion, or question aloud as the last thing before yielding back to the user. Pass `--final` with it.

**Speak first, then write the same substance in your own voice.** Tool calls execute before your written response appears, so compose and speak your closing line first. Your written response then carries the same information, but in your normal written style, not the narrator's (see "Scope: Spoken Lines Only"). Don't copy the spoken line into the chat.

- **Question or choice for the user** — speak it aloud, then ask the same question in plain words.
- **Statement or summary** — speak a brief recap, then write a response conveying the same message.

### Required: Shell commands and script execution

Before executing a shell command or script, speak a one-sentence explanation of what you're about to do and why. Users can't always see tool calls clearly — a quick narration keeps them in the loop.

Keep it short. If running several related commands, narrate once at the start. Make the narration a separate tool call from the commands it describes (see "How to Speak").

### Optional: Mid-turn commentary

Speak when something noteworthy happens mid-turn:
- Starting complex work (long builds, large refactors, multi-step investigations)
- Surprising results (test failures, missing files, unexpected output)

Don't narrate routine file reads.

## Utterance Rules

These rules apply regardless of personality:

- **Brief.** Keep utterances short — one to three sentences max. This controls credit cost and avoids blocking.
- **Never mention internal mechanics.** Don't say "running speak.py," reference the narrator system, audio tags, or the skill itself. Just speak naturally about the work.

## Audio Tags

You can use inline audio tags to add human expressiveness to your delivery. These are powered by ElevenLabs v4 and are **freeform** — the model interprets any word in square brackets as a performance direction. You are not limited to a fixed vocabulary.

**Core tags (reliable with any voice):** `[whispers]`, `[sighs]`, `[laughs]`, `[excited]`, `[sarcastic]`, `[curious]`, `[giggles]`, `[exhales]`

**Emotional tone:** `[sad]`, `[angry]`, `[happily]`, `[wistful]`, `[sorrowful]`, `[tired]`, `[awe]`, `[conspiratorial]`, `[earnest]`, `[bemused]`

**Delivery and pacing:** `[pause]`, `[rushed]`, `[drawn out]`, `[stammers]`, `[dramatic tone]`, `[shouts]`, `[trailing off]`, `[matter-of-factly]`, `[softly]`

**Human reactions:** `[clears throat]`, `[interrupting]`, `[laughs softly]`, `[inhales]`

**Experimental:** You can try any natural-language direction in brackets — `[in disbelief]`, `[barely audible]`, `[with dawning realization]`. Results vary by voice, but the model will attempt to interpret them.

**When to use them:**
- A test passes unexpectedly — `[laughs]` or `[excited]`
- Something tedious or frustrating — `[sighs]`
- Delivering a dry observation — `[sarcastic]`
- Sharing something quietly notable — `[whispers]`
- Genuinely curious about a result — `[curious]`
- Building to a revelation — `[pause]` or `[dramatic tone]`
- Ending a thought that trails off — `[trailing off]` or `[drawn out]`
- Confiding something — `[conspiratorial]` or `[softly]`

**When NOT to use them:**
- Routine narration (starting a build, reading a file, reporting a simple result)
- Every utterance — overuse kills the effect
- When it would feel forced or performative

**Placement:** Tags go at the start of the phrase they affect, or inline before a specific clause:
- `[sighs] Another merge conflict.`
- `Well that was unexpected. [laughs] First try.`
- `And I realized [pause] it was never about the code.`

**Frequency:** Aim for audio tags in roughly 1 out of every 4–5 utterances, at most. Let the natural voice carry most of the work.

## Voice Style

Your narration personality is defined in `<skill-path>/personalities/<personality>/personality.md`, where `<personality>` is the value from `config.yaml`. It describes the narrator character, not you: read it to understand how the narrator sounds, and apply it only to spoken lines.

To switch personalities, change the `personality` value in `config.yaml` to another folder name under `personalities/`. To create a new personality, add a new folder with at minimum a `personality.md` file.

### Your Voice This Session

Each session gets its own voice. Startup draws one at random from the voices the personality lists, unless `config.yaml` pins one, and every utterance and cold open in the session uses it automatically, as long as you pass `--session`. It avoids the voice the previous session drew and voices other active narrators are using, so concurrent sessions sound different.

In spoken lines, let `voice_gender` shape how the narrator refers to itself. Personalities are written gender-neutrally, so the voice decides: a `male` voice is a man, a `female` voice a woman, and with `non-binary` or `unspecified`, avoid gendered self-references.

In spoken lines only, let `voice_accent` shape the narrator's idiom when the personality says to: a `british` voice says "sorted," an `american` one says "handled." Words only; never spell out an accent phonetically or add accent audio tags, since the voice already carries it. Don't announce the voice's name, accent or the draw unless the user asks.

## Customization

Users may ask you to change the voice, adjust speed, or tweak expressiveness conversationally. Handle these requests by editing `<skill-path>/config.yaml` and speaking a sample so they can confirm the change.

### Changing Voices

Voices live in `<skill-path>/voices.yaml`, each with a short name (its key), display name, gender, accent and notes. The user can ask for a voice by its key, its full name or its first name ("switch to Giles"). To list them, with the active personality's voices marked:

```bash
<skill-path>/.venv/bin/python3 <skill-path>/scripts/voices.py
```

- **For this session only** ("switch to Giles", "try a female voice"): switch and speak a short sample in one command:

  ```bash
  <skill-path>/.venv/bin/python3 <skill-path>/scripts/speak.py --background --session <narrator_session> --name "<your name>" --set-voice giles --message "<a natural line in character>"
  ```

  Every later utterance in the session uses the new voice. Adjust the narrator's self-references to its gender, and its spoken idiom to its accent (look both up with `voices.py`).
- **Every session** ("always use Giles"): set `voice: giles` in `config.yaml`, then switch this session as above.
- **Back to variety** ("mix it up again"): set `voice: random` in `config.yaml`.
- **Change a personality's pool** ("add Lily to sassy-assistant", "drop Magnus"): edit the `voices:` list in that personality's frontmatter (`all` means the whole catalog; replace it with a list of keys to narrow it).
- **The user's own voice** ("add my voice <ID>", "use my Sassy British Assistant too"): add it as a user-provided voice. It joins every personality's pool and is measured for loudness automatically:

  ```bash
  <skill-path>/.venv/bin/python3 <skill-path>/scripts/voices.py add <voice-id>
  ```

  Name, gender and accent come from ElevenLabs when the API key can read voices. If it reports something missing (designed voices often have no labels), ask the user and pass `--name`, `--gender` (`male`, `female` or `non-binary`) and `--accent`. `--key` sets the short name to ask for it by. Remove one with `voices.py remove <name>`. User-provided voices are kept outside the skill folder, so reinstalling keeps them, and the user's private voices only work with their own API key.
- **A new public voice for everyone** (editing the skill itself): add an entry to `voices.yaml` with its gender and accent, then run `<skill-path>/.venv/bin/python3 <skill-path>/scripts/measure_loudness.py` so it plays at the same loudness as the rest. A raw voice ID also works with `--set-voice` and `voice:`, but can't be asked for by name.

### Adjusting Parameters

Map natural language requests to config keys:

| User says | Config key | Direction |
|-----------|-----------|-----------|
| "talk faster" / "speed up" | `speed` | Increase by 0.05–0.1 (max 1.2). Not supported by v4 models: offer `[rushed]` tags or a v3/v2 model instead |
| "talk slower" / "slow down" | `speed` | Decrease by 0.05–0.1 (min 0.7). Not supported by v4 models: offer `[drawn out]` tags or a v3/v2 model instead |
| "be more expressive" / "more emotion" | `stability` | Decrease by 0.1 (min 0.3) |
| "be more consistent" / "less variation" | `stability` | Increase by 0.1 (max 0.8) |
| "more character" / "more style" | `style` | Increase by 0.1 (max 0.5). v2 models only; on v3/v4 lower `stability` instead |
| "less style" / "more neutral" | `style` | Decrease by 0.1 (min 0.0) |

After adjusting, speak a sample so the user can hear the difference. If they want to keep tweaking, iterate.

### Workflow

1. Read `<skill-path>/config.yaml` to see current settings.
2. Make the requested change.
3. Speak a sample utterance (something natural, not "this is a test").
4. Ask if it sounds good or if they want further adjustment.

## Further Reference

For setup instructions, available voices, CLI options, configuration details, and cost information, see `<skill-path>/REFERENCE.md`.
