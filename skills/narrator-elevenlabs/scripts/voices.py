#!/usr/bin/env python3
"""Voice catalog and per-session voice choice for the ElevenLabs narrator.

The catalog (``voices.yaml`` in the skill root) defines each voice once:
its ElevenLabs ID, display name, gender, accent and notes. A personality
lists the voices it likes by catalog key in its ``personality.md``
frontmatter (``voices: [giles, samara]``, or ``all``). At startup, each
session draws one voice at random from that list and keeps it for the whole
session, so every session sounds a little different.

User-provided voices live in a separate file outside the skill folder (see
user_voices_file()), so reinstalling the skill never wipes them. They join
every personality's pool and are marked ``source: user``. Add and remove
them with ``voices.py add <voice-id>`` and ``voices.py remove <name>``.

The chosen voice is stored in the shared speech queue's ``sessions/``
folder, one small JSON file per session named ``elevenlabs-<session>.voice``
(not ``.json``, so the queue never mistakes it for one of its own files), so ``speak.py`` and ``orchestrate_open.py`` use it
without the agent having to pass it on every call.

``config.yaml`` decides whether the draw happens:

- ``voice: random`` (the default): draw from the personality's voices.
- ``voice: <name or ID>``: always use that voice.
- A legacy ``voice_id: <ID>`` is treated as a pin, like ``voice: <ID>``.

Compatibility: Kiro IDE, Claude Code, Codex, Cursor
"""

from __future__ import annotations

import argparse
import json
import os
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
PERSONALITIES_DIR = SKILL_ROOT / "personalities"
ENGINE = "elevenlabs"

GENDERS = ("male", "female", "non-binary")
RANDOM = "random"
# Built-in fallback when nothing else names a voice: Ryan.
DEFAULT_VOICE_ID = "4e32WqNVWRquDa1OcRYZ"
# Session voice files older than this are removed at startup.
KEEP_SESSION_VOICES = 2 * 24 * 3600.0

_VOICE_ID_PATTERN = re.compile(r"^[A-Za-z0-9]{20}$")


@dataclass
class Voice:
    id: str
    key: str | None = None  # catalog key; None for a raw ID that isn't in the catalog
    name: str | None = None
    gender: str | None = None
    accent: str | None = None
    age: str | None = None
    notes: str | None = None
    loudness: float | None = None  # measured LUFS (scripts/measure_loudness.py)
    peak: float | None = None  # measured true peak, dBTP
    gain_db: float = 0.0  # playback gain that evens out loudness across voices
    source: str = "catalog"  # "catalog" (voices.yaml) or "user" (the user's own voices file)

    @property
    def label(self) -> str:
        return self.name or self.key or self.id

    @property
    def user_provided(self) -> bool:
        return self.source == "user"


# ─── Catalog ────────────────────────────────────────────────────────────────


def user_voices_file() -> Path:
    """Where the user's own voices live: outside the skill, so a reinstall
    keeps them. Override with NARRATOR_ELEVENLABS_USER_VOICES."""
    override = os.environ.get("NARRATOR_ELEVENLABS_USER_VOICES")
    if override:
        return Path(override).expanduser()
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "agent-narrator" / "elevenlabs-voices.yaml"


def _read_voice_file(path: Path, source: str) -> dict[str, Voice]:
    """Read one voices file as {key: Voice}. Entries without an id are skipped."""
    if source == "user" and not path.exists():
        return {}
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
            name=entry.get("name") or key.capitalize(),
            gender=entry.get("gender"),
            accent=entry.get("accent"),
            age=entry.get("age"),
            notes=entry.get("notes"),
            loudness=_number(entry.get("loudness")),
            peak=_number(entry.get("peak")),
            gain_db=_number(entry.get("gain_db")) or 0.0,
            source=source,
        )
    return voices


def load_catalog(path: Path = CATALOG_FILE, include_user: bool = True) -> dict[str, Voice]:
    """The built-in catalog plus, unless include_user is False, the user's
    own voices. A user voice whose ID is already built in is skipped; one
    whose key is taken gets a ``-user`` suffix."""
    catalog = _read_voice_file(path, "catalog")
    if not include_user:
        return catalog
    known_ids = {v.id for v in catalog.values()}
    for key, voice in _read_voice_file(user_voices_file(), "user").items():
        if voice.id in known_ids:
            continue
        if key in catalog:
            key = voice.key = f"{key}-user"
        catalog[key] = voice
        known_ids.add(voice.id)
    return catalog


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
    """Like find(), but also accept any raw ElevenLabs voice ID."""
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
    """The voices a personality draws from: the ones it lists, plus every
    user-provided voice.

    Reads ``voices:`` (catalog keys or names, or ``all`` for the whole
    catalog) from the frontmatter, or a legacy single ``voice_id:``. A
    personality that names no voices gets Ryan. Unknown names are skipped
    with a warning.
    """
    pool = _listed_voices(personality, catalog)
    if not pool:
        ryan = find("ryan", catalog)
        pool = [ryan] if ryan else []
    ids = {v.id for v in pool}
    pool += [v for v in catalog.values() if v.user_provided and v.id not in ids]
    return pool


