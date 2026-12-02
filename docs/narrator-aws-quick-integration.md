# Narrator skills on AWS Quick: challenges and limitations

Notes from getting the `ks-ai-coding-kit` narrator skills to speak from AWS Quick on a macOS laptop (December 1, 2026). Written as a handoff for an agent that will maintain the narrator skills or build similar integrations. Exact error strings are in the evidence log at the end.

## Summary

- The narrator skills assume a **coding agent with a local shell** (Kiro, Claude Code, Codex, Cursor). AWS Quick isn't one. Its code runs in sandboxes that block nearly everything the skills rely on: running the venv interpreter, reading AWS credentials, opening the daemon socket, and the macOS `say` voice.
- **Kokoro works through a file-drop bridge.** `skills/narrator-kokoro/scripts/inbox_watcher.py` runs in a terminal outside the sandbox. Quick writes JSON requests into `inbox/`, the watcher runs the requested skill script with the skill's own venv, and it can write the output to `outbox/`.
- Quick's narration skill is a **thin adapter**. It reads the installed `narrator-kokoro/SKILL.md` at runtime and only translates "run this script" into "drop this request". An earlier version copied the rules instead, and they would have drifted from the source.
- **Polly and ElevenLabs weren't made to work.** Polly failed on direct attempts (credentials and `boto3` blocked) and was never retried through the bridge. ElevenLabs wasn't attempted.

## How Quick runs code (relevant parts)

| Surface | Where it runs | What matters for narration |
|---|---|---|
| Cloud code runner (`run_python`) | AWS cloud sandbox | No speakers, no `pip install`. It can't play audio on the user's machine at all. |
| On-device code runner (`run_python_on_device`, `..._with_write`) | The user's Mac, inside an OS sandbox | Real filesystem, limited to the user's allowed folders. `subprocess` works but is guarded. Most of the blocks below happen here. |
| File tools (`file_write`, `file_move`, `file_read`, `file_delete`, `folder_list`) | The user's Mac, via Quick's desktop app | They read and write the allowed folders, including `~/.agents` once it was added. They worked where on-device Python didn't. |

The user grants folder access in Quick under **Customize → Knowledge → Local folders**. `~/.agents` and `~/Desktop` had to be added during this session.

## What was blocked

| Attempt | Result | Impact |
|---|---|---|
| Run the skill's venv interpreter (`.venv/bin/python3`, a symlink to `~/.local/bin/python3.12` installed by uv) | `Operation not permitted` | `speak.py`, `startup.py`, and every other skill script can't run directly. |
| Run the system Python (`/usr/bin/python3`) | Only the Xcode Command Line Tools stub; it tries to trigger an install | The venv can't be bootstrapped from the sandbox. |
| Run `/bin/sh -c ...` | `Error opening /private/var/select/sh: Operation not permitted` | No shell pipelines or `command -v` lookups. |
| List `/opt/homebrew/bin` or `~/.local/bin` | `Operation not permitted` | Homebrew and uv tools aren't reachable. `/usr/local/bin` was readable. |
| Read `~/.aws` (even as a subprocess argument) | Blocked as a restricted path | Polly can't sign requests from the sandbox. |
| `import boto3` | Import blocked | Polly can't be called from the sandbox either. |
| `sys.executable`, `os.getuid()` | Attribute access blocked | The skills build socket and PID paths from `os.getuid()`. Workaround: list `tempfile.gettempdir()` and find `kiro-tts-daemon-<uid>.sock`. |
| Connect to the Kokoro daemon's Unix socket in `$TMPDIR` | `Operation not permitted` on `connect()` (creating a socket was allowed) | Quick can't act as a `speak.py` client. |
| macOS `say` | Crashes (`LanguageIdentifier.c` assertion); the sandbox hides its voice assets | No fallback to the built-in Mac voice. |
| On-device Python writing to `~/.agents/...` after the folder was added | `path is outside allowed folders` | On-device Python's allowlist didn't include `~/.agents`, though the file tools could write there. Cause unknown; possibly a hidden-folder exclusion or a lag in picking up new folders. |
| `osascript` telling Finder to delete files (unrelated to narration) | `Application isn't running (-600)` | Apple Events are blocked, so there's no Finder automation and no "move to Trash with Put Back". |

