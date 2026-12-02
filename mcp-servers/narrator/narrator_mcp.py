#!/usr/bin/env python3
"""ks-narrator: a local MCP server that lets sandboxed chat apps use the narrator skills.

Chat apps such as AWS Quick or Claude Desktop often run the model's own code
in a sandbox that can't execute a skill's virtual environment, read
credentials, or reach the narrator's speech queue. Their desktop host can,
however, launch a local MCP server over stdio. That server runs as the user,
outside the sandbox, so it can run the narrator skills' scripts exactly as a
coding agent with a shell would.

This server holds no TTS code. It finds an installed narrator skill
(narrator-kokoro, narrator-polly or narrator-elevenlabs), runs that skill's
own scripts with that skill's own venv, and keeps the session state (session
id, name, voice) so the model only has to pass what it wants to say.

Standard library only (Python 3.10+). Configure your chat app to launch:

    python3 /path/to/narrator_mcp.py

Environment variables (all optional):

    KS_NARRATOR_ENGINE       default engine: kokoro, polly or elevenlabs
    KS_NARRATOR_SKILL_DIRS   os.pathsep-separated folders that contain the
                             narrator-* skill folders (default: ~/.agents/skills,
                             ~/.kiro/skills, ~/.claude/skills)
    KS_NARRATOR_AGENT        agent name for the cold open (default: the MCP
                             client's name)
    ELEVENLABS_API_KEY, AWS_PROFILE, ...  passed through to the skill scripts

Compatibility: Claude Code, Other (any MCP client that launches local stdio servers)
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SERVER_NAME = "ks-narrator"
SERVER_VERSION = "0.1.0"
PROTOCOL_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
ENGINES = ("kokoro", "polly", "elevenlabs")
DEFAULT_SKILL_DIRS = ("~/.agents/skills", "~/.kiro/skills", "~/.claude/skills")
STARTUP_TIMEOUT = 90
SPEAK_TIMEOUT = 30

INSTRUCTIONS = """\
Speaks aloud on the user's computer through their installed narrator skill.
When the user asks you to narrate, talk, speak out loud, or use the narrator,
call narrator_start once, then follow the narrator rules it returns for the
rest of the conversation. Speak with narrator_speak; end every turn with a
narrator_speak call that sets final=true. If the user asks for quiet, call
narrator_stop."""

TOOLS = [
    {
        "name": "narrator_start",
        "description": (
            "Start narrating: checks the narrator is ready, draws this session's voice, and "
            "returns the narrator's rules and personality. Call once when the user asks for "
            "narration, before any other narrator tool, and follow what it returns."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "engine": {"type": "string", "enum": list(ENGINES),
                           "description": "TTS engine. Pass it whenever the user names one ('narrate "
                                          "with Polly', 'use ElevenLabs', 'Kokoro'). To switch engines "
                                          "mid-conversation, call narrator_start again with the new one. "
                                          "Omit to use the user's default."},
                "name": {"type": "string",
                         "description": "What you're called mid-sentence, named after your task, "
                                        "e.g. 'the docs agent'. Can be changed later via narrator_speak."},
            },
        },
    },
    {
        "name": "narrator_speak",
        "description": (
            "Say one short line aloud (one to three sentences). Returns immediately; playback "
            "joins the shared speech queue. Set final=true on the last line of every turn."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "message": {"type": "string", "description": "The line to speak, in the narrator's voice."},
                "final": {"type": "boolean", "description": "True for the end-of-turn line."},
                "name": {"type": "string", "description": "Optional new name if your task changed."},
            },
            "required": ["message"],
        },
    },
    {
        "name": "narrator_cold_open",
        "description": (
            "Play the orchestrated cold open (music, teaser, signoff). Use only when "
            "narrator_start reported cold_open: yes, in place of a greeting."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "teaser": {"type": "string", "description": "One or two sentences, under 200 characters."},
                "workspace": {"type": "string", "description": "Short name for what this conversation is about."},
            },
            "required": ["teaser", "workspace"],
        },
    },
    {
        "name": "narrator_set_voice",
        "description": "Switch this session's voice and speak a short sample line in it.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "voice": {"type": "string", "description": "Voice key, display name, or first name."},
                "message": {"type": "string", "description": "A natural sample line in character."},
            },
            "required": ["voice", "message"],
        },
    },
    {
        "name": "narrator_voices",
        "description": "List the voices available to the current engine.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "narrator_stop",
        "description": "Stop all narration now and clear the speech queue (for every narrator).",
        "inputSchema": {"type": "object", "properties": {}},
    },
]

# What the model should read in place of the shell-specific parts of SKILL.md.
SKILL_MAPPING = """\
You are using the narrator through MCP tools, not a shell. The narrator's
SKILL.md follows. Follow its rules for when and how to speak, with these
translations:

