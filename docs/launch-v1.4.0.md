# v1.4.0 launch kit

v1.4.0 adds `--top N`: the extractor prints your most repeated asks straight in the
terminal, with no agent and no install. Measure each post on its own, as in
[the v1.2.0 kit](launch-v1.2.0.md#measurement).

## Before posting

- Post only after v1.4.0 is merged to `main` and released. The command below fetches the
  script from `main`; until then it fails with `unrecognized arguments: --top 10`.
- Run the README's command once from a project folder, exactly as published. For the X
  reply, check in the preview that the URL inside the command is not shortened.
- The pasted-credential count from the maintainer's own history still waits until every
  credential it refers to has been rotated (see [the v1.3.0 kit](launch-v1.3.0.md)).
  Neither post below uses it.

## LinkedIn

LinkedIn shows plain text, so paste this as it is. It rewrites URLs to `lnkd.in` links, which
can break a `curl` command, so the post sends people to the README for the command.

```text
Which requests do you keep retyping to your coding agent?

My open-source tool, cli-faq-shortcuts, can now show you with one command. It reads your local Claude Code, Codex and Cursor history and counts your repeats. Nothing to install.

In one of my projects, I had typed the same request 230 times in different words. The full skill turns requests like that into short commands.

It's also now listed on Awesome LLM Projects:
https://awesome-llm.su/en/projects/kishormorol/cli-faq-shortcuts

Please give it a star on GitHub ⭐ It helps other people find it:
https://github.com/kishormorol/cli-faq-shortcuts

#OpenSource #DeveloperTools #ClaudeCode
```

## X

The command is long, and X shortens links, so the main post sends people to the README
and the reply carries the command.

Post:

```text
New in faq-shortcuts v1.4.0: one command prints the asks you repeat most to Claude Code, Codex & Cursor. No install, no agent, no network calls.

It only merges near-identical wording, so treat the counts as a floor.

https://github.com/kishormorol/cli-faq-shortcuts
```

Reply:

```text
From a project folder:

curl -fsSL https://raw.githubusercontent.com/kishormorol/cli-faq-shortcuts/main/scripts/extract_asks.py | python3 - . --top 10
```
