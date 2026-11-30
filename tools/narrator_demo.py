#!/usr/bin/env python3
"""Pretend to be several agent sessions narrating at once.

Exercises the shared narrator speech queue (narrator_bus.py) without needing
real agents. Each fake agent gets its own session id and name, and fires its
lines at random moments, so lines from different agents pile up in the queue
the way they would during real multi-session work. Listen for:

- every line playing in full, never cut off and never overlapping
- each agent's lines in the order it sent them
- an introduction ("This is the docs agent.", "The docs agent here.", ...)
  only when a line had to wait behind a different agent's line, with varied
  phrasing

Two ways to play the lines:

    # Free: macOS system voice, no API calls. All agents share one voice
    # unless --voices is given, so the introductions are what tell them apart.
    python3 tools/narrator_demo.py

    # Real narrator skill, through its own speak.py (uses API credits for
    # ElevenLabs or Polly). Add --voices to give each agent its own voice.
    python3 tools/narrator_demo.py --skill ~/.agents/skills/narrator-elevenlabs --voices

Other options: --agents N (1-4), --lines N, --max-gap SECONDS, --voices,
--isolated (use a private queue folder instead of the real shared one, so
real agents' narration isn't mixed in).

Compatibility: Kiro IDE, Claude Code, Codex, Cursor
"""

from __future__ import annotations

import argparse
import os
import random
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
BUS_SCRIPTS = REPO / "skills" / "narrator-elevenlabs" / "scripts"

AGENTS = [
    ("the billing agent", {"say": "Samantha", "narrator-elevenlabs": "4e32WqNVWRquDa1OcRYZ", "narrator-polly": "Matthew"}, [
        "Starting on the invoice rounding bug.",
        "Found it. Someone rounds before converting currency.",
        "Fixed, and all forty tests pass.",
        "Opening the pull request now.",
    ]),
    ("the docs agent", {"say": "Daniel", "narrator-elevenlabs": "lUTamkMw7gOzZbFIwmq4", "narrator-polly": "Amy"}, [
        "Rewriting the setup guide.",
        "The install section had three outdated commands.",
        "Screenshots refreshed.",
        "Docs are done. Ready for review.",
    ]),
    ("the test agent", {"say": "Karen", "narrator-elevenlabs": "DXFkLCBUTmvXpp2QwZjA", "narrator-polly": "Ruth"}, [
        "Running the full test suite.",
        "Two flaky tests in the payments module.",
        "Both were timing out on a slow mock. Patched.",
        "Suite is green.",
    ]),
    ("the deploy agent", {"say": "Moira", "narrator-elevenlabs": "19STyYD15bswVz51nqLf", "narrator-polly": "Stephen"}, [
        "Checking the staging pipeline.",
        "Staging deploy is waiting on approval.",
        "Approved and rolling out.",
        "Staging is healthy.",
    ]),
]


# Children inherit the demo's start time, so their log lines share its clock.
T0 = float(os.environ.setdefault("NARRATOR_DEMO_T0", str(time.time())))


def log(msg: str) -> None:
    print(f"[{time.time() - T0:5.1f}s] {msg}", flush=True)


# ─── Free mode: macOS `say`, queued with the bus directly ───────────────────


def play_with_say(entry_id: str, voice: str, text: str) -> None:
    """Child process: wait for the turn, then speak with `say`."""
    import narrator_bus

    with narrator_bus.turn(entry_id) as turn:
        if turn.skip:
            log(f"  dropped (waited too long): {text}")
        else:
            log(f"  >> speaking: {turn.prefix(text)}")
            subprocess.run(["say", "-v", voice, turn.prefix(text)])


def fire_say(session: str, name: str, voice: str, text: str, final: bool) -> None:
    """Mirror what speak.py --background does: queue here, play in a child."""
    import narrator_bus

    entry_id = narrator_bus.enqueue(session, name, "demo-say", final=final)
    child = subprocess.Popen(
        [sys.executable, __file__, "--_play", entry_id, voice, text],
        start_new_session=True,
    )
    narrator_bus.hand_off(entry_id, child.pid)


