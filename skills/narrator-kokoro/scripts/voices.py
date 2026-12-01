#!/usr/bin/env python3
"""Voice catalog and per-session voice choice for the Kokoro narrator.

The catalog (``voices.yaml`` in the skill root) defines each voice once:
its Kokoro voice ID, display name, gender, accent, quality grade and
playback gain. A personality lists the voices it likes by voice ID in its
``personality.md`` frontmatter (``voices: [bf_emma, af_heart]``, or
``all``). At startup, each session draws one voice at random from that list
and keeps it for the whole session, so every session sounds a little
different.

The chosen voice is stored in the shared speech queue's ``sessions/``
folder, one small JSON file per session named ``kokoro-<session>.voice``
(not ``.json``, so the queue never mistakes it for one of its own files), so
``speak.py`` and ``orchestrate_open.py`` use it without the agent having to
pass it on every call.

``config.json`` decides whether the draw happens:

- ``"voice": "random"`` (the default): draw from the personality's voices.
- ``"voice": "<name or ID>"``: always use that voice.
- A legacy ``"voice_id": "<ID>"`` is treated as a pin, like ``"voice"``.

Compatibility: Kiro IDE, Claude Code, Codex, Cursor
"""

from __future__ import annotations

import json
import re
import secrets
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import yaml

import narrator_bus  # same directory; run as a script, so it's on sys.path

SKILL_ROOT = Path(__file__).resolve().parent.parent
CATALOG_FILE = SKILL_ROOT / "voices.yaml"
CONFIG_FILE = SKILL_ROOT / "config.json"
PERSONALITIES_DIR = SKILL_ROOT / "personalities"
ENGINE = "kokoro"

GENDERS = ("male", "female", "non-binary")
RANDOM = "random"
# Built-in fallback when nothing else names a voice.
DEFAULT_VOICE_ID = "bm_daniel"
DEFAULT_KEY = "bm_daniel"
# Session voice files older than this are removed at startup.
KEEP_SESSION_VOICES = 2 * 24 * 3600.0

# A Kokoro voice ID: {language}{gender}_{name}, e.g. bf_emma or jf_alpha.
_VOICE_ID_PATTERN = re.compile(r"^[a-z][fm]_[a-z]+$")


@dataclass
class Voice:
    id: str
    key: str | None = None  # catalog key; None for a raw ID that isn't in the catalog
    name: str | None = None
    gender: str | None = None
    accent: str | None = None
    grade: str | None = None  # quality grade from the Kokoro model card
    notes: str | None = None
    loudness: float | None = None  # measured LUFS
    peak: float | None = None  # measured peak, dBFS
    gain_db: float = 0.0  # playback gain that evens out loudness across voices

    @property
    def label(self) -> str:
        return self.name or self.key or self.id


# ─── Catalog ────────────────────────────────────────────────────────────────


def load_catalog(path: Path = CATALOG_FILE) -> dict[str, Voice]:
    """Read voices.yaml as {key: Voice}. Entries without an id are skipped."""
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as e:
        print(f"Warning: could not read voices file {path}: {e}", file=sys.stderr)
        return {}
    if not isinstance(raw, dict):
        return {}
    voices = {}
    for key, entry in raw.items():
        if not isinstance(entry, dict) or not entry.get("id"):
            print(f"Warning: voice '{key}' in {path.name} has no id; skipping it.", file=sys.stderr)
            continue
        key = str(key).lower()
        voices[key] = Voice(
            id=str(entry["id"]),
            key=key,
            name=entry.get("name") or key.split("_")[-1].capitalize(),
            gender=entry.get("gender"),
            accent=entry.get("accent"),
            grade=entry.get("grade"),
            notes=entry.get("notes"),
            loudness=_number(entry.get("loudness")),
            peak=_number(entry.get("peak")),
            gain_db=_number(entry.get("gain_db")) or 0.0,
        )
    return voices


def _number(value) -> float | None:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def gain_for_id(voice_id: str, catalog: dict[str, Voice] | None = None) -> float:
    """The playback gain in dB for a voice ID: its catalog gain_db, or 0."""
    catalog = load_catalog() if catalog is None else catalog
    for voice in catalog.values():
        if voice.id == voice_id:
            return voice.gain_db
    return 0.0


