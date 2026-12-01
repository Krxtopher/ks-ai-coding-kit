#!/usr/bin/env python3
"""Session startup for the narrator-kokoro skill.

Runs the preflight checks, then prints everything the agent needs before its
first utterance: the local day and time, the active settings, this session's
voice (drawn at random from the personality's voices unless config.json pins
one), the personality text, and whether that personality has a cold open. One command replaces
several separate tool calls, which is where most of the startup time went.

Exits non-zero (after printing setup steps) when it isn't run with the skill's
own .venv interpreter, that venv is missing packages, or the model files are
missing.
"""

import sys
from datetime import datetime

import narrator_bus  # same directory; run as a script, so it's on sys.path
import preflight  # same directory; run as a script, so it's on sys.path
import settings

MODEL_RELEASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"
MODEL_FILES = ("kokoro-v1.0.onnx", "voices-v1.0.bin")


def check_model_files() -> bool:
    """Report any missing model files with the commands that download them."""
    scripts_dir = settings.SKILL_ROOT / "scripts"
    missing = [name for name in MODEL_FILES if not (scripts_dir / name).exists()]
    if not missing:
        return True
    print("ERROR: Kokoro model files are missing. Download them with:", file=sys.stderr)
    for name in missing:
        print(f'    curl -L -o "{scripts_dir / name}" {MODEL_RELEASE}/{name}', file=sys.stderr)
    return False


def main() -> int:
    if preflight.main() != 0:
        return 1
    if not check_model_files():
        return 1

    import voices  # imports yaml, so only after preflight

    config = settings.load_config()
    personality = config.get("personality", settings.DEFAULT_PERSONALITY)
    _, speed = settings.resolve(config)
    personality_dir = settings.PERSONALITIES_DIR / personality
    personality_file = personality_dir / "personality.md"

    print()
    print(f"local_time: {datetime.now().astimezone():%A %Y-%m-%d %H:%M %Z}")
    print(f"personality: {personality}")
    print(f"speed: {speed}")
    print(f"cold_open: {'yes' if (personality_dir / 'cold-open.yaml').exists() else 'no'}")
    session = narrator_bus.print_startup_info()
    voice, how = voices.choose_session_voice(session, personality, config)
    print(f"voice: {voice.label}  ({how})")
    print(f"voice_key: {voice.key or 'none (not in voices.yaml)'}")
    print(f"voice_gender: {voice.gender or 'unspecified'}")
    print(f"voice_accent: {voice.accent or 'unspecified'}")
    pool = voices.personality_pool(personality, voices.load_catalog())
    if len(pool) > 12:
        print(f"voice_pool: {len(pool)} voices (list them with scripts/voices.py)")
    elif len(pool) > 1:
        print(f"voice_pool: {', '.join(v.label for v in pool)}")
    print()
    if personality_file.exists():
        print("----- BEGIN NARRATOR VOICE (spoken lines only) -----")
        print(personality_file.read_text().strip())
        print("----- END NARRATOR VOICE -----")
        print()
        print(
            "SCOPE: The voice above is for text passed to speak.py only. Write chat "
            "replies, files, code, comments, commit messages and other output in "
            "your normal voice, following the project's conventions (American "
            "spelling unless the project uses another)."
        )
    else:
        print(f"WARNING: {personality_file} not found. Use a plain, friendly voice.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
