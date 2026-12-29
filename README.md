# How I run a team of AI agents

This is the setup I use to build [cambiosjvv.es](https://cambiosjvv.es), a live payments app. I'm not a
traditional programmer: I decide what to build, the agents write the code, and I test the result and merge it.

The agents wrote these files too, from rules I set and problems I ran into. This is a cleaned-up copy, without the
app's private details.

The agents also work from a folder of notes. [How to build a knowledge base](knowledge-base) is a step-by-step guide,
with templates and a search script.

## The idea

| Role | What it does | Limits |
| --- | --- | --- |
| [Orchestrator](orchestrator/ORCHESTRATOR.md) | Plans, designs, delegates and checks | Starts only when I say go ahead |
| [Builder](builder/BUILDER.md) | Writes the code | One build at a time, with a memory limit and a cost line at the end |
| [Reviewer](reviewer/REVIEWER.md) | Looks for what really breaks | Read-only, can't start other agents, aims for about 8 tool calls |
| [Helpers](agents) | Look things up, make exact edits, build one defined piece | Smaller models where possible; none can start another agent |

The builder and the reviewer come from a different provider than the orchestrator, and **no session approves its
own work**. The care follows the risk: a typo gets a quick check, and anything with money, logins or data gets its
plan reviewed before the build.

## What I measured

- **Waiting was the biggest waste.** Across 66 builds, 37% of the builder's tokens went on asking whether commands had
  finished. One [check script](scripts/check) that waits and returns a short summary replaced that.
- **Long sessions are expensive.** Fix rounds that resumed the build session used 40% of the builder's tokens. Now a
  fresh session gets a short handoff.
- **A strong reviewer can be affordable.** A typical review uses about 420,000 input tokens, against about 2.4
  million for a typical build. I ran 56 review sessions in 17 days.
- **Summaries lose decisions.** When a long session summarises itself, [a hook](hooks/keep-messages.py) puts my own
  messages back word for word. In a test on 14 real sessions, none of 191 messages was missing.
- **More rules made things slower.** When a small task took over an hour, I cut the shared rules by about 70%. Now
  every new rule has to name the problem that caused it.

## What hasn't worked yet

I made the main sessions shorter to spend less. The context sent per request fell 32%, but the estimated cost per request
rose about 18%, probably because less of it came from the cache. It's one week against another, with different work, so
I'm still looking into it.

## What's in here

- `orchestrator/`: the rules for the main session
- `builder/`: the builder's rules, its launcher and the cost counter
- `reviewer/`: the reviewer's rules, its read-only profile and its launcher
- `agents/`: four helper definitions for Claude Code
- `hooks/`: the script that keeps my messages, with example settings
- `scripts/`: `check` runs every check in one call, `token-usage` shows where the tokens go
- [`knowledge-base/`](knowledge-base): how to build the folder of notes the agents read, with templates and a search script

It's written for Claude Code and Codex on Linux. Treat it as a working example to adapt, not a package to install.

Made by José Reyes · [LinkedIn](https://www.linkedin.com/in/josereyesjvv)