## What worked

- `subprocess.run(["/usr/bin/afplay", <file>])` plays audio on the Mac's speakers. A system sound played with exit code 0.
- Creating an `AF_UNIX` socket object, though connecting to one didn't work.
- Reading and writing files in `tempfile.gettempdir()`.
- Writing and atomically renaming files in allowed folders with on-device Python (repo path) or Quick's file tools (`~/.agents` path).
- The Kokoro model files (`kokoro-v1.0.onnx`, `voices-v1.0.bin`) were already present in both the repo and the installed copy.
- **Everything run by the watcher**, because it runs outside Quick's sandbox: `startup.py` (exit 0, random voice draw, `other_narrators` detection) and `speak.py --background` with `--session`, `--name`, and `--final`.

## Per-engine verdict

- **Kokoro (`narrator-kokoro`): working** through the bridge. The watcher picked up requests in about 0.5 seconds, and the daemon synthesizes quickly once it's warm.
- **Polly (`narrator-polly`): blocked directly.** It needs `~/.aws` and `boto3`, and the sandbox blocks both. The bridge should unblock it, because the watcher's venv Python runs as the user with normal credential access. **Untested.**
- **ElevenLabs (`narrator-elevenlabs`): not attempted.** Expect the same direct blocks plus API key handling. The bridge approach should carry over. **Untested.**

## The bridge: design and limits

`inbox_watcher.py` (in the repo, copied into the installed skill):

- It polls `inbox/` every 0.25 seconds and processes `.json`/`.txt` files oldest first, deleting each when done. It ignores `*.tmp`, so writers create `name.json.tmp` and then rename it to `name.json`.
- **Generic form:** `{"run": "<script>.py", "args": [...], "id": "<optional>"}`. It runs `<venv python> scripts/<script>.py <args>` with no shell and a 120-second timeout. When `id` is set, it writes `outbox/<id>.json` with `returncode`, `stdout`, and `stderr`.
- **Legacy shorthand:** `{"message", "session", "name", "final", "voice", "speed"}` maps to `speak.py --background ...`, and `{"stop": true}` maps to `speak.py --stop`. A plain `.txt` file is spoken as is.
- **Script allowlist:** only plain `.py` file names that exist in the skill's `scripts/` folder, and never the watcher itself. Arguments are passed through unchecked.

Limits to know about:

- **Manual start.** The user has to start the watcher in a terminal and leave it open: `~/.agents/skills/narrator-kokoro/.venv/bin/python3 ~/.agents/skills/narrator-kokoro/scripts/inbox_watcher.py`. If it's down, requests pile up silently, so the agent should check that its request disappeared and delete it if it didn't.
- **Old watchers ignore new formats.** The first watcher only understood the shorthand. After the generic form was added, the user had to restart it.
- **Cost per utterance.** Each line takes two tool calls (write, then rename), plus a read and a delete when output is needed. Narrating as often as a shell-based agent does would noticeably slow Quick down.
- **Trust boundary.** Anything that can write to `inbox/` can run any script in the skill's `scripts/` folder with any arguments. That's acceptable on a single-user laptop, but don't widen the allowlist casually.
- **Daemon idle timeout.** The Kokoro daemon exits after 10 idle minutes. `speak.py` restarts it automatically, so the first line after a break can lag a few seconds.

## Pitfalls in Quick's skill system

