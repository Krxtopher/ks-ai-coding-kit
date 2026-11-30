"""Shared settings for the narrator-kokoro scripts.

Resolution order for each setting: CLI flag > config.json > built-in default.
"""

import json
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
CONFIG_FILE = SKILL_ROOT / "config.json"
PERSONALITIES_DIR = SKILL_ROOT / "personalities"

DEFAULT_PERSONALITY = "default"
DEFAULT_VOICE = "bm_daniel"
DEFAULT_SPEED = 1.0


def load_config() -> dict:
    """Read config.json, or return {} if it's missing or unreadable."""
    try:
        return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def resolve(config: dict, voice: str | None = None, speed: float | None = None) -> tuple[str, float]:
    """Return (voice, speed), preferring CLI values over config.json over defaults."""
    return (
        voice or config.get("voice_id") or DEFAULT_VOICE,
        float(speed if speed is not None else config.get("speed", DEFAULT_SPEED)),
    )


def lang_for_voice(voice: str) -> str:
    """Pick the phonemizer accent from the voice prefix: 'b' voices are British."""
    return "en-gb" if voice.startswith("b") else "en-us"
