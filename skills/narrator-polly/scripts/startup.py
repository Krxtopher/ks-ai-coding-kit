#!/usr/bin/env python3
"""Session startup for the narrator-polly skill.

Runs the preflight checks, then prints everything the agent needs before its
first utterance: the local day and time, the active settings, the personality
text, and whether that personality has a cold open. One command replaces
several separate tool calls, which is where most of the startup time went.

Exits non-zero (after printing setup steps) when it isn't run with the skill's
own .venv interpreter or that venv is missing packages.
"""

import json
import sys
from datetime import datetime

import narrator_bus  # same directory; run as a script, so it's on sys.path
import preflight  # same directory; run as a script, so it's on sys.path


def main() -> int:
    if preflight.main() != 0:
        return 1

    root = preflight.SKILL_ROOT
    config_file = root / "config.json"
    config = json.loads(config_file.read_text()) if config_file.exists() else {}
    personality = config.get("personality", "default")
    personality_dir = root / "personalities" / personality
    personality_file = personality_dir / "personality.md"

    print()
    print(f"local_time: {datetime.now().astimezone():%A %Y-%m-%d %H:%M %Z}")
    print(f"personality: {personality}")
    print(f"voice_id: {config.get('voice_id')}")
    print(f"speed: {config.get('speed')}")
    print(f"cold_open: {'yes' if (personality_dir / 'cold-open.yaml').exists() else 'no'}")
    narrator_bus.print_startup_info()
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