- **HTML-looking placeholders are rejected.** Saving a skill failed with "prohibited HTML/script content" because the body contained `<script>.py`. Use `{curly}` placeholders in Quick skill files.
- **Saved skills get an opaque ID as their `name`.** Later edits must save under that canonical ID, or Quick creates a duplicate skill.
- **Saving doesn't activate a skill.** The narration skill wasn't loaded in the conversation that created it, so no narration happened until it was explicitly loaded. Future conversations depend on the skill's description to trigger loading.
- **Don't fork the rules.** The first Quick skill restated the narrator's rules, which loses later edits to the source and skips `startup.py`, the voice draw, `other_narrators`, and the cold open. The current adapter reads the source SKILL.md every time it activates.

## Narrator SKILL.md rules that don't map to Quick

- **Venv bootstrap (`setup_venv.py`):** it can't run through the bridge, because the watcher itself needs the venv. The user has to run it.
- **"Narrate before every shell command":** Quick has no shell. The adapter applies this to meaningful actions instead (on-device code, moving or deleting files, sending messages), at most once per group of related actions.
- **"Run each utterance as its own command," approval globs, `sandbox.excludedCommands`:** these don't apply. Every request is already standalone.
- **`<skill-path>` search order:** Quick uses one fixed path. It needs both the VFS form (`/outposts/<device>/Users/...`) for file tools and the bare form (`/Users/...`) inside script arguments.
- **`orchestrate_open.py --agent`:** pass `"Quick"`. The music cold open through the bridge is **untested**, because the active `default` personality has no `cold-open.yaml`.

## Installation gotchas

- `~/.agents/skills/narrator-kokoro` is a **real copy**, not a symlink, so files added to the repo don't show up there until they're reinstalled or copied.
- The repo changes from this session are **uncommitted**: `scripts/inbox_watcher.py`, plus `skills/*/inbox/` and `skills/*/outbox/` in `.gitignore`. A reinstall from an older commit would drop the watcher.

## Suggested next steps

1. Commit the watcher and the `.gitignore` entries, and include `inbox_watcher.py` in the installer manifest.
2. Test Polly and ElevenLabs through the bridge. Consider moving the watcher into shared code that all three narrator skills use.
3. Add a heartbeat file (for example, `outbox/.watcher-alive` with a timestamp) so agents can check that the watcher is alive without sending a request.
4. Offer an optional launchd agent to start the watcher at login.
5. Add a short "Sandboxed agents (AWS Quick)" section to each narrator SKILL.md describing the inbox protocol, so the Quick adapter can shrink further.
6. Test the orchestrated cold open (music and ducking) with a personality that has `cold-open.yaml`.

## Evidence log (verbatim errors)

```
PermissionError: Sandbox: sys.executable is blocked — not in allowed attribute set
ImportError: Sandbox: import of 'boto3' is blocked — module not allowed in sandboxed execution
PermissionError: Sandbox: subprocess blocked — argument '~/.aws' references restricted path '/Users/schultkr/.aws'
/bin/sh: Error opening /private/var/select/sh: Operation not permitted
/usr/bin/python3: xcode-select: ... no developer tools were found, requesting install.
ls: /opt/homebrew/bin: Operation not permitted
ls: /Users/schultkr/.local/bin: Operation not permitted
say (exit -6): Assertion failed: (stat(path, &stat_data) == 0), function _open_and_mmap_for_reading, file LanguageIdentifier.c, line 630.
PermissionError: Sandbox: os.getuid is not allowed
socket.connect(<$TMPDIR>/kiro-tts-daemon-503.sock): PermissionError: [Errno 1] Operation not permitted
subprocess .venv/bin/python3: PermissionError: [Errno 1] Operation not permitted
os.makedirs ~/.agents/skills/narrator-kokoro/inbox: Sandbox: os.makedirs blocked ... path is outside allowed folders
osascript Finder delete: execution error: Finder got an error: Application isn't running. (-600)
save_skill: SKILL.md contains prohibited HTML/script content (first match at line 29, column 53)
```
