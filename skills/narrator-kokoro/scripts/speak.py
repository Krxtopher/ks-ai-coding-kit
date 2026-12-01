#!/usr/bin/env python3
"""
Text-to-speech narrator client — sends messages to the TTS daemon.

Usage:
    python speak.py --background --message "Hello world"
    python speak.py --background --session amber-otter-1a2b --name "the docs agent" -m "Done."
    python speak.py --background --session amber-otter-1a2b --set-voice bf_emma -m "How's this?"
    python speak.py --stop

If the daemon isn't running, this script auto-starts it in the background
and waits for it to become ready before sending the message. The daemon
synthesizes a WAV; this script plays it when its turn comes in the shared
speech queue (narrator_bus.py), so narrators in other agent sessions, and this
narrator's own earlier lines, finish before the next one starts.
"""

import argparse
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import narrator_bus  # same directory; run as a script, so it's on sys.path
import settings
import voices  # same directory

# ─── Configuration ───────────────────────────────────────────────────────────

SCRIPT_DIR = Path(__file__).resolve().parent
DAEMON_SCRIPT = SCRIPT_DIR / "tts_daemon.py"
_UID = os.getuid()
SOCKET_PATH = Path(tempfile.gettempdir()) / f"kiro-tts-daemon-{_UID}.sock"
PID_FILE = Path(tempfile.gettempdir()) / f"kiro-tts-daemon-{_UID}.pid"

BUS_ENGINE = "kokoro"  # how this narrator is named in the shared speech queue

# Daemon startup timeout
DAEMON_START_TIMEOUT = 15.0  # seconds


def daemon_is_running() -> bool:
    """Check if the daemon process is alive."""
    if not PID_FILE.exists():
        return False
    try:
        pid = int(PID_FILE.read_text().strip())
        os.kill(pid, 0)  # Signal 0 = check if process exists
        return True
    except (ProcessLookupError, ValueError, PermissionError):
        return False


