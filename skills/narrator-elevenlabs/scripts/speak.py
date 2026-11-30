#!/usr/bin/env python3
"""
Text-to-speech narrator using ElevenLabs streaming API.

Streams audio from ElevenLabs and plays it back immediately via ffplay or mpv.
Designed for low-latency narration during coding sessions.

Utterances go through the shared speech queue (narrator_bus.py), so narrators
in other agent sessions, and this narrator's own earlier lines, finish before
the next one starts.

Supports multiple ElevenLabs models (v4_turbo, v4, v3, multilingual_v2, flash_v2_5, etc.)
and gracefully handles feature differences between engines — including audio
tag stripping for models that don't support them and parameter filtering.

Usage:
    python speak.py --message "Hello world"
    python speak.py --message "Hello" --voice "JBFqnCBsd6RMkjVDRZzb"
    python speak.py --message "Hello" --voice giles
    python speak.py --session amber-otter-1a2b --set-voice samara -m "How's this?"
    python speak.py --message "Hello" --speed 1.2
    python speak.py --message "Hello" --model eleven_multilingual_v2
    python speak.py --message "Hello" --voice "abc123" --speed 1.1 --save
    python speak.py --background --session amber-otter-1a2b --name "the docs agent" -m "Done."
    python speak.py --stop
    echo "Hello world" | python speak.py

Environment:
    ELEVENLABS_API_KEY  — required. Your ElevenLabs API key.
    ELEVENLABS_VOICE_ID — optional. Voice ID used when no session voice or pin applies.
    ELEVENLABS_MODEL_ID — optional. Default model ID (overridden by config/--model).
"""

import argparse
import logging
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import httpx
import yaml

import narrator_bus  # same directory; run as a script, so it's on sys.path
import voices  # same directory

# ─── Configuration ───────────────────────────────────────────────────────────

API_BASE = "https://api.elevenlabs.io/v1"
DEFAULT_MODEL_ID = "eleven_multilingual_v2"

DEFAULT_SPEED = 1.0
DEFAULT_STABILITY = 0.5
DEFAULT_SIMILARITY = 0.75
DEFAULT_STYLE = 0.0

# Output format: mp3 at 44.1kHz/64kbps — good balance of quality and stream speed
OUTPUT_FORMAT = "mp3_44100_64"

# Config file lives alongside the skill (one level up from scripts/)
SCRIPT_DIR = Path(__file__).resolve().parent
CONFIG_FILE = SCRIPT_DIR.parent / "config.yaml"

ENGINE = "elevenlabs"

logger = logging.getLogger(__name__)


# ─── Engine capability map ───────────────────────────────────────────────────

# Defines per-model feature support and constraints. Models not listed here
# fall back to conservative defaults (no audio tags, style and speed included, 5000 char limit).

ENGINE_CAPS: dict[str, dict] = {
    "eleven_v4_turbo": {
        "audio_tags": True,
        "style_param": False,       # v4 has no style or speed controls
        "speed_param": False,
        "use_speaker_boost": False,
        "char_limit": 5000,          # not documented for v4; matches v3
    },
    "eleven_v4": {
        "audio_tags": True,
        "style_param": False,
        "speed_param": False,
        "use_speaker_boost": False,
        "char_limit": 5000,
    },
    "eleven_v3": {
        "audio_tags": True,
        "style_param": False,       # v3 uses audio tags for expressiveness, not style
        "speed_param": True,
        "use_speaker_boost": False,  # not documented for v3
        "char_limit": 5000,
    },
    "eleven_multilingual_v2": {
        "audio_tags": False,
        "style_param": True,
        "speed_param": True,
        "use_speaker_boost": True,
        "char_limit": 10000,
    },
    "eleven_flash_v2_5": {
        "audio_tags": False,
        "style_param": True,
        "speed_param": True,
        "use_speaker_boost": True,
        "char_limit": 40000,
    },
    "eleven_flash_v2": {
        "audio_tags": False,
        "style_param": True,
        "speed_param": True,
        "use_speaker_boost": True,
        "char_limit": 30000,
    },
}

