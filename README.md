# KS AI Coding Kit

**Teach your coding agent new tricks.**

Ask your agent to cut a promo video from your screen recordings, caption it word by word, remember a decision for next week, or narrate what it's doing out loud while it works. Each trick here is a small package you add to a project with one command, and it works the same way in [Kiro](https://kiro.dev), [Claude Code](https://docs.anthropic.com/en/docs/claude-code), [Codex](https://openai.com/index/introducing-codex/) and [Cursor](https://www.cursor.com/). After that you just ask; your agent knows when to reach for it.

<!-- Screenshot needed: an agent session using one of the skills (for example, a captioned frame from a motion-graphics-video demo). -->

## What's in the kit

Most of the kit is *skills*. A skill is a folder of instructions, and sometimes scripts, that teaches your agent one capability. Your agent reads a short description of every installed skill, and when a request matches one, it loads the full instructions and follows them. Skills follow the open [Agent Skills](https://agentskills.io/) standard, which is why the same skill works across tools.

### Make videos and pictures

Turn recordings into finished videos, caption them, draw diagrams and read images.

| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; | Name | What it does |
|---|------|-------------|
| <img src="docs/icons/clapperboard.svg" width="31" height="31" style="min-width:31px;max-width:31px" alt="clapperboard icon" /> | [motion-graphics-video](skills/motion-graphics-video/SKILL.md) | Turns screen recordings, stills and a voiceover into a finished demo, promo or explainer video, with title cards, callouts and transitions built in code — no video editor needed |
| <img src="docs/icons/captions.svg" width="31" height="31" style="min-width:31px;max-width:31px" alt="captions icon" /> | [video-captions](skills/video-captions/SKILL.md) | Animated word-by-word video captions from Amazon Transcribe timings, placed where they cover the least, rendered burned-in, as a greenscreen or alpha layer, or as SRT |
| <img src="docs/icons/workflow.svg" width="31" height="31" style="min-width:31px;max-width:31px" alt="workflow icon" /> | [mermaid-diagram](skills/mermaid-diagram/SKILL.md) | Generates static PNG images from Mermaid diagram definitions using the local Mermaid CLI |
| <img src="docs/icons/eye.svg" width="31" height="31" style="min-width:31px;max-width:31px" alt="eye icon" /> | [bedrock-vision](skills/bedrock-vision/SKILL.md) | Analyze images using Bedrock vision models. Returns AI description plus technical metadata. |

### Give your agent a voice

Your agent narrates what it's doing out loud. Pick the engine that suits you: fully offline, ElevenLabs voices, or Amazon Polly with your AWS account.

| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; | Name | What it does |
|---|------|-------------|
| <img src="docs/icons/audio-lines.svg" width="31" height="31" style="min-width:31px;max-width:31px" alt="audio-lines icon" /> | [narrator-kokoro](skills/narrator-kokoro/SKILL.md) | Text-to-speech narrator using Kokoro (local ONNX model) — fast, fully offline speech synthesis with zero API keys or cloud dependencies |
| <img src="docs/icons/audio-lines.svg" width="31" height="31" style="min-width:31px;max-width:31px" alt="audio-lines icon" /> | [narrator-elevenlabs](skills/narrator-elevenlabs/SKILL.md) | Text-to-speech narrator using ElevenLabs streaming API — high-quality cloud voices with low-latency playback |
| <img src="docs/icons/audio-lines.svg" width="31" height="31" style="min-width:31px;max-width:31px" alt="audio-lines icon" /> | [narrator-polly](skills/narrator-polly/SKILL.md) | Text-to-speech narrator using Amazon Polly generative engine — zero API key setup, uses AWS credentials, low-latency streaming |

### Write and share docs

Write READMEs and tutorials people enjoy reading, and turn Markdown into polished Word documents.

| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; | Name | What it does |
|---|------|-------------|
| <img src="docs/icons/file-text.svg" width="31" height="31" style="min-width:31px;max-width:31px" alt="file-text icon" /> | [docs-style](skills/docs-style/SKILL.md) | House style for READMEs and user docs: experience-first intro, setup split by when you need it, plain-words explanations, inviting links |
| <img src="docs/icons/file-text.svg" width="31" height="31" style="min-width:31px;max-width:31px" alt="file-text icon" /> | [doc-convert](skills/doc-convert/SKILL.md) | Document conversion via pandoc with a styled Word template |
| <img src="docs/icons/graduation-cap.svg" width="31" height="31" style="min-width:31px;max-width:31px" alt="graduation-cap icon" /> | [tutorial-jupyter-notebook](skills/tutorial-jupyter-notebook/SKILL.md) | Guide for creating high-quality educational Jupyter Notebooks that teach workflows, patterns, and technical concepts |

### Everyday helpers

Small things that make every session go better.

| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; | Name | What it does |
|---|------|-------------|
| <img src="docs/icons/brain.svg" width="31" height="31" style="min-width:31px;max-width:31px" alt="brain icon" /> | [agent-memory](skills/agent-memory/SKILL.md) | Persistent memory across conversations. Supports project-scoped and user-scoped memories. |
| <img src="docs/icons/shield-check.svg" width="31" height="31" style="min-width:31px;max-width:31px" alt="shield-check icon" /> | [git-guardian](skills/git-guardian/SKILL.md) | Git commit and branching guardian — scans for secrets, large files, archives, and notebook output before committing |
| <img src="docs/icons/clock.svg" width="31" height="31" style="min-width:31px;max-width:31px" alt="clock icon" /> | [current-time](skills/current-time/SKILL.md) | Looks up the current date and time in local and UTC, accurate to the second |
| <img src="docs/icons/hammer.svg" width="31" height="31" style="min-width:31px;max-width:31px" alt="hammer icon" /> | [agent-skill-builder](skills/agent-skill-builder/SKILL.md) | Guides you through creating new Agent Skills, with the full spec bundled for reference. |

### Hooks and agent instructions

There is also one *hook*, an automation that runs at a set moment, such as just before your agent runs a shell command. Hooks are a Kiro feature.

| &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; | Name | What it does |
|---|------|-------------|
| <img src="docs/icons/terminal.svg" width="31" height="31" style="min-width:31px;max-width:31px" alt="terminal icon" /> | [shell-command-explainer](hooks/shell-command-explainer.kiro.hook) | Explains shell commands before execution with safety analysis |

Finally, there are *agent instructions*: standing guidance, such as documentation standards, that gets added to your project's `AGENTS.md` so the agent follows it in every session.

## One-time setup

You do this once per project: add the skills you want, so your agent can find them.

Skills are installed into a folder inside your project that your agent reads, such as `.claude/skills/` for Claude Code or `.kiro/skills/` for Kiro. The installer picks the right folder for each tool.

### With your AI agent

Open your project in Claude Code, Kiro or any coding agent that can run commands, and tell it which skill you want:

```text
Install the video-captions skill from https://github.com/Krxtopher/ks-ai-coding-kit
```

The agent runs the install command for your tool and tells you what it added.

### By hand

You need Node, for `npx`. A few skills need more, such as ffmpeg, an AWS account or an API key; each skill's `SKILL.md` lists what it needs.

1. From your project folder, install a skill. Pass the skill name and your agent (`kiro-cli`, `claude-code`, `codex` or `cursor`, or `*` for all of them):

   ```bash
   npx skills add Krxtopher/ks-ai-coding-kit --skill agent-memory --agent claude-code -y
   ```

   Leave off `--skill`, `--agent` and `-y` to pick from a list instead.

   ```bash
   npx skills add Krxtopher/ks-ai-coding-kit
   ```

2. Hooks and agent instructions use the kit's own installer instead, which needs Python 3.10 or later. Get a copy of the kit:

   ```bash
   git clone https://github.com/Krxtopher/ks-ai-coding-kit.git
   cd ks-ai-coding-kit
   ```

   From that folder, list what's available:

   ```bash
   python install.py list
   ```

   Then install one into your project, naming the project folder and your tool:

   ```bash
   python install.py install shell-command-explainer --dest ~/my-project --tool kiro
   ```

   Add `--dry-run` to see where files would go without writing anything.

## Every day

Use your agent as usual. When you ask for something a skill covers, such as "make a 30-second demo video from these recordings" or "remember that we use DynamoDB for sessions", the agent picks up the skill on its own. You can also name a skill if you want to be sure it's used.

### Options

- **See what's installed.** `npx skills list`
- **Get the latest versions.** `npx skills update -y`
- **Remove a skill.** `npx skills remove agent-memory --agent claude-code -y`

## More

**[Make a video with your agent](skills/motion-graphics-video/SKILL.md).** Hand over some screen recordings and a voiceover and get back a finished demo, promo or explainer, with title cards, callouts and transitions, without opening a video editor. Pair it with [video-captions](skills/video-captions/SKILL.md) for animated word-by-word captions.

**[Skill examples](skills/README.md).** Sample requests for several skills and what the agent does with each, so you can see what to ask for.

**[Installing by hand, tool by tool](docs/manual-install.md).** Where each tool looks for skills, hooks and instructions, if you'd rather copy files yourself.

**[Contributing](CONTRIBUTING.md).** How to add your own skill, hook or instruction set to the kit and send it back.

**[Working on the kit with a coding agent](AGENTS.md).** Point your agent here first when you want to change the kit itself. It covers how the repo is laid out and the conventions every item follows.

## License

[MIT](LICENSE). Icons by [Lucide](https://lucide.dev/), MIT licensed.
