# ks-narrator MCP server

Lets chat apps that can't run shell commands, like AWS Quick or Claude Desktop, use your narrator skills. Ask the chat to narrate and it talks out loud on your computer, using the same voices, personalities and shared speech queue as your Kiro and Claude Code narrators.

> **Prototype.** Tested in AWS Quick on macOS with the ElevenLabs narrator. Kokoro, Polly, Claude Desktop and Windows haven't been tried yet.

### AWS Quick

In Quick, go to **Customize** and choose **Add MCP**, then paste the JSON from [Setup](#setup). Add API keys with **Configure secrets** on the server instead of putting them in the JSON. If you used the older file-drop "Kokoro Narrator" skill in Quick, turn it off so the two don't compete.

## How it works

Many chat apps run the model's code in a sandbox that can't use a skill's virtual environment, read your API keys or AWS credentials, or reach the speech queue. Their desktop app can usually launch a local [MCP](https://modelcontextprotocol.io/) server, though. That server runs as you, outside the sandbox.

The server has no speech code of its own. It finds your installed narrator skill and runs that skill's own scripts with the skill's own Python. It also keeps track of the session, the narrator's name and voice, so each line the chat speaks is a single tool call carrying only the text.

When the chat starts narrating, the server hands it that skill's `SKILL.md` with a short note on how the shell commands map to tools. The rules stay in one place: edit the skill and every chat app picks up the change.

| Tool | Does |
|---|---|
| `narrator_start` | Checks the narrator is ready, picks a voice, and returns the narrator's rules and personality |
| `narrator_speak` | Speaks one line. Set `final` on the last line of each turn |
| `narrator_cold_open` | Plays the music cold open, for personalities that have one |
| `narrator_set_voice` | Switches voice and speaks a sample line |
| `narrator_voices` | Lists available voices |
| `narrator_stop` | Stops all narration and clears the queue |

## Setup

You need at least one narrator skill installed (`narrator-kokoro`, `narrator-polly` or `narrator-elevenlabs`) with its virtual environment already set up. Running that skill once from a coding agent sets it up.

The server uses only the Python standard library (3.10+). An easy interpreter to point at is any narrator skill's own venv, which you know exists.

Add it to your chat app's MCP settings. Most apps use this JSON shape:

```json
{
  "mcpServers": {
    "ks-narrator": {
      "command": "/Users/you/.agents/skills/narrator-kokoro/.venv/bin/python3",
      "args": ["/path/to/ks-ai-coding-kit/mcp-servers/narrator/narrator_mcp.py"],
      "env": {
        "KS_NARRATOR_ENGINE": "elevenlabs",
        "ELEVENLABS_API_KEY": "..."
      }
    }
  }
}
```

Use absolute paths. Desktop apps don't start from your shell, so they don't see your shell's environment variables. Put anything the engine needs in `env`:

- **ElevenLabs:** `ELEVENLABS_API_KEY`
- **Polly:** `AWS_PROFILE`, plus `AWS_REGION` if your profile doesn't set a region
- **Kokoro:** nothing

Polly and ElevenLabs also need `mpv` or `ffplay`. Desktop apps often start servers with a bare `PATH`, so the server also looks in `/opt/homebrew/bin`, `/usr/local/bin` and `~/.local/bin`. If your player lives somewhere else, set `PATH` in `env`.

Then ask the chat to "narrate" or "talk out loud." To pick the engine, name it: "narrate with Polly," "use Kokoro." Without a name, the chat uses `KS_NARRATOR_ENGINE`. Each engine you want to use must be installed and set up, with its credentials in `env`.

### Options

| Variable | Default | Meaning |
|---|---|---|
| `KS_NARRATOR_ENGINE` | first one installed: kokoro, polly, elevenlabs | Which narrator to use. The chat can also choose per conversation |
| `KS_NARRATOR_SKILL_DIRS` | `~/.agents/skills`, `~/.kiro/skills`, `~/.claude/skills` | Folders to search for `narrator-*` skills, separated by `:` (`;` on Windows) |
| `KS_NARRATOR_AGENT` | the chat app's name | Agent name used in the cold open |

## Trying it without a chat app

Send it MCP messages on stdin, one JSON object per line:

```bash
printf '%s\n' \
  '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","clientInfo":{"name":"test"}}}' \
  '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"narrator_start","arguments":{}}}' \
  '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"narrator_speak","arguments":{"message":"Hello from the server.","final":true}}}' \
  | python3 mcp-servers/narrator/narrator_mcp.py
```

If your chat app can only read and write files, use the file-drop bridge instead (`skills/narrator-kokoro/scripts/inbox_watcher.py`). See [the AWS Quick notes](../../docs/narrator-aws-quick-integration.md).

Compatibility: Claude Code, Other (any MCP client that can launch local stdio servers)
