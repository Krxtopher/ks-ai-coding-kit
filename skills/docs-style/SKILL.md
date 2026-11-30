---
name: docs-style
description: >
  House style for READMEs and user-facing docs: open with what it is like to use the thing, show it straight away, organise by when the reader needs each step, give the easy path first, explain every new idea in plain words, and keep the README to getting started.
  Use this skill whenever you write, rewrite, restructure or review a README, a getting-started page, a setup or install guide, or any Markdown under docs/ that people (not agents) will read, even if the user only says "tidy up the README" or "document this".
  Not for AGENTS.md, code comments, API reference generated from code, or commit messages.
compatibility: Kiro IDE, Claude Code, Codex, Cursor
metadata:
  author: ks-ai-coding-kit
  version: "1.0"
---

# Docs Style

This skill makes READMEs and user guides read like a friendly, confident tour of the project. The reader is a person deciding whether to try the thing and then trying it. They don't know the internals, they skim, and they want to get to the good part quickly. Every rule below serves that reader.

Before writing, read the project's code and existing docs well enough to describe what the user actually sees and does. Never invent features, commands, numbers or safety claims; if you can't confirm something, leave it out or ask.

## The principles

**1. Open with the experience, not the mechanism.** Start with the project name, then a short, punchy tagline in bold (a handful of words, with some personality). Follow it with two to four sentences about what it is like to use the thing: what the reader sees, what changes in their day, what it feels like. Save how it works for later or for `docs/`. "Every session you run comes to life as a character" beats "A dashboard that renders hook events from your agent sessions."

**2. Show it straight away.** Put a screenshot, GIF or short demo right after the intro, before any setup. Give it alt text that describes what is happening in the picture, not just "screenshot". If there is no image yet, leave a clear placeholder and tell the user one is needed; a terminal-only tool can show a short sample of its output instead.

**3. Organise by when the reader needs it.** Use headings that match the reader's timeline, such as "One-time setup" (once per computer or project) and "Daily routine" or "Every day" (what they do each time), instead of "Installation" and "Usage". Open each section with one sentence saying when and how often it applies ("You do this once per computer: get the code and connect your agents to it."). Steps that happen once never sit in the daily list, and the reverse.

**4. Easy path first.** When a coding agent could do the setup, lead with "With your AI agent": a copy-paste prompt in a `text` code block, then one sentence on what the agent will do (including that it shows changes before making them, if true). Then "By hand", with the prerequisites in one line ("You need Git and Node 18 or later. There is nothing else to install.") and numbered steps. The by-hand steps must stand alone for someone who skipped the prompt.

**5. Introduce each idea before you rely on it.** The first time a concept appears that the reader might not know (a hook, a daemon, a token, an adapter, a config file), stop and explain it in plain, friendly words: what it is, what it does for them, and why it matters. Do this before the steps that use it, not after. Explain the consequences that affect the reader too ("Clone the repo somewhere it can stay. Your agents' settings will point at this folder, so moving or deleting it disconnects them."). Never assume the reader knows the internals. See example 2 in [references/examples.md](references/examples.md) for the model paragraph.

**6. One command per code block, with a line on what it does.** Each command (or a short group of alternatives the reader picks one of) goes in its own fenced block with a language tag, preceded by a sentence saying what it does and where to run it. Aligned trailing comments are fine to tell alternatives apart. When a command writes, deletes or changes settings, show the safe preview (dry run, `--check`, no `--write`) before it and say what is backed up or left alone.

**7. Reassure plainly where it's true.** Readers worry about their data, their settings and their machine. Answer those worries in short, direct sentences, placed right where the worry arises: "Nothing is sent anywhere else." "Existing settings are backed up before anything is written." "Your agents work as usual while it's off." Only say what you have checked in the code. If something does leave the machine or cost money, say that just as plainly.

**8. End with inviting links.** Close with a "More" section (then License). Each link is a short paragraph, not a bullet: the linked title in bold as the lead-in, then a sentence or three previewing what the reader gets from it, written to make them want it. Order by what readers will want most, which is usually the fun or creative thing first and internals last. A link to `AGENTS.md` speaks to people who want to change the project with a coding agent. A popular next step can carry its own copy-paste starter prompt.