def _listed_voices(personality: str, catalog: dict[str, Voice]) -> list[Voice]:
    front = read_frontmatter(PERSONALITIES_DIR / personality / "personality.md")
    names = front.get("voices") or []
    if isinstance(names, str) and names.strip().lower() == "all":
        return [v for v in catalog.values() if not v.user_provided]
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
    """The voice config.yaml pins, or None when it asks for a random draw."""
    choice = config.get("voice")
    if choice is None:
        choice = config.get("voice_id")  # legacy: a raw ID pins the voice
    if choice is None or str(choice).strip().lower() == RANDOM:
        return None
    voice = resolve(str(choice), catalog)
    if voice is None:
        print(f"Warning: config.yaml names unknown voice '{choice}'; drawing at random.", file=sys.stderr)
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
    how = "pinned in config.yaml"
    if voice is None:
        pool = personality_pool(personality, catalog)
        if not pool:
            voice = find("ryan", catalog) or Voice(id=DEFAULT_VOICE_ID, name="Ryan", gender="male")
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


def resolve_voice_id(explicit: str | None, session: str | None, config: dict, env_voice: str | None) -> str:
    """The voice ID for one utterance.

    Order: an explicit --voice, the session's voice, a voice pinned in
    config.yaml, ELEVENLABS_VOICE_ID, the personality's first voice, Ryan.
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
    if env_voice:
        return env_voice
    pool = personality_pool(config.get("personality", "default"), catalog)
    return pool[0].id if pool else DEFAULT_VOICE_ID


def describe(voice: Voice) -> str:
    parts = [voice.gender, voice.accent, "user-provided" if voice.user_provided else None]
    extra = ", ".join(p for p in parts if p)
    return f"{voice.label} ({extra})" if extra else voice.label


# ─── User-provided voices ───────────────────────────────────────────────────

USER_FILE_HEADER = """\
# Your own ElevenLabs voices for the narrator-elevenlabs skill.
#
# These join every personality's voice pool and are marked as user-provided.
# They live outside the skill folder, so reinstalling the skill keeps them.
# Manage them with the skill's scripts/voices.py:
#
#   voices.py add <voice-id> [--name ...] [--gender ...] [--accent ...]
#   voices.py remove <name>
#
# Same fields as the skill's voices.yaml: id, name, gender (male | female |
# non-binary), accent, age, notes, and loudness/peak/gain_db from measuring.
"""


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def fetch_voice_details(voice_id: str) -> dict:
    """Name, gender, accent, age and description from the ElevenLabs API.
    Returns {} when the API key can't read voices or the call fails."""
    import httpx  # the skill venv has it; imported here so listing needs no network deps

    key = os.environ.get("ELEVENLABS_API_KEY", "")
    if not key:
        return {}
    try:
        r = httpx.get(f"https://api.elevenlabs.io/v1/voices/{voice_id}", headers={"xi-api-key": key}, timeout=20)
        if r.status_code != 200:
            print(f"Note: couldn't look the voice up on ElevenLabs ({r.status_code}).", file=sys.stderr)
            return {}
        data = r.json()
    except (httpx.HTTPError, ValueError) as e:
        print(f"Note: couldn't look the voice up on ElevenLabs ({e}).", file=sys.stderr)
        return {}
    labels = data.get("labels") or {}
    full = re.sub(r"\s+", " ", data.get("name") or "").strip()
    bits = re.split(r"\s+[-\u2013\u2014]\s*", full, maxsplit=1)
    name, rest = bits[0], (bits[1] if len(bits) > 1 else "")
    gender = (labels.get("gender") or "").lower()
    return {
        "name": name or full,
        "gender": {"neutral": "non-binary"}.get(gender, gender) or None,
        "accent": (labels.get("accent") or "").lower() or None,
        "age": (labels.get("age") or "").replace("_", " ").lower() or None,
        "notes": rest or (data.get("description") or "").split(". ")[0][:110] or None,
        "category": data.get("category"),
    }


def _yaml_value(value) -> str:
    return json.dumps(value, ensure_ascii=False) if isinstance(value, str) else str(value)


def add_user_voice(voice_id: str, key: str | None = None, **fields) -> Voice:
    """Append a voice to the user's voices file and return it."""
    path = user_voices_file()
    existing = _read_voice_file(path, "user")
    builtin = load_catalog(include_user=False)
    if any(v.id == voice_id for v in builtin.values()):
        raise ValueError("that voice is already in the built-in catalog")
    if any(v.id == voice_id for v in existing.values()):
        raise ValueError("that voice is already in your voices")
    gender = fields.get("gender")
    if gender and gender not in GENDERS:
        raise ValueError(f"gender must be one of {', '.join(GENDERS)}")
    name = fields.get("name") or voice_id
    key = _slug(key or name.split()[0]) or voice_id.lower()
    base, n = key, 2
    while key in existing or key in builtin:
        key, n = f"{base}-{n}", n + 1
    entry = [f"{key}:", f"  id: {voice_id}"]
    for field in ("name", "gender", "accent", "age", "notes"):
        if fields.get(field):
            entry.append(f"  {field}: {_yaml_value(fields[field])}")
    path.parent.mkdir(parents=True, exist_ok=True)
    text = path.read_text(encoding="utf-8") if path.exists() else USER_FILE_HEADER
    if not text.endswith("\n"):
        text += "\n"
    path.write_text(text + "\n" + "\n".join(entry) + "\n", encoding="utf-8")
    return _read_voice_file(path, "user")[key]