def find(query: str, catalog: dict[str, Voice]) -> Voice | None:
    """Find a catalog voice by key, full name, first name or ID (case-insensitive)."""
    q = query.strip().casefold()
    if not q:
        return None
    if q in catalog:
        return catalog[q]
    for test in (
        lambda v: v.id.casefold() == q,
        lambda v: (v.name or "").casefold() == q,
        lambda v: (v.name or "").split()[0].casefold() == q if v.name else False,
    ):
        matches = [v for v in catalog.values() if test(v)]
        if len(matches) == 1:
            return matches[0]
    return None


def resolve(query: str, catalog: dict[str, Voice]) -> Voice | None:
    """Like find(), but also accept any raw Kokoro voice ID."""
    voice = find(query, catalog)
    if voice is None and _VOICE_ID_PATTERN.match(query.strip()):
        voice = Voice(id=query.strip())
    return voice


# ─── Personalities ──────────────────────────────────────────────────────────


def read_frontmatter(path: Path) -> dict:
    """Return the YAML frontmatter of a Markdown file, or {}."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return {}
    match = re.match(r"^---\s*\n(.*?)\n---\s*(\n|$)", text, re.DOTALL)
    if not match:
        return {}
    try:
        data = yaml.safe_load(match.group(1)) or {}
    except yaml.YAMLError:
        return {}
    return data if isinstance(data, dict) else {}


def personality_pool(personality: str, catalog: dict[str, Voice]) -> list[Voice]:
    """The voices a personality draws from.

    Reads ``voices:`` (catalog keys or names, or ``all`` for the whole
    catalog) from the frontmatter, or a legacy single ``voice_id:``. A
    personality that names no voices gets the default voice. Unknown names
    are skipped with a warning.
    """
    pool = _listed_voices(personality, catalog)
    if not pool:
        default = find(DEFAULT_KEY, catalog)
        pool = [default] if default else []
    return pool


def _listed_voices(personality: str, catalog: dict[str, Voice]) -> list[Voice]:
    front = read_frontmatter(PERSONALITIES_DIR / personality / "personality.md")
    names = front.get("voices") or []
    if isinstance(names, str) and names.strip().lower() == "all":
        return list(catalog.values())
    if isinstance(names, str):
        names = [names]
    pool = []
    for name in names:
        voice = resolve(str(name), catalog)
        if voice is None:
            print(f"Warning: personality '{personality}' lists unknown voice '{name}'.", file=sys.stderr)
        elif voice not in pool:
            pool.append(voice)
    if not pool and front.get("voice_id"):
        voice = resolve(str(front["voice_id"]), catalog)
        if voice:
            pool.append(voice)
    return pool


def pinned_voice(config: dict, catalog: dict[str, Voice]) -> Voice | None:
    """The voice config.json pins, or None when it asks for a random draw."""
    choice = config.get("voice")
    if choice is None:
        choice = config.get("voice_id")  # legacy: a raw ID pins the voice
    if choice is None or str(choice).strip().lower() == RANDOM:
        return None
    voice = resolve(str(choice), catalog)
    if voice is None:
        print(f"Warning: config.json names unknown voice '{choice}'; drawing at random.", file=sys.stderr)
    return voice


# ─── Session storage ────────────────────────────────────────────────────────


VOICE_SUFFIX = ".voice"
LAST_FILE = f"{ENGINE}-last{VOICE_SUFFIX}"


def _voices_dir() -> Path:
    # The queue's own folder, which bus_dir() creates; sandboxes that let the
    # queue write there may not allow creating new folders beside it.
    return narrator_bus.bus_dir() / "sessions"


def _session_file(session: str) -> Path:
    safe = "".join(c for c in session if c.isalnum() or c in "-_") or "anonymous"
    return _voices_dir() / f"{ENGINE}-{safe}{VOICE_SUFFIX}"


def _read(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _write(path: Path, data: dict) -> None:
    tmp = path.with_name(f"{path.name}.{secrets.token_hex(3)}.tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    tmp.replace(path)


def session_voice(session: str | None) -> Voice | None:
    """The voice stored for a session, or None."""
    if not session:
        return None
    try:
        data = _read(_session_file(session))
    except OSError:
        return None
    if not data or not data.get("id"):
        return None
    return Voice(**{k: data[k] for k in Voice.__dataclass_fields__ if k in data})


def set_session_voice(session: str, voice: Voice) -> None:
    """Store a session's voice, and remember it as the last one drawn."""
    data = {**asdict(voice), "updated": time.time()}
    _write(_session_file(session), data)
    _write(_voices_dir() / LAST_FILE, data)


