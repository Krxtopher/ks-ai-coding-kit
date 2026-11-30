# Before and after

These rewrites come from the history of the README for [NAIghbors](https://github.com/Krxtopher/naighbors), a small app that shows each coding-agent session as a character in an animated apartment building. Each "before" is a reasonable first draft; each "after" is the version readers liked. The notes say what changed so you can apply the same move to any project. The "before" excerpts were hard-wrapped originally; they are shown unwrapped here so the comparison is about content.

## Example 1: the opening

Before:

```markdown
# NAIghbors

**A miniature world your agents inhabit.**

A cutaway apartment building where every Claude Code or Kiro session lives in its own apartment. Residents walk in when you start a session, work while it runs, wave when it needs you, and wind down when it's done.
```

After:

```markdown
# NAIghbors

**Agent monitoring...with personality.**

Every Claude Code or Kiro session you run comes to life as a character living its life in response to your agents' activity. NAIghbors tucks away neatly to stay out of your way, and provides a relaxing soundscape while you work. It also includes an Agent Skill that makes it easy to create your own apartments using your favourite image and video services.
```

What changed. The tagline now says what the thing is for (monitoring your agents) and adds a twist of personality in four words. The intro stops describing the object ("a cutaway apartment building") and the rules it follows, and starts describing the reader's experience: your sessions come to life, it stays out of your way, it sounds nice while you work. It ends on the standout extra that makes people want to keep reading. A middle draft, "A miniature world that makes monitoring your AI agents fun and useful", was accurate but too long and too generic; shorter and more specific won.

The general move: name the job the reader hires the project for, then tell them how their day feels with it, then tease the best extra. Leave the state machine for the guides.

## Example 2: the setup section

Before:

````markdown
## Set it up with your AI agent

Copy this prompt into Claude Code, Kiro or any coding agent that can run commands:

```text
Clone https://github.com/Krxtopher/naighbors and set it up for me by following the "Setting up NAIghbors" section of its AGENTS.md.
```

The agent checks for Node, clones the repo, connects your agents (after showing you what it will change) and starts the server.

## Set it up by hand

You need Git and Node 18 or later. There is nothing else to install.

1. Clone the repo somewhere it can stay (your agents' hooks point at this copy):

   ```bash
   git clone https://github.com/Krxtopher/naighbors.git
   cd naighbors
   ```

2. Start the server and open <http://127.0.0.1:4747>:

   ```bash
   npm start
   ```

3. Connect your agents, from the repo folder in a second terminal:

   ```bash
   node setup.js --write          # Claude Code: adds hooks to ~/.claude/settings.json
   node setup.js kiro --write     # Kiro IDE and Kiro CLI: writes ~/.kiro/hooks/naighbors.json
   node setup.js all --write      # both
   ```

4. Start a new agent session in any project. Its apartment appears within a second.
````

After:

````markdown
## One-time setup

You do this once per computer: get the code and connect your agents to it.

NAIghbors finds out what your agents are doing through *hooks*. A hook is a small command that an agent runs at key moments, such as when a session starts, when you send a prompt, when it uses a tool and when it finishes. Connecting an agent means adding NAIghbors' hook to the agent's settings. From then on, each of those moments is passed along to the NAIghbors server on your computer, which moves that session's resident to match. Nothing is sent anywhere else.

### With your AI agent

Copy this prompt into Claude Code, Kiro or any coding agent that can run commands:

```text
Clone https://github.com/Krxtopher/naighbors and set it up for me by following the "Setting up NAIghbors" section of its AGENTS.md.
```

The agent checks for Node, clones the repo, connects your agents (after showing you what it will change) and starts the server for the first time.

### By hand

You need Git and Node 18 or later. There is nothing else to install.

1. Clone the repo somewhere it can stay. Your agents' settings will point at the hook in this folder, so moving or deleting it disconnects them.

   ```bash
   git clone https://github.com/Krxtopher/naighbors.git
   cd naighbors
   ```

2. Connect your agents. `setup.js` adds the hook to each agent's settings for you. From the repo folder, run the line for the agents you use:

   ```bash
   node setup.js --write          # Claude Code: adds hooks to ~/.claude/settings.json
   node setup.js kiro --write     # Kiro IDE and Kiro CLI: writes ~/.kiro/hooks/naighbors.json
   node setup.js all --write      # both
   ```

   Run `node setup.js` (or `node setup.js kiro`) without `--write` first to preview the change. Existing settings are backed up before anything is written, and your own hooks are left alone. Agent sessions that were open before this need a restart to pick up the hooks.

## Daily routine

1. Start the server from the repo folder and leave it running:

   ```bash
   npm start
   ```

2. Open <http://127.0.0.1:4747>.

3. Use your agents as usual. A session's apartment appears with its first prompt.

Stop the server with Ctrl+C. Your agents work as usual while it's off; their apartments just aren't shown.
````

What changed. The two "Set it up" sections became one "One-time setup" section with the agent path and the by-hand path as alternatives inside it, and starting the server moved out to "Daily routine", because that is something the reader does every day, not once. Each section now opens by saying when it applies. The word "hooks" was used before it was explained; now a short paragraph says what a hook is, what connecting means and what happens from then on, and ends with the privacy reassurance. The parenthetical "(your agents' hooks point at this copy)" became a full consequence the reader can act on (don't move the folder). The preview-before-write note and the backup reassurance sit right under the command that writes. The vague promise "Its apartment appears within a second" became what actually happens, plus what to expect when the server is off.

The general move: split steps by how often the reader does them, explain the one concept setup depends on before the steps, and put each reassurance next to the worry it answers.

## Example 3: the closing links

Before:

```markdown
## More

- [How it works](docs/how-it-works.md): states, timings, debug pages and the building art.
- [Making apartments](docs/apartments.md): what's in an apartment and how to build your own.
- [Working on NAIghbors with a coding agent](AGENTS.md).
```

After:

````markdown
## More

**[Make your own apartments](docs/apartments.md).** Dream up a room (a greenhouse, a submarine, a wizard's study) and give your agents somewhere new to live. NAIghbors includes an Agent Skill that turns a single picture, or just an idea, into a finished apartment. It proposes a plan for your approval, then makes the clips one at a time and shows you each one.

To start, open Claude Code or Kiro in the repo folder and tell it:

```text
Help me build a new apartment.
```

Generating the clips costs money, so set up a generation service first (the guide explains how). The agent shows you its plan and asks before it spends anything.

**[How it works](docs/how-it-works.md).** What makes a resident walk in, wave for you or head home, plus the settings you can change.

**[Working on NAIghbors with a coding agent](AGENTS.md).** Want to change the app itself? Point your agent here first. It covers how the code is laid out, how to test a change and the project's ground rules.
````

What changed. Bullets that listed a guide's contents in the author's terms ("states, timings, debug pages") became short paragraphs that say what the reader gets, in the reader's terms ("what makes a resident walk in, wave for you or head home"). The creative, most-wanted guide moved to the top and got a copy-paste starter prompt. The cost is mentioned once, plainly, with the reassurance that matters (it asks before spending), and the details are left to the guide. The `AGENTS.md` link now says who it is for.

The general move: sell each link with what the reader will be able to do, order by appetite rather than by how the docs folder is arranged, and keep fine print to one honest sentence.