def remove_user_voice(query: str) -> Voice:
    """Remove a voice from the user's voices file and return it."""
    path = user_voices_file()
    voice = find(query, _read_voice_file(path, "user"))
    if voice is None:
        raise ValueError(f"no user-provided voice called '{query}'")
    out, skipping = [], False
    for line in path.read_text(encoding="utf-8").split("\n"):
        top = re.match(r"^([A-Za-z0-9][A-Za-z0-9_-]*):\s*$", line)
        if top:
            skipping = top.group(1).lower() == voice.key
        elif skipping and line.strip() and not line.startswith(" "):
            skipping = False
        if not skipping:
            out.append(line)
    path.write_text(re.sub(r"\n{3,}", "\n\n", "\n".join(out)), encoding="utf-8")
    return voice


# ─── CLI ────────────────────────────────────────────────────────────────────


def _load_config() -> dict:
    try:
        return yaml.safe_load((SKILL_ROOT / "config.yaml").read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return {}


def list_voices() -> int:
    """List the catalog, marking the active personality's voices, with the
    user's own voices in a section of their own."""
    catalog = load_catalog()
    personality = _load_config().get("personality", "default")
    pool_ids = {v.id for v in personality_pool(personality, catalog)}

    def show(v: Voice) -> None:
        mark = "*" if v.id in pool_ids else " "
        print(f" {mark} {v.key:<22} {describe(v):<44} {v.notes or ''}")

    print(f"Voices ({personality} draws from those marked *):")
    for v in catalog.values():
        if not v.user_provided:
            show(v)
    user = [v for v in catalog.values() if v.user_provided]
    print(f"\nUser-provided voices ({user_voices_file()}):")
    for v in user:
        show(v)
    if not user:
        print("   none yet. Add one with: voices.py add <voice-id>")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="The narrator's voices: list them, or add and remove your own")
    sub = parser.add_subparsers(dest="cmd")
    sub.add_parser("list", help="List every voice (the default)")
    add = sub.add_parser("add", help="Add one of your ElevenLabs voices to every personality's pool")
    add.add_argument("voice_id", help="The ElevenLabs voice ID")
    add.add_argument("--key", help="Short name to ask for it by (default: from its name)")
    add.add_argument("--name", help="Display name (default: from ElevenLabs)")
    add.add_argument("--gender", choices=GENDERS, help="Default: from ElevenLabs")
    add.add_argument("--accent", help="Lowercase, e.g. british, american (default: from ElevenLabs)")
    add.add_argument("--age", help="young | middle aged | old")
    add.add_argument("--notes", help="One line on what the voice is good at")
    add.add_argument("--no-measure", action="store_true", help="Skip measuring its loudness")
    remove = sub.add_parser("remove", help="Remove one of your voices")
    remove.add_argument("voice", help="Its key, name or ID")
    args = parser.parse_args()

    if args.cmd == "add":
        voice_id = args.voice_id.strip()
        if not _VOICE_ID_PATTERN.match(voice_id):
            print(f"Error: '{voice_id}' doesn't look like an ElevenLabs voice ID (20 letters and digits).", file=sys.stderr)
            return 1
        given = {f: getattr(args, f) for f in ("name", "gender", "accent", "age", "notes")}
        details = fetch_voice_details(voice_id) if None in given.values() else {}
        fields = {f: given[f] or details.get(f) for f in given}
        missing = [f for f in ("name", "gender") if not fields[f]]
        if missing:
            print(f"Error: couldn't find the voice's {' and '.join(missing)}; pass --{' --'.join(missing)}.", file=sys.stderr)
            return 1
        try:
            voice = add_user_voice(voice_id, args.key, **fields)
        except (ValueError, OSError) as e:
            print(f"Error: {e}", file=sys.stderr)
            return 1
        print(f"Added {describe(voice)} as '{voice.key}' to {user_voices_file()}")
        if details.get("category") in ("generated", "cloned"):
            print("Note: this is one of your private voices, so it only works with your API key.")
        if not args.no_measure:
            import measure_loudness  # same directory

            measure_loudness.measure_and_store([voice], verbose=False)
        return 0
    if args.cmd == "remove":
        try:
            voice = remove_user_voice(args.voice)
        except (ValueError, OSError) as e:
            print(f"Error: {e}", file=sys.stderr)
            return 1
        print(f"Removed {describe(voice)} from {user_voices_file()}")
        return 0
    return list_voices()


if __name__ == "__main__":
    sys.exit(main())