# Conservative fallback for unknown models
_DEFAULT_CAPS: dict = {
    "audio_tags": False,
    "style_param": True,
    "speed_param": True,
    "use_speaker_boost": True,
    "char_limit": 5000,
}


def get_engine_caps(model_id: str) -> dict:
    """Return capability dict for a given model, falling back to safe defaults."""
    return ENGINE_CAPS.get(model_id, _DEFAULT_CAPS)


# ─── Audio tag handling ──────────────────────────────────────────────────────

# Pattern matches ElevenLabs v3/v4 audio tags like [whispers], [laughs], [sighs], etc.
_AUDIO_TAG_PATTERN = re.compile(r"\[(?:whispers|sighs|laughs|excited|sarcastic|curious|giggles|exhales)\]", re.IGNORECASE)


def strip_audio_tags(text: str) -> str:
    """Remove audio tags from text for engines that don't support them.

    Cleans up any leftover double-spaces or leading/trailing whitespace
    that result from tag removal.
    """
    cleaned = _AUDIO_TAG_PATTERN.sub("", text)
    # Collapse multiple spaces into one
    cleaned = re.sub(r"  +", " ", cleaned)
    return cleaned.strip()


# ─── Config persistence ──────────────────────────────────────────────────────


def load_config() -> dict:
    """Load user preferences from config.yaml if it exists."""
    if CONFIG_FILE.exists():
        try:
            return yaml.safe_load(CONFIG_FILE.read_text(encoding="utf-8")) or {}
        except (yaml.YAMLError, OSError) as e:
            logger.warning("Could not read config file: %s", e)
    return {}


def save_config(updates: dict) -> None:
    """Merge settings into config.yaml, keeping keys it doesn't touch
    (such as personality), and write it back with descriptive comments."""
    config = {**load_config(), **updates}
    if "voice" in config:
        config.pop("voice_id", None)  # legacy key, superseded by voice
    comments = {
        "personality": "# Active personality (folder name under personalities/)",
        "voice": "# random (default) draws one of the personality's voices each session; a name from voices.yaml or a voice ID pins it",
        "voice_id": "# Legacy: pins one ElevenLabs voice ID. Prefer voice: above",
        "model_id": "# Model engine: eleven_v4_turbo, eleven_v4, eleven_v3, eleven_multilingual_v2, eleven_flash_v2_5, eleven_flash_v2",
        "speed": "# Speech speed multiplier (0.7\u20131.2, default: 1.0). Not supported by v4 models (ignored).",
        "stability": "# Voice consistency (0.0\u20131.0, default: 0.5). Lower = more expressive, higher = more stable.",
        "similarity_boost": "# How closely to match the original voice (0.0\u20131.0, default: 0.75)",
        "style": "# Style exaggeration (0.0\u20131.0, default: 0.0). Higher adds latency. Only used by v2 models.",
    }
    key_order = list(comments) + [k for k in config if k not in comments]
    lines: list[str] = []
    for key in key_order:
        if key in config:
            if key in comments:
                lines.append(comments[key])
            lines.append(f"{key}: {config[key]}")
            lines.append("")
    try:
        CONFIG_FILE.write_text("\n".join(lines), encoding="utf-8")
    except OSError as e:
        print(f"Error: Could not save config: {e}", file=sys.stderr)


# ─── Audio playback ──────────────────────────────────────────────────────────


def find_player(gain_db: float = 0.0) -> list[str] | None:
    """Find a suitable audio player for streaming playback.

    Returns the command prefix as a list, or None if nothing found.
    Prefers mpv (lower latency) over ffplay. A non-zero gain_db adds a volume
    filter, so every voice plays at about the same loudness.
    """
    gain = f"volume={gain_db:.1f}dB" if gain_db else None
    if shutil.which("mpv"):
        return [
            "mpv",
            "--no-terminal",
            "--no-video",
            "--demuxer-max-bytes=512KiB",
            "--audio-buffer=1",
            *([f"--af=lavfi=[{gain}]"] if gain else []),
            "-",
        ]
    if shutil.which("ffplay"):
        return [
            "ffplay",
            "-nodisp",
            "-autoexit",
            "-loglevel", "quiet",
            *(["-af", gain] if gain else []),
            "-i", "pipe:0",
        ]
    return None