def start_daemon() -> bool:
    """Start the daemon in the background and wait for it to be ready.

    Returns True if the daemon is ready, False on timeout.
    """
    # Clean stale socket
    if SOCKET_PATH.exists() and not daemon_is_running():
        SOCKET_PATH.unlink(missing_ok=True)
        PID_FILE.unlink(missing_ok=True)

    # Launch daemon
    subprocess.Popen(
        [sys.executable, str(DAEMON_SCRIPT), "--daemonize"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    # Wait for socket to appear
    deadline = time.time() + DAEMON_START_TIMEOUT
    while time.time() < deadline:
        if SOCKET_PATH.exists():
            # Brief extra pause to ensure the daemon is accepting connections
            time.sleep(0.1)
            return True
        time.sleep(0.1)

    return False


def ensure_daemon() -> bool:
    """Make sure the daemon is running. Start it if needed.

    Returns True if daemon is ready, False otherwise.
    """
    if SOCKET_PATH.exists() and daemon_is_running():
        return True
    return start_daemon()


def send_to_daemon(message: str, voice: str, speed: float) -> dict:
    """Send a synthesis request to the daemon and return the response."""
    request = {"message": message, "voice": voice, "speed": speed, "gain_db": voices.gain_for_id(voice)}

    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(30.0)  # generous timeout for long utterances
    try:
        sock.connect(str(SOCKET_PATH))
        sock.sendall((json.dumps(request) + "\n").encode("utf-8"))

        # Read response
        data = b""
        while True:
            chunk = sock.recv(4096)
            if not chunk:
                break
            data += chunk
            if b"\n" in data:
                break

        if data.strip():
            return json.loads(data.decode("utf-8").strip())
        return {"status": "ok"}
    except (ConnectionRefusedError, FileNotFoundError):
        return {"status": "error", "detail": "daemon not reachable"}
    finally:
        sock.close()


def synthesize(message: str, voice: str, speed: float) -> str | None:
    """Have the daemon synthesize a WAV and return its path."""
    if not ensure_daemon():
        print("Error: Could not start TTS daemon", file=sys.stderr)
        return None
    response = send_to_daemon(message, voice, speed)
    if response.get("status") == "error" or "wav" not in response:
        # The daemon crashed, or it's an older one that plays audio itself:
        # replace it with a fresh one and try once more.
        stop_daemon()
        if not start_daemon():
            return None
        response = send_to_daemon(message, voice, speed)
    return response.get("wav")


def play(wav_path: str) -> None:
    try:
        subprocess.run(["afplay", wav_path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    finally:
        try:
            os.unlink(wav_path)
        except OSError:
            pass


def speak(message: str, voice: str, speed: float, entry_id: str) -> None:
    """Wait for this entry's turn in the queue, then synthesize and play."""
    with narrator_bus.turn(entry_id) as turn:
        if turn.skip:
            return
        wav_path = synthesize(turn.prefix(message), voice, speed)
        if wav_path:
            play(wav_path)


def stop_daemon() -> bool:
    if not daemon_is_running():
        return False
    os.kill(int(PID_FILE.read_text().strip()), signal.SIGTERM)
    for _ in range(30):
        if not daemon_is_running():
            break
        time.sleep(0.1)
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="TTS narrator (Kokoro client)")
    parser.add_argument("--message", "-m", help="Speak this message directly")
    parser.add_argument(
        "--voice",
        help="Voice for this utterance: a Kokoro voice ID or a name from voices.yaml (default: the session's voice)",
    )
    parser.add_argument(
        "--set-voice",
        metavar="NAME",
        help="Switch this session (--session) to a voice from voices.yaml, or a voice ID, for the rest of the session",
    )
    parser.add_argument(
        "--speed",
        type=float,
        help="Speech speed (default: speed in config.json)",
    )
    parser.add_argument(
        "--background", "-b",
        action="store_true",
        help="Return immediately; the utterance plays when its turn comes",
    )
    parser.add_argument(
        "--session",
        help="This narrator's session id (the narrator_session value startup.py prints)",
    )
    parser.add_argument(
        "--name",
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
    parser.add_argument(
        "--stop-daemon",
        action="store_true",
        help="Stop the running TTS daemon",
    )
    # Internal: the queue entry a detached --background child plays.
    parser.add_argument("--bus-entry", help=argparse.SUPPRESS)
    args = parser.parse_args()

    if args.stop:
        print(f"Cleared {narrator_bus.stop_all()} queued utterance(s).")
        return

    if args.stop_daemon:
        pid = PID_FILE.read_text().strip() if PID_FILE.exists() else None
        print(f"Stopped TTS daemon (pid {pid})" if stop_daemon() else "No daemon running")
        return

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
        if not args.message and sys.stdin.isatty():
            return

    # The background child gets the resolved voice ID, so it skips the lookup.
    voice, speed = settings.resolve(settings.load_config(), args.voice, args.speed, args.session)
    message = args.message if args.message else sys.stdin.read().strip()
    if not message.strip():
        return

    if args.background:
        # Queue the utterance here, so rapid-fire calls keep their order, then
        # play it from a detached child so the caller returns immediately.
        entry_id = narrator_bus.enqueue(args.session, args.name, BUS_ENGINE, final=args.final)
        child = subprocess.Popen(
            [
                sys.executable, str(Path(__file__).resolve()),
                f"--message={message}",  # one token, so a leading "-" isn't read as a flag
                "--voice", voice,
                "--speed", str(speed),
                "--bus-entry", entry_id,  # may be narrator_bus.UNQUEUED
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        narrator_bus.hand_off(entry_id, child.pid)
        return

    entry_id = args.bus_entry or narrator_bus.enqueue(args.session, args.name, BUS_ENGINE, final=args.final)
    speak(message, voice, speed, entry_id)

if __name__ == "__main__":
    main()
