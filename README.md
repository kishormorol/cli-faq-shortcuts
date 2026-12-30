# cli-faq-shortcuts

[![License](https://img.shields.io/github/license/kishormorol/cli-faq-shortcuts?style=flat)](LICENSE)
[![Release](https://img.shields.io/github/v/release/kishormorol/cli-faq-shortcuts?style=flat)](https://github.com/kishormorol/cli-faq-shortcuts/releases)
[![Tests](https://github.com/kishormorol/cli-faq-shortcuts/actions/workflows/test.yml/badge.svg)](https://github.com/kishormorol/cli-faq-shortcuts/actions/workflows/test.yml)
[![Works with](https://img.shields.io/badge/works%20with-Claude%20Code%20·%20Codex%20·%20Cursor-7c3aed?style=flat)](#install)
[![Stars](https://img.shields.io/github/stars/kishormorol/cli-faq-shortcuts?style=flat)](https://github.com/kishormorol/cli-faq-shortcuts/stargazers)
[![Awesome LLM Projects](https://awesome-llm.su/badge/kishormorol/cli-faq-shortcuts.svg)](https://awesome-llm.su/en/projects/kishormorol/cli-faq-shortcuts)

**Stop typing the same long request to your coding agent every day.** This
[Agent Skill](https://agentskills.io) reads your own history, finds the asks you keep
repeating, and turns each one into a short command, like `/sent` or `/project billing`.
It works in Claude Code, Codex and Cursor.

**[See the project site](https://kishormorol.github.io/cli-faq-shortcuts/)** for the short version.

- **Built from what you actually typed.** On one real project, a single ask had been
  typed 230 times in different words. You see the counts and pick which become shortcuts.
- **Secrets stay out.** API keys, tokens and passwords you pasted into old prompts are
  replaced with `[REDACTED]` before your agent reads the list.
- **Nothing to install but the skill.** The extractor is standard-library Python: no
  packages, API keys or network calls. Intent grouping happens in your coding agent.

![Demo in three steps. One command prints the requests typed most often. The agent groups them by meaning and proposes shortcuts, and the user picks two. Then typing /sent checks the newsletter delivery. The history is made up.](https://raw.githubusercontent.com/kishormorol/cli-faq-shortcuts/gh-pages/demo.gif)

Step 1 is the script's real output for a made-up history. Steps 2 and 3 are illustrations,
not a live agent recording.
[Watch it as a video](https://kishormorol.github.io/cli-faq-shortcuts/demo.mp4)
· [Release notes](https://github.com/kishormorol/cli-faq-shortcuts/releases)
· [Changelog](CHANGELOG.md)

## Try it first, nothing to install

On macOS or Linux, with Python 3.9+, run this from a project folder you have worked in
with Claude Code, Codex or Cursor:

```bash
curl -fsSL https://raw.githubusercontent.com/kishormorol/cli-faq-shortcuts/main/scripts/extract_asks.py | python3 - . --top 10
```

It prints up to ten asks you typed more than once in that folder, most repeated first, with
how many times and when you last typed each. The script ([read it first](scripts/extract_asks.py), it is one file)
only reads the history files already on your machine, replaces pasted secrets with
`[REDACTED]`, and prints to your terminal. It makes no network calls and saves nothing;
the only download is `curl` fetching the script itself.

Example output (invented, to show the format):

```text
23	2026-12-19	did the newsletter go out to everyone?
11	2026-12-18	how many people signed up this week, not counting test accounts?
6	2026-12-02	any update on the billing migration? what's blocked?
```

This quick view only groups requests worded almost the same way. The skill goes further:
your agent groups asks by intent, however they were worded, and turns the ones you pick
into shortcuts. The difference on one real project:

![In one real project, the most repeated exact request was typed 14 times. Grouped by meaning, the top request was typed 230 times. Each dot is one time.](https://raw.githubusercontent.com/kishormorol/cli-faq-shortcuts/gh-pages/readme-count.png)

## Install

**1. Install the skill** (macOS / Linux, needs `git` and Python 3.9+; on Windows see [Windows](#windows)):

```bash
git clone https://github.com/kishormorol/cli-faq-shortcuts ~/.agents/skills/faq-shortcuts
mkdir -p ~/.claude/skills && ln -sfn ~/.agents/skills/faq-shortcuts ~/.claude/skills/faq-shortcuts
```

**2. Open your project** in Claude Code, Codex or Cursor, in a new session.

**3. Ask** *"what do I keep asking in this project?"*, or type `/faq-shortcuts` in Claude Code.

You'll get a table of your most repeated asks with how often you typed each. Pick the
ones you want and they become shortcuts in that project.

> The repo is `cli-faq-shortcuts`; the skill it installs is called **`faq-shortcuts`**.

If it saves you typing, a star helps other people find it.

## What you get

| You kept typing | You type now |
|---|---|
| "how many people signed up this week, not counting test accounts?" | `/signups` |
| "did the newsletter actually go out? did it reach everyone?" | `/sent` |
| "any update on the billing migration? what's blocked?" | `/project billing` |
| "add this CSV of new customers, skip the ones we already have" | `/import new.csv` |

Each shortcut is a small file in your project, `.claude/skills/<name>/SKILL.md`, for example:

```markdown
---
name: sent
description: Check whether a batch email actually reached people. Use for "did the
  newsletter go out?", "did it reach everyone?", "did X get the email?".
---
# Did it go out

Report only. Never re-send from this shortcut.

## Query
scripts/email-status.js --batch <name>   ← the script your project already has

## Traps
- A "delivered" status to a shared inbox proves nobody read it (happened 3 May).

## Report
Sent / delivered / bounced counts, then the bounced addresses. Then ask.
```

The shortcuts point at the scripts and queries **your** project already uses, and they
record the mistakes already made on that path. `/sent` checks the send record, not the
earlier message where the agent said it sent it. So a shortcut is shorter to type, and it
verifies the outcome instead of trusting a previous claim. Anything that writes or sends
does a dry run first and waits for your yes, so a typo stops at the preview.

## How it works

![Four steps. Collect: a local script lists every prompt you typed and hides the secrets it recognises. Group: your coding agent groups them by meaning. Choose: you pick which become shortcuts. Write: each pick becomes a small SKILL.md.](https://raw.githubusercontent.com/kishormorol/cli-faq-shortcuts/gh-pages/readme-flow.png)

1. **Collect.** `scripts/extract_asks.py` prints every prompt you typed in the project,
   from Claude Code, Codex and Cursor history. It skips subagent turns and scripted runs,
   because you didn't type those.
2. **Cluster.** The agent groups prompts by intent, whatever the wording, and counts them.
3. **Check.** It looks for shortcuts you already have and the tools your project already has.
4. **Propose.** You get a table of shortcut, the ask it replaces, how often you asked, how
   confident the grouping is, whether the shortcut only reads or also writes, and which
   files a write shortcut may edit. A few of your own phrasings are listed under each row.
   "Check the mapping" and "fix the mapping" stay two shortcuts. Nothing is written yet.
   You pick.
5. **Write.** Each chosen shortcut becomes a `SKILL.md` in `.claude/skills/`, linked into
   `.agents/skills/` so all three agents load it, committed so your team gets it too.
6. **List.** A table in `CLAUDE.md` / `AGENTS.md` maps each shortcut to the sentence it replaces.

## Commands

```bash
# inside your project, in Claude Code
/faq-shortcuts                        # find your repeated asks and propose shortcuts
/faq-shortcuts --since 2026-06-01     # only look at recent history
/faq-shortcuts --source codex         # only what you asked Codex

# the extractor on its own: no agent, nothing leaves your machine
E=~/.agents/skills/faq-shortcuts/scripts/extract_asks.py
python3 "$E" . --top 10               # your ten most repeated asks, most frequent first
python3 "$E" .                        # every matching prompt, oldest first
python3 "$E" . --since 2026-09-01 | wc -l   # how many since September
python3 "$E" . --format jsonl         # structured records for your own scripts
```

`--top` only groups wording that is nearly the same, so it undercounts what you really
repeat. On one real project, the most repeated exact request appeared 14 times. Grouped by
intent, however it was worded, the top ask had been typed **230 times**. That grouping is
the agent's job in `/faq-shortcuts`.

## Reference

### Agents and update

The install puts the skill where each agent looks:

| Agent | Reads skills from |
|---|---|
| Codex | `~/.agents/skills/` |
| Claude Code | `~/.claude/skills/` (the link) |
| Cursor | both |

**Update:** `git -C ~/.agents/skills/faq-shortcuts pull --ff-only`, then start a new agent session.

**Uninstall:** `rm ~/.claude/skills/faq-shortcuts && rm -rf ~/.agents/skills/faq-shortcuts`

### As a Claude Code plugin

If you only use Claude Code, you can install it as a plugin instead, inside Claude Code:

```
/plugin marketplace add kishormorol/cli-faq-shortcuts
/plugin install faq-shortcuts@cli-faq-shortcuts
```

The command is then `/faq-shortcuts:faq-shortcuts`, or just ask *"what do I keep asking
in this project?"*. Codex and Cursor don't read Claude Code plugins, so use the
[install](#install) above for those.

### Windows

Installation and extraction work in PowerShell, with `git` and Python 3.9+ installed, and
are covered by CI. Open the block below for the commands.

<details>
<summary>Windows install, update and uninstall</summary>

A directory junction links the skill into `~/.claude/skills` and, unlike a symlink, needs
no admin rights or Developer Mode:

```powershell
git clone https://github.com/kishormorol/cli-faq-shortcuts "$env:USERPROFILE\.agents\skills\faq-shortcuts"
New-Item -ItemType Directory -Force "$env:USERPROFILE\.claude\skills" | Out-Null
New-Item -ItemType Junction -Path "$env:USERPROFILE\.claude\skills\faq-shortcuts" -Target "$env:USERPROFILE\.agents\skills\faq-shortcuts"
```

Run the extractor with `python` (or `py`), not `python3`:

```powershell
python "$env:USERPROFILE\.agents\skills\faq-shortcuts\scripts\extract_asks.py" . | Select-Object -First 10
```

**Update:** `git -C "$env:USERPROFILE\.agents\skills\faq-shortcuts" pull --ff-only`, then start a new agent session.

**Uninstall:** remove the junction with `rmdir`, which leaves its target alone, then the clone:

```powershell
cmd /c rmdir "$env:USERPROFILE\.claude\skills\faq-shortcuts"
Remove-Item -Recurse -Force "$env:USERPROFILE\.agents\skills\faq-shortcuts"
```

</details>

### What it reads

| Agent | History | Read? |
|---|---|---|
| Claude Code | `~/.claude/projects/<project>/*.jsonl` (the last 30 days) and `~/.claude/history.jsonl` (older prompts) | yes |
| Codex | `~/.codex/sessions/` (or `$CODEX_HOME`), matched by the folder each session ran in | yes |
| Cursor | `Cursor/User/globalStorage/state.vscdb` under `~/Library/Application Support` (macOS), `%APPDATA%` (Windows) or `~/.config` (Linux), matched by the folder each chat ran in | yes, except chats opened without a folder |

To see what it finds without the agent:

```bash
python3 ~/.agents/skills/faq-shortcuts/scripts/extract_asks.py ~/my-project | head
```

This prints `date<TAB>source<TAB>prompt`. Add `--source claude`, `--source codex`, or `--source cursor`
to read one tool only, and `--since 2026-01-01` to skip older prompts.
For Cursor, the extractor reads messages by exact chat ID using the existing database index.

### Extractor options

<details>
<summary>All options, output formats and exit codes</summary>

```text
python scripts/extract_asks.py [project_dir] [--source all|claude|codex|cursor]
                              [--since YYYY-MM-DD] [--max-len N] [--min-words N]
                              [--top N] [--format tsv|jsonl] [--no-redact]
```

| Option | Default | Behavior |
|---|---|---|
| `project_dir` | Current directory | Match the exact project folder recorded in history. |
| `--source` | `all` | Read one supported tool or all three. |
| `--since` | No cutoff | Include the given UTC date and later; exclude prompts with unknown dates. |
| `--max-len` | `400` | Skip prompts longer than this positive character limit, before whitespace cleanup. |
| `--min-words` | `1` (`3` with `--top`) | Skip prompts with fewer words. `3` drops replies like "ok", "yes" and "push"; the skill uses it. |
| `--top` | off | Print the N most repeated asks instead of every prompt. See below. |
| `--no-redact` | off | Print pasted secrets as typed. By default they become `[REDACTED]`. |
| `--format` | `tsv` | Emit tab-separated lines or one JSON object per line. |

Without `--top`, each line is `date<TAB>source<TAB>prompt`, and JSONL records have `date`,
`source`, and `prompt` fields.

With `--top N`, each line is `count<TAB>last_date<TAB>example prompt`, most frequent
first, and JSONL records have `count`, `last_date`, and `prompt` fields. Only asks typed
two or more times appear. Similar wording is grouped locally, with no agent and no
network; grouping by intent is still the skill's job. `--top` works with `--source`,
`--since`, `--max-len` and `--no-redact`.

Both formats collapse prompt whitespace to single spaces. Dates are `YYYY-MM-DD`, or an
empty string when unavailable; undated records sort first. Counts and diagnostics go to
stderr, keeping stdout usable in a pipeline. Exit codes: `0` when a source is available
(even if filters match nothing), `1` when no source is available, and `2` for invalid
arguments.

</details>

### Limits

<details>
<summary>What the extractor can and cannot see</summary>

- This is a view of the history still stored on your machine, not a complete activity log.
- Prompts longer than 400 characters, injected context, and non-interactive runs are
  filtered out. Increase `--max-len` if your usual requests are longer.
- Projects are matched by folder, without recursively including child folders or other
  worktrees. Moving a project does not move the paths recorded in old history.
  If a symlink and its target share a Claude history folder, the extractor reads it once.
- Cursor's storage format is undocumented and can change. Chats without a recorded
  workspace or repository cannot be attributed to a project.
- Malformed records are skipped. An invalid timestamp becomes an unknown date.

</details>

### Troubleshooting

<details>
<summary>Common problems and fixes</summary>

| You see | Do this |
|---|---|
| The agent doesn't know `/faq-shortcuts` | Start a new session. Skills load when a session starts. Check that `ls ~/.claude/skills/faq-shortcuts/SKILL.md` finds the file. |
| `checked, nothing for this folder (…)` | Run it from the project folder you actually worked in. History is stored per folder, so a subfolder counts as a different project. |
| Claude Code asks to allow `python3 …extract_asks.py` | Allow it. The script reads your history under `~/.claude` (and Codex, Cursor) and makes no network calls. In headless runs (`claude -p`) nobody can answer that prompt, so pass `--add-dir ~/.claude --allowedTools "Bash(python3:*)"`. |
| Very few prompts found | History is read only for the project folder you actually worked in. Cursor chats opened without a folder aren't tied to any project, so they're skipped. |
| `fatal: destination path … already exists` | It's already installed. Run the update command instead. |
| No output after `--since` | Check the date and project folder. No matching prompts is a successful empty result; try without the date filter. |
| No output from `--top` | Only asks typed two or more times are listed, and `--top` skips prompts under 3 words. Drop `--since` if you used it, or run without `--top` to see every prompt. |
| `could not read session history` | Check file permissions and try `--source` with another tool. Available sources can still produce results. |
| Requests you remember are missing | Try `--max-len 2000`; long prompts are filtered by default. |

</details>

## Privacy

The extractor only reads local files and makes no network calls. Before it prints
anything, it replaces secrets pasted into prompts with `[REDACTED]`: API keys
(Anthropic, OpenAI, GitHub, Slack, AWS, Google, Hugging Face, Stripe, Resend, Supabase,
Kaggle, SendGrid, Mailgun), JWTs, `Authorization` headers, labelled values such as
`DB_PASSWORD=...` or `"api_key": "..."`, passwords in URLs such as
`postgresql://user:pass@host`, Discord and Slack webhooks, and any other bare token of 30+
mixed-case letters and digits.

Matching is by pattern, so treat it as a safety net, not a guarantee. It misses secrets
written as prose ("my password is ..."), private key blocks, `curl -u user:pass`, and bare
keys with no label or known prefix that are short, all lowercase, or contain `/` or `+`.

Your prompts can still contain names and emails, so the skill writes the list
to a scratch folder, never into your repo. Your agent then reads that list the same way it reads any file you show it.

That agent may send the prompts to its configured model provider. Review your agent's
settings before using sensitive history. Do not attach raw history, extractor output,
or Cursor databases to public issues. Use invented prompts in bug reproductions and
review generated shortcuts before committing them.

The `curl` trial above runs the same script without the skill: nothing goes to an agent
or a model, and the output stays in your terminal.

## Contributing

Issues and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for local
checks and guidance on creating a safe reproduction. Good first contributions:

- **History compatibility fixes** backed by small synthetic fixtures.
- **Install and troubleshooting improvements** for the tools and platforms you use.
- **A bug report** with your OS, Python version, command, and sanitized error message.

Windows installation and extraction are supported and covered by CI, alongside Linux
and macOS. See the [changelog](CHANGELOG.md) for what changed in each release.

Everyone whose pull request is merged appears here:

[![Contributors](https://contrib.rocks/image?repo=kishormorol/cli-faq-shortcuts)](https://github.com/kishormorol/cli-faq-shortcuts/graphs/contributors)

Built and maintained with help from [Claude Code](https://claude.com/claude-code)
and [OpenAI Codex](https://openai.com/codex/).

Listed on [Awesome LLM Projects](https://awesome-llm.su/en/projects/kishormorol/cli-faq-shortcuts).

## License

[Apache-2.0](LICENSE).