def _spawn_detached(cmd: list[str]) -> int:
    """Start cmd in its own session with no stdio, so it outlives the caller.

    On Windows the child gets a hidden console (CREATE_NO_WINDOW), which the
    player it starts inherits, so no console window pops up for mpv.com.
    """
    kwargs: dict = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }
    if sys.platform == "win32":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    else:
        kwargs["start_new_session"] = True
    return subprocess.Popen(cmd, **kwargs).pid


# ─── ElevenLabs streaming ───────────────────────────────────────────────────


def stream_speech(
    message: str,
    api_key: str,
    voice_id: str,
    model_id: str,
    speed: float,
    stability: float,
    similarity_boost: float,
    style: float,
    gain_db: float = 0.0,
) -> None:
    """Stream TTS audio from ElevenLabs and pipe directly to audio player.

    Automatically adapts the request payload based on the selected model's
    capabilities — stripping audio tags, omitting unsupported voice_settings
    parameters, and truncating text to the model's character limit.
    """
    player_cmd = find_player(gain_db)
    if player_cmd is None:
        logger.error(
            "No audio player found. Install mpv (recommended) or ffplay."
        )
        print(
            "Error: No audio player found. Install mpv or ffplay.",
            file=sys.stderr,
        )
        return

    caps = get_engine_caps(model_id)

    # Strip audio tags if the model doesn't support them
    if not caps["audio_tags"]:
        message = strip_audio_tags(message)

    # Truncate to model's character limit (shouldn't happen for narrator
    # utterances which are short, but guard against it)
    char_limit = caps["char_limit"]
    if len(message) > char_limit:
        logger.warning(
            "Message truncated from %d to %d chars for model %s",
            len(message), char_limit, model_id,
        )
        message = message[:char_limit]

    # Build voice_settings based on model capabilities
    voice_settings: dict = {
        "stability": stability,
        "similarity_boost": similarity_boost,
    }
    if caps["speed_param"]:
        voice_settings["speed"] = speed
    if caps["style_param"]:
        voice_settings["style"] = style
    if caps["use_speaker_boost"]:
        voice_settings["use_speaker_boost"] = True

    url = f"{API_BASE}/text-to-speech/{voice_id}/stream"
    params = {"output_format": OUTPUT_FORMAT}
    headers = {
        "xi-api-key": api_key,
        "Content-Type": "application/json",
    }
    body: dict = {
        "text": message,
        "model_id": model_id,
        "voice_settings": voice_settings,
    }

    # Start the audio player process, ready to receive piped audio
    player_proc = subprocess.Popen(
        player_cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    try:
        with httpx.Client(timeout=30.0) as client:
            with client.stream("POST", url, params=params, headers=headers, json=body) as response:
                if response.status_code != 200:
                    error_body = response.read().decode("utf-8", errors="replace")
                    logger.error(
                        "ElevenLabs API error %d: %s",
                        response.status_code,
                        error_body,
                    )
                    print(
                        f"Error: ElevenLabs API returned {response.status_code}",
                        file=sys.stderr,
                    )
                    player_proc.stdin.close()
                    player_proc.wait()
                    return

                for chunk in response.iter_bytes(chunk_size=4096):
                    if chunk:
                        player_proc.stdin.write(chunk)
                        player_proc.stdin.flush()

    except httpx.TimeoutException:
        logger.error("Request to ElevenLabs timed out")
        print("Error: ElevenLabs request timed out", file=sys.stderr)
    except httpx.HTTPError as e:
        logger.error("HTTP error: %s", e)
        print(f"Error: {e}", file=sys.stderr)
    except BrokenPipeError:
        # Player exited early — not critical
        pass
    finally:
        if player_proc.stdin and not player_proc.stdin.closed:
            player_proc.stdin.close()
        player_proc.wait()


# ─── CLI ─────────────────────────────────────────────────────────────────────


def main() -> None:
    parser = argparse.ArgumentParser(
        description="TTS narrator (ElevenLabs streaming)"
    )
    parser.add_argument("--message", "-m", help="Text to speak")
    parser.add_argument(
        "--voice",
        default=None,
        help="Voice for this utterance: a name from voices.yaml or an ElevenLabs voice ID (default: the session's voice)",
    )
    parser.add_argument(
        "--set-voice",
        default=None,
        metavar="NAME",
        help="Switch this session (--session) to a voice from voices.yaml, or a voice ID, for the rest of the session",
    )
    parser.add_argument(
        "--model",
        default=None,
        help=(
            "ElevenLabs model ID (default: config > env > eleven_multilingual_v2). "
            "Examples: eleven_v4_turbo, eleven_v4, eleven_v3, eleven_multilingual_v2, eleven_flash_v2_5"
        ),
    )
    parser.add_argument(
        "--speed",
        type=float,
        default=None,
        help="Speech speed multiplier (default: 1.0). Ignored by v4 models",
    )
    parser.add_argument(
        "--stability",
        type=float,
        default=None,
        help="Voice stability 0.0-1.0. Lower = more expressive, higher = more consistent (default: 0.5)",
    )
    parser.add_argument(
        "--similarity",
        type=float,
        default=None,
        help="Similarity boost 0.0-1.0. How closely to match the original voice (default: 0.75)",
    )
    parser.add_argument(
        "--style",
        type=float,
        default=None,
        help="Style exaggeration 0.0-1.0. Higher amplifies speaker style but adds latency. Only used by v2 models (default: 0.0)",
    )
    parser.add_argument(
        "--background", "-b",
        action="store_true",
        help="Don't wait for playback to finish. Script exits after piping audio to player.",
    )
    parser.add_argument(
        "--session",
        default=None,
        help="This narrator's session id (the narrator_session value startup.py prints)",
    )
    parser.add_argument(
        "--name",
        default=None,
        help='How this narrator is named mid-sentence, e.g. "the docs agent". When a different narrator spoke last, the queue introduces you first ("This is the docs agent.")',
    )
    parser.add_argument(
        "--final",
        action="store_true",
        help="End-of-turn utterance: never dropped for waiting too long in the queue",
    )
    parser.add_argument(
        "--stop",
        action="store_true",
        help="Clear the shared speech queue and stop whatever is playing, for every narrator",
    )
    # Internal: the queue entry a detached --background child plays.
    parser.add_argument("--bus-entry", help=argparse.SUPPRESS)
    parser.add_argument(
        "--save",
        action="store_true",
        help="Save current settings (model, speed, stability, similarity, style) to config.yaml; with --voice, also pin that voice",
    )
    parser.add_argument(
        "--show-config",
        action="store_true",
        help="Print the current saved configuration and exit",
    )
    args = parser.parse_args()

    if args.stop:
        print(f"Cleared {narrator_bus.stop_all()} queued utterance(s).")
        return

    # ── Show config ──────────────────────────────────────────────────────
    if args.show_config:
        config = load_config()
        if config:
            print(yaml.dump(config, default_flow_style=False).strip())
        else:
            print("No config file found. Using defaults.")
        return

    # ── Load persisted preferences ───────────────────────────────────────
    config = load_config()

    # ── Switch the session's voice ───────────────────────────────────────
    if args.set_voice:
        if not args.session:
            print("Error: --set-voice needs --session.", file=sys.stderr)
            sys.exit(1)
        voice = voices.resolve(args.set_voice, voices.load_catalog())
        if voice is None:
            print(f"Error: unknown voice '{args.set_voice}'. Run scripts/voices.py to list them.", file=sys.stderr)
            sys.exit(1)
        try:
            voices.set_session_voice(args.session, voice)
        except OSError as e:
            print(f"Error: could not store the session voice: {e}", file=sys.stderr)
            sys.exit(1)
        print(f"Session voice: {voices.describe(voice)}")

    # Voice: --voice > session voice > pinned in config > env var > personality > Ryan.
    # The background child gets the resolved ID, so it skips the lookup.
    voice_id = voices.resolve_voice_id(
        args.voice, args.session, config, os.environ.get("ELEVENLABS_VOICE_ID")
    )
    model_id = (
        args.model
        or config.get("model_id")
        or os.environ.get("ELEVENLABS_MODEL_ID")
        or DEFAULT_MODEL_ID
    )
    speed = args.speed if args.speed is not None else config.get("speed", DEFAULT_SPEED)
    stability = args.stability if args.stability is not None else config.get("stability", DEFAULT_STABILITY)
    similarity = args.similarity if args.similarity is not None else config.get("similarity_boost", DEFAULT_SIMILARITY)
    style = args.style if args.style is not None else config.get("style", DEFAULT_STYLE)

    # ── Save config if requested ─────────────────────────────────────────
    if args.save:
        new_config = {
            "model_id": model_id,
            "speed": speed,
            "stability": stability,
            "similarity_boost": similarity,
            "style": style,
        }
        if args.voice:
            pinned = voices.resolve(args.voice, voices.load_catalog())
            if pinned:
                new_config["voice"] = pinned.key or pinned.id
        save_config(new_config)
        print(f"Saved config to {CONFIG_FILE}")

    # ── Resolve API key ──────────────────────────────────────────────────
    api_key = os.environ.get("ELEVENLABS_API_KEY", "")
    if not api_key:
        print(
            "Error: ELEVENLABS_API_KEY environment variable is not set.",
            file=sys.stderr,
        )
        sys.exit(1)

    # ── Get message ──────────────────────────────────────────────────────
    message = args.message
    if not message:
        if sys.stdin.isatty():
            # No message and no pipe — if --save was the intent, that's fine
            if args.save or args.set_voice:
                return
            print("Error: provide --message or pipe text via stdin.", file=sys.stderr)
            sys.exit(1)
        message = sys.stdin.read().strip()

    if not message:
        return

    if args.background:
        # Queue the utterance here, so rapid-fire calls keep their order, then
        # play it from a detached child so the caller returns immediately.
        # Spawning rather than os.fork() works on Windows too, and matches
        # orchestrate_open.py. The child's output is discarded, so report a
        # missing player here.
        if find_player() is None:
            print("Error: No audio player found. Install mpv or ffplay (run scripts/preflight.py for steps).", file=sys.stderr)
            sys.exit(1)
        entry_id = narrator_bus.enqueue(args.session, args.name, ENGINE, final=args.final)
        child_pid = _spawn_detached([
            sys.executable, str(Path(__file__).resolve()),
            f"--message={message}",  # one token, so a leading "-" isn't read as a flag
            "--voice", voice_id,
            "--model", model_id,
            "--speed", str(speed),
            "--stability", str(stability),
            "--similarity", str(similarity),
            "--style", str(style),
            "--bus-entry", entry_id,  # may be narrator_bus.UNQUEUED
        ])
        narrator_bus.hand_off(entry_id, child_pid)
        return

    entry_id = args.bus_entry or narrator_bus.enqueue(args.session, args.name, ENGINE, final=args.final)

    # Wait for our turn in the shared queue, so narrators never overlap.
    with narrator_bus.turn(entry_id) as turn:
        if turn.skip:
            return
        stream_speech(
            message=turn.prefix(message),
            api_key=api_key,
            voice_id=voice_id,
            model_id=model_id,
            speed=speed,
            stability=stability,
            similarity_boost=similarity,
            style=style,
            gain_db=voices.gain_for_id(voice_id),
        )

if __name__ == "__main__":
    main()
