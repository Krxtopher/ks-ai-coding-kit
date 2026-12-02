#!/usr/bin/env python3
"""Run this skill's scripts on behalf of agents that can only drop files.

For agents that can write files on this machine but can't run the skill's
venv interpreter or connect to the TTS daemon socket (for example, a
sandboxed cloud agent such as AWS Quick). The watcher runs outside that
sandbox, so such an agent can follow SKILL.md as written: wherever SKILL.md
says to run

    <skill-path>/.venv/bin/python3 <skill-path>/scripts/<script>.py <args...>

the agent drops a request file instead, and the watcher runs exactly that
command with this skill's own interpreter.

Start it once, with this skill's venv interpreter:

    <skill-path>/.venv/bin/python3 <skill-path>/scripts/inbox_watcher.py

Request files go in inbox/ and are processed oldest first, then deleted:

    {"run": "startup.py", "args": [], "id": "startup-1"}
    {"run": "speak.py", "args": ["--background", "--session", "...", "--message", "..."]}

  run   a script file name in this skill's scripts/ folder (nothing else runs)
  args  list of arguments, passed as-is (no shell)
  id    optional; when set, the result is written to outbox/<id>.json as
        {"id", "run", "args", "returncode", "stdout", "stderr"}

Legacy shorthand, still accepted:

    {"message": "...", "session": "...", "name": "...", "final": false,
     "voice": "...", "speed": 1.0}      ->  speak.py --background ...
    {"stop": true}                       ->  speak.py --stop
    <anything>.txt (plain text)          ->  speak.py --background --message <text>

Write requests atomically: write "<name>.json.tmp", then rename it to
"<name>.json". Files ending in .tmp are ignored.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

SCRIPT_DIR = Path(os.path.abspath(__file__)).parent
SKILL_ROOT = SCRIPT_DIR.parent
INBOX = SKILL_ROOT / "inbox"
OUTBOX = SKILL_ROOT / "outbox"
POLL_SECONDS = 0.25
RUN_TIMEOUT_SECONDS = 120
DEFAULT_SESSION = "inbox"
DEFAULT_NAME = "Quick"


def legacy_speak_args(request: dict) -> list[str] | None:
    if request.get("stop"):
        return ["--stop"]
    message = str(request.get("message", "")).strip()
    if not message:
        return None
    args = [
        "--background",
        "--session", str(request.get("session") or DEFAULT_SESSION),
        "--name", str(request.get("name") or DEFAULT_NAME),
        "--message", message,
    ]
    if request.get("voice"):
        args += ["--voice", str(request["voice"])]
    if request.get("speed"):
        args += ["--speed", str(request["speed"])]
    if request.get("final"):
        args.append("--final")
    return args


def resolve(request: dict) -> tuple[str, list[str]] | None:
    """Return (script file name, args) for a request, or None to skip it."""
    if "run" in request:
        script = str(request["run"])
        args = request.get("args") or []
        if not isinstance(args, list):
            raise ValueError("args must be a list")
        return script, [str(a) for a in args]
    args = legacy_speak_args(request)
    return ("speak.py", args) if args is not None else None


def script_path(name: str) -> Path:
    # Only plain file names of .py scripts that live in this skill's scripts/.
    if Path(name).name != name or not name.endswith(".py"):
        raise ValueError(f"not a script name: {name!r}")
    path = SCRIPT_DIR / name
    if not path.is_file() or path.name == Path(__file__).name:
        raise ValueError(f"no such script: {name!r}")
    return path


def read_request(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".json":
        return json.loads(text)
    return {"message": text}


def write_result(request_id: str, result: dict) -> None:
    OUTBOX.mkdir(exist_ok=True)
    safe = "".join(c for c in request_id if c.isalnum() or c in "-_.") or "result"
    tmp = OUTBOX / f"{safe}.json.tmp"
    tmp.write_text(json.dumps(result, indent=2), encoding="utf-8")
    tmp.replace(OUTBOX / f"{safe}.json")


def handle(path: Path) -> None:
    request = read_request(path)
    resolved = resolve(request)
    if resolved is None:
        return
    script, args = resolved
    request_id = request.get("id")
    try:
        cmd = [sys.executable, str(script_path(script)), *args]
        proc = subprocess.run(
            cmd, cwd=str(SKILL_ROOT), capture_output=bool(request_id),
            text=True, timeout=RUN_TIMEOUT_SECONDS,
        )
        result = {"returncode": proc.returncode,
                  "stdout": proc.stdout or "", "stderr": proc.stderr or ""}
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        result = {"returncode": -1, "stdout": "", "stderr": f"{type(e).__name__}: {e}"}
        print(f"{path.name}: {result['stderr']}", file=sys.stderr, flush=True)
    if request_id:
        write_result(str(request_id), {"id": request_id, "run": script, "args": args, **result})


def pending() -> list[Path]:
    files = [p for p in INBOX.iterdir() if p.suffix in (".json", ".txt") and p.is_file()]
    return sorted(files, key=lambda p: p.stat().st_mtime)


def main() -> None:
    INBOX.mkdir(exist_ok=True)
    OUTBOX.mkdir(exist_ok=True)
    print(f"Watching {INBOX} (Ctrl+C to stop)", flush=True)
    while True:
        try:
            for path in pending():
                try:
                    handle(path)
                except (OSError, ValueError) as e:
                    print(f"Skipped {path.name}: {e}", file=sys.stderr, flush=True)
                finally:
                    path.unlink(missing_ok=True)
            time.sleep(POLL_SECONDS)
        except KeyboardInterrupt:
            print("Stopped.")
            return


if __name__ == "__main__":
    main()
