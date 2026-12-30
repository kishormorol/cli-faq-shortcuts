# Changelog

## Unreleased

### Fixed

- Cursor now matches chat IDs literally. An ID containing `_` or `%` could include
  prompts from another chat.

### Added

- A [project site](https://kishormorol.github.io/cli-faq-shortcuts/), and two pictures in
  the README. Both live on the `gh-pages` branch, so installs don't download them.
- A new README demo that starts with the `--top` trial command.
- The proposal table now marks each shortcut as read or write, lists the files a write
  shortcut may edit, and gives a confidence for each group with a few redacted example
  phrasings. A group with low confidence shows its count as a range. An ask that reads
  and an ask that writes are kept as separate shortcuts, even when worded alike. A write
  shortcut records the files it may edit. Suggested by Edwyn Luo and Shadab Ali.

### Changed

- A symlink and its target no longer produce duplicate prompts when both point to
  the same Claude history folder.

### Removed

- The old `demo.svg` and `scripts/render_demo.py`. The README uses the new demo, and both
  files are still in the `v1.2.0` tag.

## v1.4.0

### Added

- `--top N` prints the N most repeated asks, most frequent first, as
  `count<TAB>last_date<TAB>example prompt` (or JSONL with `count`, `last_date` and
  `prompt`). Only asks typed two or more times appear. Similar wording is grouped
  locally, with no agent and no network; grouping by intent is still the skill's job.
  With `--top`, `--min-words` defaults to 3. It works with `--source`, `--since`,
  `--max-len` and `--no-redact`.

### Changed

- The README opens with a one-command trial (`curl … | python3 - . --top 10`) that needs
  no install, and moves long reference material into collapsible blocks.
  `--top` replaces the `awk` one-liner for counting exact repeats.
- The README links to the releases page and changelog instead of one release's notes.

### Fixed

- Redaction now covers secrets it used to miss: names such as `DB_PASSWORD=`,
  `ANTHROPIC_API_KEY=` and `aws_secret_access_key=`, JSON such as `"api_key": "..."`,
  `Authorization` headers, SendGrid and Mailgun keys, and long hex keys named in the text.
  The README lists what it still misses.
- A Cursor database that can't be read is reported as an error, not as no history.
- Errors name `extract_asks.py` when the script is piped into Python.

## v1.3.2

### Changed

- The demo GIF and PNG are served from the v1.2.0 tag instead of being shipped in the
  plugin, and `render_demo.py` no longer writes into the repository by default.
- Tests run the extractor with a minimal environment instead of a copy of the developer's.
- A tool with no history for the folder is reported as `checked, nothing for this folder`,
  so agents no longer describe it as unsupported. The README explains the one-time
  permission prompt and how to allow it in headless runs.

## v1.3.1

### Changed

- A first run with no history for the folder now says what to do (run it from the folder
  you worked in, or come back after a few sessions) instead of only listing missing paths.
- Fewer than 20 prompts prints a note on stderr that there is too little history to show
  repeats; the skill then proposes at most one or two shortcuts and never invents asks.
- The Claude Code plugin has a version and an icon, so it can be listed in the plugin directory.

## v1.3.0

### Added

- Secrets pasted into prompts (API keys, tokens, passwords, credentials in URLs, webhooks)
  are replaced with `[REDACTED]` before printing, since the list goes to a model.
  `--no-redact` keeps them.
- `--min-words N` skips short replies such as "ok" and "yes". The skill uses `3`, which on
  a heavily used project cut 4,607 prompts to 3,367.

### Changed

- The skill calls the extractor by its own folder, so it no longer depends on the agent
  guessing that `scripts/` is relative to the skill, not the user's project.
- The skill trims large histories with `--since` or reads them in chunks instead of
  loading thousands of prompts at once.

## v1.2.0

### Added

- Cursor chat history extraction, native Windows installation, and Claude Code plugin installation.
- A 24-second synthetic walkthrough, with GIF and downloadable MP4 versions.
- A maintainer traffic snapshot script that stores analytics outside the checkout.
- Optional `--format jsonl` output with `date`, `source`, and `prompt` fields.
- CLI option reference, filtering limits, contributor guide, and GitHub issue/PR templates.
- Regression coverage for malformed history, filtering, deduplication, Unicode JSONL,
  invalid arguments, and missing history.

### Fixed

- Non-object JSON records, unexpected payload types, and out-of-range timestamps no
  longer crash supported history readers.
- Invalid dates, non-positive prompt limits, and missing project directories produce
  actionable CLI errors.
- An unreadable history source no longer prevents other available sources from running.
- Tests isolate Cursor profile paths from the developer's environment.
- The README now reflects existing Windows support and explains agent privacy boundaries.