- Startup and the venv bootstrap are already done (narrator_start ran them).
- Wherever it says to run speak.py --message, call narrator_speak. The
  session, name and voice are handled for you; pass final=true where it
  says --final. Ignore any startup warning that says to pass --voice.
- The orchestrated cold open is narrator_cold_open; speak.py --set-voice is
  narrator_set_voice; voices.py is narrator_voices; speak.py --stop is
  narrator_stop.
- "Narrate before shell commands" means: before meaningful actions (running
  code, moving or deleting files, sending messages), not routine reads.
- Rules about command chaining, absolute paths, approval globs and sandbox
  exclusions don't apply here.
"""


class NarratorError(Exception):
    pass


def log(msg: str) -> None:
    print(f"[{SERVER_NAME}] {msg}", file=sys.stderr, flush=True)


def skill_dirs() -> list[Path]:
    raw = os.environ.get("KS_NARRATOR_SKILL_DIRS")
    dirs = raw.split(os.pathsep) if raw else DEFAULT_SKILL_DIRS
    return [Path(os.path.expanduser(d)) for d in dirs if d]


def find_skill(engine: str) -> Path | None:
    # Don't resolve symlinks: the skills may be linked into several agents' folders.
    for base in skill_dirs():
        candidate = base / f"narrator-{engine}"
        if (candidate / "SKILL.md").is_file() and (candidate / "scripts" / "speak.py").is_file():
            return Path(os.path.abspath(candidate))
    return None


def venv_python(skill: Path) -> Path:
    if os.name == "nt":
        return skill / ".venv" / "Scripts" / "python.exe"
    return skill / ".venv" / "bin" / "python3"


# Desktop apps launch MCP servers with a bare environment: PATH is often just
# /usr/bin:/bin (hiding Homebrew's mpv/ffplay and credential helpers such as
# isengardcli), and variables set in the user's shell profile (AWS_PROFILE,
# ELEVENLABS_API_KEY) are missing. Borrow them from the user's login shell, the
# way editors like VS Code do. Values set in the MCP config's env always win.
SHELL_ENV_PREFIXES = ("AWS_", "ELEVENLABS_", "KS_NARRATOR_")
EXTRA_PATH_DIRS = ("/opt/homebrew/bin", "/usr/local/bin", "~/.local/bin")
SHELL_ENV_TIMEOUT = 10
_MARKER = "__KS_NARRATOR_ENV__"
_script_env: dict[str, str] | None = None


def login_shell_env() -> dict[str, str]:
    """The user's login-shell environment, or {} if it can't be read."""
    shell = os.environ.get("SHELL") or "/bin/zsh"
    if os.name == "nt" or not os.path.exists(shell):
        return {}
    try:
        proc = subprocess.run(
            [shell, "-l", "-i", "-c", f"printf {_MARKER}; env -0"],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=SHELL_ENV_TIMEOUT,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        log(f"couldn't read the login shell's environment: {e}")
        return {}
    out = proc.stdout.decode("utf-8", "replace")
    if _MARKER not in out:
        return {}
    env = {}
    for item in out.split(_MARKER, 1)[1].split("\0"):
        key, sep, value = item.partition("=")
        if sep and key:
            env[key] = value
    return env


def script_env() -> dict[str, str]:
    global _script_env
    if _script_env is not None:
        return _script_env
    env = dict(os.environ)
    shell = login_shell_env()
    for key, value in shell.items():
        if key.startswith(SHELL_ENV_PREFIXES) and key not in env:
            env[key] = value
    parts: list[str] = []
    for chunk in (env.get("PATH", ""), shell.get("PATH", ""),
                  os.pathsep.join(os.path.expanduser(d) for d in EXTRA_PATH_DIRS)):
        for d in chunk.split(os.pathsep):
            if d and d not in parts:
                parts.append(d)
    env["PATH"] = os.pathsep.join(parts)
    borrowed = sorted(k for k in env if k not in os.environ and k != "PATH")
    log(f"from login shell: PATH{', ' + ', '.join(borrowed) if borrowed else ''}")
    _script_env = env
    return env


def find_player() -> str | None:
    path = script_env()["PATH"]
    return next((p for name in ("mpv", "ffplay") if (p := shutil.which(name, path=path))), None)


def run_script(skill: Path, script: str, args: list[str], timeout: int) -> tuple[int, str]:
    """Run one of the skill's scripts with its venv. Returns (exit code, combined output)."""
    python = venv_python(skill)
    if not python.exists():
        raise NarratorError(
            f"The narrator-{skill.name.removeprefix('narrator-')} skill has no virtual environment yet. "
            f"Ask the user to run this once in a terminal:\n\n"
            f"    python3 {skill / 'scripts' / 'setup_venv.py'}"
        )
    # Temp files rather than pipes: speak.py --background leaves a detached player
    # running, and a pipe it inherited would keep us waiting until playback ended.
    # stdin is closed so no child can read the MCP channel.
    with tempfile.TemporaryFile() as out:
        try:
            proc = subprocess.run(
                [str(python), str(skill / "scripts" / script), *args],
                cwd=str(skill), stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                env=script_env(), timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            raise NarratorError(f"{script} timed out after {timeout} seconds.") from None
        except OSError as e:
            raise NarratorError(f"Couldn't run {script}: {e}") from None
        out.seek(0)
        return proc.returncode, out.read().decode("utf-8", "replace")


def parse_field(output: str, key: str) -> str | None:
    m = re.search(rf"^{re.escape(key)}:\s*(\S+)", output, re.MULTILINE)
    return m.group(1) if m else None


class Narrator:
    def __init__(self) -> None:
        self.client_name = "an MCP client"
        self.engine: str | None = None
        self.skill: Path | None = None
        self.session: str | None = None
        self.name = "the assistant"
        self.voice: str | None = None
        self.personality: str | None = None
        self.cold_open = False

    def _require_started(self) -> Path:
        if not (self.skill and self.session):
            raise NarratorError("The narrator isn't started. Call narrator_start first.")
        return self.skill

    def _speak_args(self, message: str, final: bool = False) -> list[str]:
        args = ["--background", "--session", self.session, "--name", self.name]
        if self.voice:
            args += ["--voice", self.voice]
        if final:
            args.append("--final")
        return args + ["--message", message]

    def start(self, engine: str | None = None, name: str | None = None) -> str:
        engines = [engine] if engine else (
            [os.environ["KS_NARRATOR_ENGINE"]] if os.environ.get("KS_NARRATOR_ENGINE") else list(ENGINES))
        for e in engines:
            if e not in ENGINES:
                raise NarratorError(f"Unknown engine {e!r}. Choose one of: {', '.join(ENGINES)}.")
        found = [(e, s) for e in engines if (s := find_skill(e))]
        if not found:
            where = ", ".join(str(d) for d in skill_dirs())
            raise NarratorError(f"No narrator skill ({', '.join('narrator-' + e for e in engines)}) "
                                f"is installed in: {where}.")
        self.engine, self.skill = found[0]
        # Background playback can't report errors back, so check for a player up front.
        if self.engine != "kokoro" and not find_player():
            self.session = None
            raise NarratorError(
                "No audio player (mpv or ffplay) was found, so nothing would be heard. Don't narrate "
                "this conversation. Tell the user to install one (for example `brew install mpv`), "
                "or to add its folder to PATH in this MCP server's env settings.")
        code, output = run_script(self.skill, "startup.py", [], STARTUP_TIMEOUT)
        if code != 0:
            self.session = None
            raise NarratorError(
                f"The narrator isn't ready, so don't narrate this conversation. Tell the user what's "
                f"missing and give them these setup steps with commands intact (never ask them to paste "
                f"an API key into the chat):\n\n{output}")
        self.session = parse_field(output, "narrator_session")
        if not self.session:
            raise NarratorError(f"startup.py didn't report a narrator_session:\n\n{output}")
        # Keep the drawn voice ourselves: startup can't always store it (e.g. read-only cache).
        voice = parse_field(output, "voice_key")
        self.voice = voice if voice and voice != "none" else None
        self.personality = parse_field(output, "personality")
        self.cold_open = parse_field(output, "cold_open") == "yes"
        if name:
            self.name = name
        skill_md = (self.skill / "SKILL.md").read_text(encoding="utf-8")
        return (f"engine: {self.engine}\n{output.strip()}\n\n"
                f"===== HOW TO USE THE NARRATOR HERE =====\n{SKILL_MAPPING}\n"
                f"===== narrator-{self.engine} SKILL.md =====\n{skill_md}")

    def speak(self, message: str, final: bool = False, name: str | None = None) -> str:
        skill = self._require_started()
        if not message.strip():
            raise NarratorError("message is empty.")
        if name:
            self.name = name
        code, output = run_script(skill, "speak.py", self._speak_args(message, final), SPEAK_TIMEOUT)
        if code != 0:
            raise NarratorError(f"speak.py failed (exit {code}):\n{output}")
        return "Queued."

    def cold_open_(self, teaser: str, workspace: str) -> str:
        skill = self._require_started()
        if not self.cold_open:
            raise NarratorError("This personality has no cold open. Use narrator_speak for a brief greeting.")
        agent = os.environ.get("KS_NARRATOR_AGENT") or self.client_name
        args = ["--personality-dir", str(skill / "personalities" / self.personality),
                "--teaser", teaser, "--workspace", workspace, "--agent", agent,
                "--session", self.session, "--name", self.name, "--background"]
        code, output = run_script(skill, "orchestrate_open.py", args, SPEAK_TIMEOUT)
        if code != 0:
            raise NarratorError(f"orchestrate_open.py failed (exit {code}):\n{output}")
        return "Cold open queued."

    def set_voice(self, voice: str, message: str) -> str:
        skill = self._require_started()
        args = ["--background", "--session", self.session, "--name", self.name,
                "--set-voice", voice, "--message", message]
        code, output = run_script(skill, "speak.py", args, SPEAK_TIMEOUT)
        if code != 0:
            raise NarratorError(f"Couldn't switch to {voice!r} (exit {code}):\n{output}")
        self.voice = voice
        return f"Switched to {voice}. Look up its gender and accent with narrator_voices if you need them."

    def voices(self) -> str:
        skill = self._require_started()
        code, output = run_script(skill, "voices.py", [], SPEAK_TIMEOUT)
        if code != 0:
            raise NarratorError(f"voices.py failed (exit {code}):\n{output}")
        return output

    def stop(self) -> str:
        skill = self.skill or next((s for e in ENGINES if (s := find_skill(e))), None)
        if not skill:
            raise NarratorError("No narrator skill is installed.")
        code, output = run_script(skill, "speak.py", ["--stop"], SPEAK_TIMEOUT)
        if code != 0:
            raise NarratorError(f"speak.py --stop failed (exit {code}):\n{output}")
        return "Stopped."

    def call(self, tool: str, a: dict) -> str:
        if tool == "narrator_start":
            return self.start(a.get("engine"), a.get("name"))
        if tool == "narrator_speak":
            return self.speak(str(a.get("message", "")), bool(a.get("final")), a.get("name"))
        if tool == "narrator_cold_open":
            return self.cold_open_(str(a["teaser"]), str(a["workspace"]))
        if tool == "narrator_set_voice":
            return self.set_voice(str(a["voice"]), str(a["message"]))
        if tool == "narrator_voices":
            return self.voices()
        if tool == "narrator_stop":
            return self.stop()
        raise KeyError(tool)


def handle(narrator: Narrator, msg: dict) -> dict | None:
    method, msg_id, params = msg.get("method"), msg.get("id"), msg.get("params") or {}

    def ok(result: dict) -> dict:
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}

    def err(code: int, message: str) -> dict:
        return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}

    if msg_id is None:  # notification (e.g. notifications/initialized): no reply
        return None
    if method == "initialize":
        requested = params.get("protocolVersion")
        narrator.client_name = (params.get("clientInfo") or {}).get("name") or narrator.client_name
        return ok({
            "protocolVersion": requested if requested in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
            "capabilities": {"tools": {}},
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            "instructions": INSTRUCTIONS,
        })
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": TOOLS})
    if method == "tools/call":
        tool, args = params.get("name"), params.get("arguments") or {}
        try:
            text, is_error = narrator.call(tool, args), False
        except KeyError:
            return err(-32602, f"Unknown tool: {tool}")
        except NarratorError as e:
            text, is_error = str(e), True
        except Exception as e:  # keep the server alive; report to the model
            log(f"{tool} crashed: {e!r}")
            text, is_error = f"{type(e).__name__}: {e}", True
        return ok({"content": [{"type": "text", "text": text}], "isError": is_error})
    return err(-32601, f"Method not found: {method}")


def main() -> None:
    narrator = Narrator()
    log(f"ready (skill folders: {', '.join(str(d) for d in skill_dirs())})")
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        else:
            reply = handle(narrator, msg) if isinstance(msg, dict) else None
        if reply is not None:
            sys.stdout.write(json.dumps(reply) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
