# Narrator Polly

A text-to-speech skill that gives your AI coding assistant a voice using Amazon Polly's generative engine. It streams synthesized speech and plays it back in real-time through your system's audio player (mpv or ffplay).

The skill works with any AI coding tool that supports agent skills — Kiro, Claude Code, Cursor, Codex, etc.

## Quick Start

1. Install an audio player: `brew install mpv`
2. Ensure your AWS credentials are configured (`aws sts get-caller-identity` should succeed)
3. Create the skill's virtual environment and install its packages: `python3 <skill-path>/scripts/setup_venv.py` (`python` on Windows). The narrator's scripts run with `<skill-path>/.venv/bin/python3`, never the system Python.
4. Activate the skill in your AI coding tool

That's it. The assistant will start narrating its work aloud.

## Configuration

All settings live in `config.json` at the skill root directory. This is the single source of truth — no environment variables are needed.

```json
{
  "voice": "random",
  "speed": "medium",
  "region": "us-west-2",
  "endpoint_url": null,
  "profile": null
}
```

| Field | Purpose | Default |
|-------|---------|---------|
| `voice` | `random` draws one of the personality's voices each session; a name from `voices.yaml` or a Polly voice ID pins it | `random` |
| `speed` | Speech rate: x-slow, slow, medium, fast, x-fast | `medium` |
| `region` | AWS region for Polly calls | `us-west-2` |
| `endpoint_url` | Custom Polly endpoint URL | Standard endpoint |
| `profile` | AWS credential profile name | Default profile |

Edit the file directly, or ask your coding agent to change it — it knows how to update the config.

### Example: Always Ruth

```json
{
  "voice": "ruth",
  "speed": "medium",
  "region": "us-west-2"
}
```

## Resolution Order

Each setting is resolved in this order (first match wins):

1. CLI flag (e.g. `--voice`, `--region`)
2. `config.json` in the skill directory
3. Built-in default

## Voices

Each session draws a voice at random from the active personality's voices, so the narrator sounds a little different every time, and two sessions running at once sound different from each other. The catalog in `voices.yaml` holds Polly's 21 English generative voices, from American and British to Irish, Australian, Indian and South African English. Ask your agent to "switch to Brian" for the rest of a session, or to "always use Ruth" to pin one. See [REFERENCE.md](REFERENCE.md#voices) for the details.

## Customization

- **Change the personality/tone:** Edit `personality.md` in the skill directory
- **Reset personality:** Copy `default-personality.md` over `personality.md`

## Troubleshooting

| Problem | Solution |
|---------|----------|
| No audio plays | Install mpv (`brew install mpv`) or ffplay |
| `ExpiredTokenException` | Refresh your AWS credentials for the profile |
| `ThrottlingException` | Wait a moment and retry; generative engine has lower TPS limits than standard |
| Silent output (0 bytes) | Try a different voice or region — see the [known issues](#known-issues) section |

## Known Issues

- The **Matthew** generative voice may return empty audio streams or persistent throttling on some accounts (as of July 2026). Ruth and other voices are unaffected. Use Ruth as the default.

## Cost

Generative engine: ~$30 per million characters. A typical coding session with 20–40 short utterances costs roughly $0.06–$0.12.
