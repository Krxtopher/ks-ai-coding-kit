#!/usr/bin/env python3
"""Shared speech queue for the narrator skills.

Every narrator skill (ElevenLabs, Polly, Kokoro, and any future engine) ships
an identical copy of this file. Copies talk to each other through one folder
per user, so narrators in different agent sessions take turns instead of
talking over each other, and a new utterance waits for the previous one
instead of cutting it off.

How it works:

- Each utterance is one small JSON file in ``queue/``. File names start with
  a nanosecond timestamp, so sorting the names gives the speaking order.
  Files are written to a temporary name and renamed into place, so readers
  never see a half-written entry and no shared file needs locking.
- The process that will play the utterance (the "worker") waits until its
  entry is the oldest live one, plays it, then deletes the entry. Only the
  head of the queue plays, so only one narrator speaks at a time.
- An entry whose worker has died is skipped, so a crash can't block the
  queue.
- ``last.json`` records which session spoke last and when. When a worker
  had to wait behind another session's utterance, and that other session
  spoke last, it starts by introducing itself ("This is the docs agent.") so
  the user can tell narrators apart by ear. A line that plays straight away
  isn't introduced, even if a different narrator spoke earlier.

The worker is always the narrator's own process, so each engine plays with
its own interpreter, packages and credentials. Nothing in the queue is ever
executed.

Standard library only. Compatibility: Kiro IDE, Claude Code, Codex, Cursor
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import signal
import sys
import tempfile
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

PROTOCOL = 1

# Seconds between queue checks while waiting for a turn.
POLL_INTERVAL = 0.1
# An utterance that waited longer than this is dropped when its turn comes,
# unless it's marked final (end-of-turn lines are always spoken).
STALE_AFTER = 90.0
# Ways a narrator introduces itself. {name} is how it'd appear mid-sentence
# ("the docs agent"); {Name} is the same with a capital first letter. The
# phrasing varies so repeated introductions don't sound robotic.
INTRO_TEMPLATES = [
    "This is {name}.",
    "{Name} here.",
    "It's {name}.",
    "{Name}, checking in.",
    "{Name}, with an update.",
    "Here's {name}.",
]

# A speaker counts as "recent" for this long after its last utterance. Used
# both for intro decisions and for listing active narrators at startup.
RECENT_WINDOW = 30 * 60.0
# Safety net: an entry that has been playing this long is treated as hung.
MAX_PLAY_SECONDS = 300.0

_ADJECTIVES = [
    "amber", "brisk", "copper", "dusky", "ember", "fern", "gilded", "hazel",
    "indigo", "jade", "kestrel", "lunar", "maple", "nimble", "olive", "plum",
    "quartz", "russet", "sable", "teal", "umber", "violet", "willow", "zephyr",
]
_NOUNS = [
    "badger", "comet", "delta", "falcon", "harbor", "heron", "lantern",
    "meadow", "otter", "pebble", "quill", "raven", "sparrow", "thistle",
    "tide", "walrus",
]


# ─── Locations ──────────────────────────────────────────────────────────────


# Entry id used when the queue can't be reached: the utterance plays at once.
UNQUEUED = "none"

_root: Path | None = None


def bus_dir() -> Path:
    """Return the shared bus folder, creating it with owner-only permissions.

    If the usual folder can't be created (a sandboxed agent may only be
    allowed to write to its temp folder), fall back to the temp folder.
    Narrators in the same sandbox still share it. Raises OSError if neither
    works.
    """
    global _root
    if _root is not None:
        return _root
    override = os.environ.get("NARRATOR_BUS_DIR")
    if override:
        candidates = [Path(override)]
    else:
        if os.name == "nt":
            home = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        else:
            home = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
        user = os.environ.get("USER") or os.environ.get("USERNAME") or "user"
        candidates = [home / "agent-narrator", Path(tempfile.gettempdir()) / f"agent-narrator-{user}"]
    error: OSError | None = None
    for root in candidates:
        try:
            for sub in (root, root / "queue", root / "sessions"):
                sub.mkdir(mode=0o700, parents=True, exist_ok=True)
        except OSError as e:
            error = e
            continue
        _root = root
        return root
    raise error  # type: ignore[misc]


def _write_json(path: Path, data: dict) -> None:
    """Write JSON atomically: temp file in the same folder, then rename."""
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{secrets.token_hex(3)}.tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    os.replace(tmp, path)


def _read_json(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


# ─── Process helpers ────────────────────────────────────────────────────────


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        code = ctypes.c_ulong()
        kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
        kernel32.CloseHandle(handle)
        return code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True  # exists, owned by someone we can't signal
    return True


def _terminate(pid: int) -> None:
    """Stop a worker. Detached workers lead their own process group, so the
    whole group goes (including the audio player they started)."""
    try:
        if os.name != "nt" and os.getpgid(pid) == pid:
            os.killpg(pid, signal.SIGTERM)
        else:
            os.kill(pid, signal.SIGTERM)
    except (OSError, AttributeError):
        pass


# ─── Sessions ───────────────────────────────────────────────────────────────


def new_session_id() -> str:
    """A short, speakable-ish id that is unique enough per machine."""
    return f"{secrets.choice(_ADJECTIVES)}-{secrets.choice(_NOUNS)}-{secrets.token_hex(2)}"


def _session_file(session: str) -> Path:
    safe = "".join(c for c in session if c.isalnum() or c in "-_") or "anonymous"
    return bus_dir() / "sessions" / f"{safe}.json"


def touch_session(session: str, name: str | None, engine: str) -> str | None:
    """Record that a session is active. Returns the session's name: the new
    one if given (an agent may change it whenever its work drifts), else the
    last one registered."""
    path = _session_file(session)
    old = _read_json(path) or {}
    name = name.strip().rstrip(".!?") if name and name.strip() else old.get("name")
    _write_json(path, {"session": session, "name": name, "engine": engine, "last_seen": time.time()})
    return name


def introduction(name: str, avoid: int | None = None) -> tuple[str, int]:
    """Build a spoken introduction for a narrator name, picking a template at
    random but never the one used last. Returns (phrase, template index)."""
    choices = [i for i in range(len(INTRO_TEMPLATES)) if i != avoid] or [0]
    index = secrets.choice(choices)
    phrase = INTRO_TEMPLATES[index].format(name=name, Name=name[:1].upper() + name[1:])
    return phrase, index


def active_sessions(exclude: str | None = None) -> list[dict]:
    """Sessions seen within RECENT_WINDOW, most recent first."""
    now = time.time()
    found = []
    for path in (bus_dir() / "sessions").glob("*.json"):
        data = _read_json(path)
        if not data:
            continue
        if now - data.get("last_seen", 0) > RECENT_WINDOW:
            try:
                path.unlink()
            except OSError:
                pass
            continue
        if data.get("session") != exclude:
            found.append(data)
    return sorted(found, key=lambda d: d.get("last_seen", 0), reverse=True)


# ─── Queue ──────────────────────────────────────────────────────────────────


@dataclass
class Entry:
    path: Path
    data: dict

    @property
    def id(self) -> str:
        return self.path.stem


def enqueue(session: str | None, name: str | None, engine: str, final: bool = False) -> str:
    """Add an utterance to the end of the queue and return its id.

    Call this in the process the agent ran, before spawning any detached
    child, so rapid-fire utterances keep the order they were issued in.

    If the queue folder can't be written, warn and return UNQUEUED: the
    utterance then plays straight away, as narrators did before the queue.
    A broken queue should never silence the narrator.
    """
    try:
        return _enqueue(session or "anonymous", name, engine, final)
    except OSError as e:
        print(f"Warning: speech queue unavailable ({e}); speaking without it.", file=sys.stderr)
        return UNQUEUED


def _enqueue(session: str, name: str | None, engine: str, final: bool) -> str:
    name = touch_session(session, name, engine)
    entry_id = f"{time.time_ns():020d}-{os.getpid()}-{secrets.token_hex(2)}"
    _write_json(bus_dir() / "queue" / f"{entry_id}.json", {
        "protocol": PROTOCOL,
        "session": session,
        "name": name,
        "engine": engine,
        "final": final,
        "created": time.time(),
        "pid": os.getpid(),
        "started": None,
    })
    return entry_id


def hand_off(entry_id: str, pid: int) -> None:
    """Make another process the worker for an entry.

    Call it from the enqueuing process, right after spawning the detached
    child that will play the entry, and before exiting. The entry then always
    names a live process, so other workers never prune it by mistake.
    """
    if entry_id == UNQUEUED:
        return
    path = bus_dir() / "queue" / f"{entry_id}.json"
    data = _read_json(path)
    if data is not None:
        data["pid"] = pid
        _write_json(path, data)


def _live_entries() -> list[Entry]:
    """Queue entries in speaking order, pruning ones whose worker is gone."""
    now = time.time()
    entries = []
    for path in sorted((bus_dir() / "queue").glob("*.json")):
        data = _read_json(path)
        dead = (
            data is None
            or not _pid_alive(int(data.get("pid", 0)))
            or (data.get("started") and now - data["started"] > MAX_PLAY_SECONDS)
        )
        if dead:
            # A brand-new file can briefly fail to parse on some filesystems;
            # only prune unreadable entries once they're a few seconds old.
            if data is None and now - path.stat().st_mtime < 5:
                continue
            try:
                path.unlink()
            except OSError:
                pass
            continue
        entries.append(Entry(path, data))
    return entries


@dataclass
class Turn:
    """What a worker gets when its turn comes."""

    skip: bool  # True: don't speak (stale, or the queue was cleared)
    intro: str | None  # Say this first: it waited behind, and follows, another narrator

    def prefix(self, text: str) -> str:
        """Prepend the introduction when this narrator needs to identify itself."""
        return f"{self.intro} {text}" if self.intro else text


def _wait_for_head(entry_id: str) -> tuple[Entry | None, bool]:
    """Wait until this entry heads the queue. Returns (entry, queued), where
    queued is True if an entry from a different session was ever ahead of it."""
    queued = False
    while True:
        entries = _live_entries()
        index = next((i for i, e in enumerate(entries) if e.id == entry_id), None)
        if index is None:
            return None, queued  # cleared by --stop, or pruned
        mine = entries[index]
        if any(e.data.get("session") != mine.data.get("session") for e in entries[:index]):
            queued = True
        if index == 0:
            return mine, queued
        time.sleep(POLL_INTERVAL)


@contextmanager
def turn(entry_id: str) -> Iterator[Turn]:
    """Wait for this entry's turn, yield a Turn, then release the queue.

    Usage::

        with narrator_bus.turn(entry_id) as t:
            if not t.skip:
                play(t.prefix(text))
    """
    if entry_id == UNQUEUED:
        yield Turn(skip=False, intro=None)
        return
    mine, queued = _wait_for_head(entry_id)
    if mine is None:
        yield Turn(skip=True, intro=None)
        return

    data = mine.data
    now = time.time()
    if not data.get("final") and now - data.get("created", now) > STALE_AFTER:
        _remove(mine.path)
        yield Turn(skip=True, intro=None)
        return

    last = _read_json(bus_dir() / "last.json") or {}
    # Only introduce a line that had to wait for another narrator. One that
    # plays straight away doesn't need to say who it is.
    follows_other = queued and (
        last.get("session") not in (None, data["session"])
        and now - last.get("ended", 0) < RECENT_WINDOW
    )
    data["started"] = now
    _write_json(mine.path, data)

    # --stop sends SIGTERM. Turn it into a normal exit so the cleanup below
    # still records who spoke last. (Only possible on the main thread.)
    try:
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    except ValueError:
        pass

    intro, template = None, last.get("template")
    if follows_other and data.get("name"):
        intro, template = introduction(data["name"], avoid=template)

    # Record the speaker even if playback fails or is interrupted, so the
    # next narrator still knows who it follows.
    try:
        yield Turn(skip=False, intro=intro)
    finally:
        _write_json(bus_dir() / "last.json", {"session": data["session"], "ended": time.time(), "template": template})
        _remove(mine.path)


def _remove(path: Path) -> None:
    try:
        path.unlink()
    except OSError:
        pass


def stop_all() -> int:
    """Clear the queue and stop whatever is playing. Returns entries removed."""
    try:
        bus_dir()
    except OSError:
        return 0
    count = 0
    for path in sorted((bus_dir() / "queue").glob("*.json")):
        data = _read_json(path) or {}
        pid = int(data.get("pid", 0))
        _remove(path)
        count += 1
        if pid and pid != os.getpid() and _pid_alive(pid):
            _terminate(pid)
    return count


def status() -> dict:
    return {
        "bus_dir": str(bus_dir()),
        "queue": [e.data | {"id": e.id} for e in _live_entries()],
        "last": _read_json(bus_dir() / "last.json"),
        "sessions": active_sessions(),
    }


# ─── Startup helper ─────────────────────────────────────────────────────────


def print_startup_info() -> str:
    """Print a fresh session id and the other active narrators, for the
    agent's startup output. Returns the session id."""
    session = new_session_id()
    print(f"narrator_session: {session}")
    try:
        others = active_sessions()
    except OSError as e:
        print(f"other_narrators: unknown (speech queue unavailable: {e})")
        return session
    if others:
        print("other_narrators:")
        for s in others:
            mins = int((time.time() - s.get("last_seen", 0)) // 60)
            name = f'"{s["name"]}"' if s.get("name") else "(none)"
            print(f"  - name: {name}  engine: {s.get('engine')}  last spoke: {mins} min ago")
    else:
        print("other_narrators: none")
    return session


# ─── CLI ────────────────────────────────────────────────────────────────────


def main() -> int:
    parser = argparse.ArgumentParser(description="Narrator speech queue")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status", help="Show the queue, last speaker and active narrators")
    sub.add_parser("stop", help="Clear the queue and stop what's playing")
    args = parser.parse_args()
    if args.cmd == "status":
        print(json.dumps(status(), indent=2))
    elif args.cmd == "stop":
        print(f"Cleared {stop_all()} queued utterance(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