# ─── Real mode: the skill's own speak.py ────────────────────────────────────


def fire_skill(skill: Path, session: str, name: str, voice: str | None, text: str, final: bool) -> None:
    venv_python = skill / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python3")
    python = str(venv_python) if venv_python.exists() else sys.executable
    cmd = [python, str(skill / "scripts" / "speak.py"), "--background",
           "--session", session, "--name", name, f"--message={text}"]
    if final:
        cmd.append("--final")
    if voice:
        cmd += ["--voice", voice]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        log(f"speak.py failed: {result.stderr.strip()[-300:]}")


# ─── Driver ─────────────────────────────────────────────────────────────────


def run_agent(index: int, args: argparse.Namespace, session: str) -> None:
    name, voices, lines = AGENTS[index]
    engine = args.skill.name if args.skill else "say"
    # Without --voices, every agent uses the same voice (the skill's
    # configured one, or Samantha for `say`), so only the introductions tell
    # them apart.
    voice = voices.get(engine) if args.voices else (None if args.skill else "Samantha")
    lines = lines[: args.lines]
    for n, text in enumerate(lines):
        time.sleep(random.uniform(0, args.max_gap))
        final = n == len(lines) - 1
        log(f"{name.removeprefix('the '):<14} queued{' (final)' if final else '':8}  {text}")
        if args.skill:
            fire_skill(args.skill, session, name, voice, text, final)
        else:
            fire_say(session, name, voice, text, final)


def main() -> int:
    if len(sys.argv) == 5 and sys.argv[1] == "--_play":
        sys.path.insert(0, str(BUS_SCRIPTS))
        play_with_say(*sys.argv[2:])
        return 0

    parser = argparse.ArgumentParser(description="Simulate several agents narrating at once.")
    parser.add_argument("--agents", type=int, default=3, choices=range(1, len(AGENTS) + 1), help="Number of fake agents (default 3)")
    parser.add_argument("--lines", type=int, default=3, choices=range(1, 5), help="Lines per agent (default 3)")
    parser.add_argument("--max-gap", type=float, default=3.0, help="Longest random pause before each line, in seconds (default 3)")
    parser.add_argument("--voices", action="store_true", help="Give each agent a different voice (macOS, ElevenLabs and Polly; Kokoro keeps its configured voice)")
    parser.add_argument("--skill", type=Path, help="Play through this narrator skill's speak.py instead of macOS say")
    parser.add_argument("--isolated", action="store_true", help="Use a private queue folder, not the real shared one")
    args = parser.parse_args()

    if args.skill:
        args.skill = args.skill.expanduser().resolve()
        if not (args.skill / "scripts" / "speak.py").exists():
            parser.error(f"no scripts/speak.py under {args.skill}")
        bus_scripts = args.skill / "scripts"
    else:
        if not shutil.which("say"):
            parser.error("free mode needs macOS `say`; use --skill to play through a narrator skill")
        bus_scripts = BUS_SCRIPTS
    sys.path.insert(0, str(bus_scripts))
    if args.isolated:
        os.environ["NARRATOR_BUS_DIR"] = tempfile.mkdtemp(prefix="narrator-demo-")
    import narrator_bus

    log(f"queue folder: {narrator_bus.bus_dir()}")
    sessions = [narrator_bus.new_session_id() for _ in range(args.agents)]
    threads = [threading.Thread(target=run_agent, args=(i, args, s)) for i, s in enumerate(sessions)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    log("all lines queued; waiting for the queue to drain (Ctrl-C stops everything)")
    try:
        while any(e.data.get("session") in sessions for e in narrator_bus._live_entries()):
            time.sleep(0.2)
    except KeyboardInterrupt:
        narrator_bus.stop_all()
        log("stopped")
        return 130
    log("done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
