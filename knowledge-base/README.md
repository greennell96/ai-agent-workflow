# How to build a knowledge base your AI agents can use

AI agents start every session knowing nothing about you. My fix is a folder of plain text notes that they read before
they work and update when they finish. I open the same folder in [Obsidian](https://obsidian.md) to read it myself.

I've used mine since May 2026. It holds about 100 notes: my projects, decisions, open work and the rules the agents
follow. This is how it's set up, what I measured, and what I'd skip.

## Start in 20 minutes

1. **Make a folder** and open it in Obsidian as a vault. You don't need any plugins.
2. **Put it in Git**, in a private repository. When an agent breaks a note, you can get the old one back.
3. **Copy the [templates](templates)**: `CLAUDE.md` (the rules), `HOME.md` (the index) and `PENDING.md` (open work).
4. **Copy [`find-note.py`](find-note.py)** into a `SCRIPTS/` folder inside the vault.
5. **Write one note about one project**, with the [note template](templates/Project%20-%20Topic.md). Then ask your agent a question
   that only that note can answer.

If you use Codex, add an `AGENTS.md` that says "Read and follow `CLAUDE.md`".

## The rules that matter

**One fact, one note.** Every fact has one home and other notes link to it. When a fact changes, search for the old
wording too, or two notes will disagree and the agent may believe the wrong one.

**Name notes `Project - Topic.md`.** The name counts most in the search, and you can tell what a note is from a list.

**Describe each note at the top.** Add a one-line description and a few tags, including the words you'd really type. I
write in two languages, so I tag in both.

**Keep open work in one list.** One short item per task: what it is, where it stands, the next step. Details go in the
project's note. The agent searches for its item and doesn't need the rest.

**Park, don't delete.** When a project ends, its notes leave the search results but stay in the folder.

**Text only.** No PDFs, images or spreadsheets. Take out what matters, write it down, and keep the original elsewhere.

**Never store passwords or keys.** Every agent that opens the folder can read everything in it.

## Where a rule goes

Rules that load in every session cost tokens every time, so put each one as low as it can go:

| Where | Loads | Use it for |
| --- | --- | --- |
| Global rules file | Every session, everywhere | Safety limits, how you like to work |
| `CLAUDE.md` in the knowledge base | Sessions in that folder | How notes are organised |
| `CLAUDE.md` in a code project | Sessions in that project | That project's own rules |
| A normal note | Only when needed | Step-by-step instructions |

Give each file that always loads a size limit; mine are between 1,200 and 5,000 bytes. If a new rule doesn't fit, an old
one has to go. Every new rule also has to name the problem that caused it.

## Finding the right note

`find-note.py` ranks your notes for a few words and names the section to open:

```
$ python3 SCRIPTS/find-note.py "card refund declined"
 Score  File
 13.41  Shop/Shop - Payments.md
         how card payments, refunds and failures work
         § Refunds (line 11)
```

It's plain word matching, with no AI and nothing to install. A word in the file name counts 3, in the tags or
description 2, and in the text 1. Rare words count more than common ones. It ignores accents, understands simple plurals,
and searches all my active notes in under a second.

## What I measured

I went through a month of logs, 746 agent sessions:

- **A tool nobody mentions doesn't get used.** I like my search script a lot, and the agents had used it for two real
  searches. The rule about it was in a file that most sessions never load. One line in the global rules fixes that.
- **Agents don't read long lists whole.** They opened my open-work list about 1,300 times and read all of it 8 times.
  Long items cost more than a long list.
- **Unused things pile up.** Three scripts had no use in a month. With their tests and instructions they came to more
  than 3,300 lines, so I removed them.
- **Test the search with your own questions.** I keep 45 searches with the note each one should find. Rewriting the
  script barely changed the ranking: of 37 everyday searches, the right note came first in 31, up from 30. What improved
  was the speed, from about 2 seconds to under one, and knowing which section to open.

## What I'd skip

- Folders inside folders. One per project is enough to start.
- A dashboard, or a plugin for every idea.
- Writing notes "just in case". Write one when you've had to explain something twice.

## At the end of a session

Have the agent do three things: update the item in `PENDING.md`, save new facts in the note that owns them, and commit.
Without this the notes go stale, and an agent will trust a stale note as much as a fresh one.
