---
name: faq-shortcuts
description: Turn the questions and instructions a user keeps typing into a project into short slash-command skills, mined from their real Claude Code, Codex and Cursor session history and git log. The shortcuts load in Claude Code, Codex and Cursor. Use when the user says they ask the same things every day, wants an FAQ or shortcuts or abbreviations for a project, wants to "stop writing the whole command", or asks what they repeat most.
argument-hint: "[project dir, default cwd] [--source all|claude|codex|cursor] [--since YYYY-MM-DD]"
---

# FAQ shortcuts from your own history

People working with an agent on one project type the same asks over and over: "how many
signed up", "did it go out?", "send a reminder to those who haven't…". Each time the agent
starts cold and has to relearn the traps. This skill mines what was actually asked and
turns the most repeated asks into short project skills (`/joined`, `/sent`, `/remind`…).
Each one records the right tool and the mistakes already made on that path.

Build from evidence, not from guesses about what might be useful.

## 1. Collect the asks

The script sits next to this file, not in the user's project, so call it by the skill's
own folder (the directory holding this SKILL.md):

```bash
python3 <skill_dir>/scripts/extract_asks.py <project_dir> --min-words 3 [--source all|claude|codex|cursor] [--since YYYY-MM-DD] > <scratch>/asks.tsv
```

`--min-words 3` drops "ok", "yes", "push" and other replies that carry no intent.
On Windows, run it with `python` instead of `python3`. This prints every prompt typed in
that project's sessions, oldest first, as
`date<TAB>source<TAB>prompt`. It reads Claude Code (`~/.claude/projects/`, plus
`~/.claude/history.jsonl` for sessions older than the 30 days Claude Code keeps
transcripts), Codex (`~/.codex/sessions/`, or `$CODEX_HOME`) and Cursor (its
`state.vscdb` SQLite store) by default, and skips subagent turns and scripted runs such as
`codex exec`, because nobody typed those. An ask repeated across tools counts as one
cluster. Cursor chats opened without a folder belong to no project, so they are not read.

A line like `cursor: checked, nothing for this folder` means that tool was checked and has
no history here, not that it isn't supported; report it that way. The first run asks the
user to allow the script to read their history; if that is refused, say so and stop rather
than guessing from the commit log alone.

Write the output to a scratch location, not into the repo, because prompts can contain
names and emails. Pasted keys, tokens, passwords and credentials in URLs are already
replaced with `[REDACTED]`; never use `--no-redact` here.

Check the line count first (`wc -l`). Below about 30 lines there is too little history to
show repeats: say so, propose at most one or two shortcuts from the commit log, and suggest
running again after more sessions. Never invent asks the history doesn't show. Above about 1,500 lines, don't load it all at once:
rerun with `--since` set to the last 90 days, or read it in chunks and keep a running tally
of clusters. Recent asks matter most, because they show what the user still repeats.

For a quick first look, `--top 20` (same flags, minus `--min-words`) prints the most
repeated wordings as `count<TAB>last_date<TAB>example prompt`. It only merges near-identical
wording, so its counts are a floor and it misses asks phrased differently each time. Use it
to orient, never in place of clustering the full list in step 2.

Also read the commit subjects (`git log --format='%ad %s' --date=short`). Commits show which
*operations* recur, like repeated `send-*`, `sync-*` and `import-*` scripts. Prompts show how
the user *phrases* them.

## 2. Cluster by intent, then count

Read the whole list. Group prompts that want the same outcome whatever their wording
("how many joined", "how many confirmed", "how many members now" → one head-count ask).
Count each cluster and keep 2–3 verbatim phrasings, which become the description's triggers.

Mark each cluster **read** or **write** by what the asks let the agent change. A read
cluster only looks things up and reports. A write cluster edits files, sends, deploys or
deletes. Keep the two apart even when the wording is almost the same: "check the point
mapping" and "fix the point mapping" are two clusters, and they become two shortcuts. If
one cluster holds both kinds of ask, split it and count each part on its own.