def _prune() -> None:
    now = time.time()
    for path in _voices_dir().glob(f"{ENGINE}-*{VOICE_SUFFIX}"):
        if path.name == LAST_FILE:
            continue
        data = _read(path) or {}
        if now - data.get("updated", 0) > KEEP_SESSION_VOICES:
            try:
                path.unlink()
            except OSError:
                pass


def _voices_in_use(exclude: str) -> set[str]:
    """IDs of voices used by other narrator sessions active right now."""
    ids = set()
    for s in narrator_bus.active_sessions(exclude=exclude):
        if s.get("engine") == ENGINE and s.get("session"):
            voice = session_voice(s["session"])
            if voice:
                ids.add(voice.id)
    return ids


# ─── The draw ───────────────────────────────────────────────────────────────


def draw(pool: list[Voice], avoid: set[str]) -> Voice:
    """Pick a random voice from the pool, skipping avoided IDs when possible."""
    fresh = [v for v in pool if v.id not in avoid]
    return secrets.choice(fresh or pool)


def choose_session_voice(session: str, personality: str, config: dict) -> tuple[Voice, str]:
    """Pick and store the voice for a new session. Returns (voice, how it was chosen).

    A voice pinned in config wins. Otherwise draw from the personality's
    voices, avoiding voices other active narrators are using and the voice
    the previous session drew, as long as some other voice is left.
    """
    catalog = load_catalog()
    voice = pinned_voice(config, catalog)
    how = "pinned in config.json"
    if voice is None:
        pool = personality_pool(personality, catalog)
        if not pool:
            voice = find(DEFAULT_KEY, catalog) or Voice(id=DEFAULT_VOICE_ID, name="Daniel", gender="male", accent="british")
            how = "default (personality lists no voices)"
        elif len(pool) == 1:
            voice, how = pool[0], "the personality's only voice"
        else:
            avoid: set[str] = set()
            try:
                _prune()
                avoid = _voices_in_use(session)
                last = _read(_voices_dir() / LAST_FILE)
                if last and last.get("id"):
                    avoid.add(last["id"])
            except OSError:
                pass
            voice = draw(pool, avoid)
            how = f"drawn at random from {len(pool)} voices"
    try:
        set_session_voice(session, voice)
    except OSError as e:
        print(f"Warning: could not store this session's voice ({e}); pass --voice {voice.key or voice.id} to speak.py.", file=sys.stderr)
    return voice, how


def resolve_voice_id(explicit: str | None, session: str | None, config: dict) -> str:
    """The voice ID for one utterance.

    Order: an explicit --voice, the session's voice, a voice pinned in
    config.json, the personality's first voice, Daniel.
    """
    catalog = load_catalog()
    if explicit:
        voice = resolve(explicit, catalog)
        if voice is None:
            print(f"Warning: unknown voice '{explicit}'; using the session voice.", file=sys.stderr)
        else:
            return voice.id
    voice = session_voice(session) or pinned_voice(config, catalog)
    if voice:
        return voice.id
    pool = personality_pool(config.get("personality", "default"), catalog)
    return pool[0].id if pool else DEFAULT_VOICE_ID


def describe(voice: Voice) -> str:
    parts = [voice.gender, voice.accent]
    extra = ", ".join(p for p in parts if p)
    return f"{voice.label} ({extra})" if extra else voice.label


# ─── CLI ────────────────────────────────────────────────────────────────────


def load_config() -> dict:
    try:
        return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def list_voices() -> int:
    """List the catalog, marking the active personality's voices."""
    catalog = load_catalog()
    personality = load_config().get("personality", "default")
    pool_ids = {v.id for v in personality_pool(personality, catalog)}
    print(f"Voices ({personality} draws from those marked *):")
    for v in catalog.values():
        mark = "*" if v.id in pool_ids else " "
        grade = f"grade {v.grade}" if v.grade else ""
        print(f" {mark} {v.key:<12} {describe(v):<30} {grade:<9} {v.notes or ''}")
    return 0


if __name__ == "__main__":
    sys.exit(list_voices())