**9. Keep the README to getting started.** The README gets a reader from curious to running, then points onward. Reference tables, settings, architecture, limits, troubleshooting and deep how-tos go in `docs/` guides. Agent-only notes (code layout, test commands, ground rules) go in `AGENTS.md`. A short "Options" subsection for the two or three things nearly everyone needs (a port clash, uninstalling) is fine.

**10. Plain Markdown, written as prose.** Prefer paragraphs to bullets for anything explanatory; save bullets for real lists of parallel items and numbered lists for steps. Never hard-wrap: each paragraph and each list item is one line, however long, so diffs stay clean and the text reflows anywhere. Use standard Markdown (HTML only for centring an image). Leave costs, rate limits, model names and other fine print to the guides, with at most one plain sentence in the README if the reader needs to know before starting ("Generating the clips costs money, so set up a service first. The agent asks before it spends anything.").

## Voice

Write to the reader as "you". Use short, concrete sentences and everyday words; "start", "connect", "open" over "initialise", "integrate", "instantiate". Be warm and a little playful in the intro and the More section, and precise in the steps. No marketing filler ("blazingly fast", "seamless", "powerful"), no emoji in headings, no exclamation marks in instructions. Match the project's own spelling and terms consistently.

## README outline

Use this shape for a new README and as the target when restructuring one. Drop sections that don't apply rather than padding them.

````markdown
# Project Name

**Short, punchy tagline.**

Two to four sentences on what it's like to use: what you see, what it does for you, one standout extra.

<p align="center">
  <img src="docs/screenshot.png" alt="What the picture shows, in a sentence" width="560">
</p>

## One-time setup

One sentence: when you do this and what it achieves.

A plain-words paragraph introducing the one idea setup relies on, what it means for the reader, and a reassurance if true.

### With your AI agent

Copy this prompt into Claude Code, Kiro or any coding agent that can run commands:

```text
Clone <repo-url> and set it up for me by following the "<section>" section of its AGENTS.md.
```

One sentence on what the agent does, including that it shows you changes first.

### By hand

You need <prerequisites>. There is nothing else to install.

1. Step, with any consequence the reader should know.

   ```bash
   command
   ```

2. Step. Say what the command does and where to run it.

   ```bash
   command --write
   ```

   Run it without `--write` first to preview. What is backed up, what is left alone.

## Daily routine

1. What to start or open.
2. What happens as they use it.

How to stop it, and what happens when it's off.

### Options

- **Common need.** One line.
- **Uninstall.** One line.

## More

**[Most-wanted guide](docs/guide.md).** Why the reader wants it and what they'll be able to do.

**[How it works](docs/how-it-works.md).** What it explains, in reader terms.

**[Working on Project with a coding agent](AGENTS.md).** Who it's for and what it covers.

## License

[MIT](LICENSE)
````

The agent prompt only works if `AGENTS.md` really has the setup section it names. If it doesn't, write that section too (in `AGENTS.md`'s own style) or drop the agent path and tell the user.

## Guides in docs/

Guides go deeper but keep the same manners. Open with a sentence or two on what the guide covers and the one fact the reader needs first. Explain terms before using them. Use tables for reference material (settings with defaults, states, pages and URLs) and prose for reasoning and how-tos. Put the safe, free or common path before the costly or rare one, and state costs and limits plainly here rather than in the README. Link back to related guides by name.

## When reviewing

When asked to review or tidy docs, check them against the list below, then propose or make focused edits. Explain each change in reader terms ("readers hit 'hooks' before it's explained"), and keep the author's voice and any facts you can't verify.

## Checklist

- The tagline is short and has personality; the intro is about the experience, not the mechanism.
- A screenshot or demo with descriptive alt text comes right after the intro.
- Sections follow the reader's timeline (one-time, then every day), each opening with when it applies.
- The agent prompt comes before the by-hand steps, and the by-hand steps stand alone.
- Every unfamiliar idea is explained in plain words, with why it matters, before anything relies on it.
- Every command has its own block and a line on what it does; previews come before writes.
- Safety and privacy reassurances are present where true, and every one is verified.
- The More section uses short, inviting paragraphs, most-wanted first.
- Reference detail lives in `docs/`, agent notes in `AGENTS.md`.
- No hard-wrapped lines, bullets only for real lists, fine print left to the guides.

## Examples

[references/examples.md](references/examples.md) has three before-and-after rewrites from a real README's history: the opening, the setup section, and the closing links. Read it before writing or restructuring a README, since the examples show the tone better than the rules can.
