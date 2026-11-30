# Installing by hand

`npx skills` and `install.py` put each item in the right place for you. If you'd rather copy files yourself, this is where each tool looks. Paths are relative to your project's root folder.

| What | Kiro | Claude Code | Codex and Cursor |
|------|------|-------------|------------------|
| Skills | `.kiro/skills/<name>` | `.claude/skills/<name>` | `.agents/skills/<name>` |
| Hooks | `.kiro/hooks/<name>` | Not supported | Not supported |
| Agent instructions | `AGENTS.md` | `CLAUDE.md` or `AGENTS.md` | `AGENTS.md` |

Copy a skill's whole folder, not only its `SKILL.md`, since many skills bundle scripts and assets. Agent instructions are added to the end of the file rather than replacing it.

For more on how each tool names and reads instruction files, see [agent-instructions/README.md](../agent-instructions/README.md).