Give each cluster a confidence, because a count is only as good as the grouping under it:
- **high**: the prompts ask for the same outcome in nearly the same words.
- **medium**: the wording varies, and every prompt still clearly wants the same outcome.
- **low**: some prompts were a judgement call. Give the count as a range (such as 12–20)
  and say which phrasings were doubtful.

A cluster earns a shortcut when:
- it recurs (roughly 5+ times, or on most working days), and
- it takes more than one lookup to answer properly, or it has already gone wrong at least
  once. Look for follow-ups like "you did it wrong", "why did you…", "did you check…".

Drop one-offs and anything a single command already answers.

## 3. Check what already exists

List `.claude/skills/`, `.claude/commands/`, `.agents/skills/` and the project's CLAUDE.md
and AGENTS.md. Extend an existing skill instead of adding a near-duplicate. Then find the
project's existing tools for each cluster, such as scripts, CLI commands and API routes.
**A shortcut should point to the tool that exists.** Don't write a new one.

Read those tools' headers and the commits that fixed them. The traps you find there are the
most valuable part of each skill.

## 4. Propose before writing

This step is the dry run for the whole skill: nothing is written until the user has seen
it and picked. Show a short table with these columns:

| Shortcut | Replaces | Count | Confidence | Access | May edit |
|---|---|---|---|---|---|
| `/mapping` | "check the point mapping" | 18 | high | read | nothing |
| `/fixmap` | "fix the point mapping" | 6 | medium | write | `config/points.csv` |

Under the table, list 2–3 verbatim phrasings for each row, taken from the redacted list, so
the user can see what was grouped. For a write shortcut, "May edit" names the files or
paths it is allowed to change, and what it sends or deploys if it does that. Take them from
the existing tool and the commits behind the asks. If you cannot name them, say so in the
row and do not guess.

Put the low-confidence rows last and say what made them doubtful. Let the user pick, and
let them move a phrasing to another row or drop it before anything is written. Short names
beat descriptive ones here, because the point is less typing. Use one lowercase word, and
never shadow a built-in command.

## 5. Write each skill

`.claude/skills/<name>/SKILL.md`, committed with the project so it travels. Claude Code
and Cursor load skills from `.claude/skills/`. Codex loads them from `.agents/skills/`, so
link each one there as well:

```bash
mkdir -p .agents/skills && ln -s ../../.claude/skills/<name> .agents/skills/<name>
```

Link each skill folder, not `.agents/skills` itself: Codex follows a symlinked skill folder
but does not scan a symlinked `.agents/skills`.

The skill file itself:

```markdown
---
name: <short>
description: <what it does>. Use for "<verbatim phrasing 1>", "<phrasing 2>", "<phrasing 3>".
argument-hint: "[optional arg]"
---
# <What it answers>

Report only / Dry run first — **never <write/send> from this skill without a yes.**

## Query / tool       ← the existing script or query, with its real flags
## Traps              ← only ones that actually happened, each with the consequence
## Report             ← exactly what to print, then ask
```

Rules:
- **Split reading from acting.** Question skills only report. Action skills dry-run, show the
  list with every exclusion and its reason, then apply only after a yes.
- **Name what a write skill may edit.** Copy the "May edit" entry the user approved in
  step 4 into the skill, under its first line. Anything outside that list needs a new yes.
- **Point to the source for every trap**, like the script header, commit or incident. If you
  can't trace a trap to something that happened, leave it out.
- Verify every field, flag and file name against the code before you write it down. A
  shortcut that cites a wrong column fails silently on the day it's needed.
- Keep a skill short enough to read in a minute. Leave out history, keep the lesson.
- Quote the frontmatter `description` if it contains `: ` or ` #`, or YAML will truncate it.

## 6. Make them findable

Add a table to the project's CLAUDE.md (and AGENTS.md, if the project has one) that maps
each shortcut to the sentence it replaces. It serves as both documentation and a reminder
to use it.

## Report

The shortcuts added, the ask each replaces with its count, and any frequent cluster you
deliberately left out and why.
