#!/usr/bin/env python3
"""Print the prompts a user typed in past agent sessions for one project.

Three sources, read with --source (default: all):

  claude  Claude Code stores each session as JSONL under ~/.claude/projects/<slug>/,
          where <slug> is the project's absolute path with every non-alphanumeric
          character replaced by "-" (C:\\Users\\me\\proj becomes C--Users-me-proj).
          Those transcripts are pruned after 30 days by default, so older sessions
          come from ~/.claude/history.jsonl, the prompt log behind the up-arrow, which
          keeps the typed text, project and session id. A session is read from its
          transcript when one survives, else from that log, so no prompt is counted
          twice.
  codex   Codex stores each session as JSONL under $CODEX_HOME/sessions/YYYY/MM/DD/
          (CODEX_HOME defaults to ~/.codex). The first line, session_meta, records
          the cwd the session ran in; that is how a session is matched to a project.
  cursor  Cursor keeps chats in an undocumented SQLite store, state.vscdb under its
          globalStorage folder, in the table cursorDiskKV. Each composerData:<id> row is
          one conversation, matched to a project by workspaceIdentifier or, failing that,
          trackedGitRepos. Its turns are bubbleId:<id>:<bubble> rows; type 1 is the user.
          Timestamps are epoch milliseconds, and older bubbles carry none, so the
          conversation's own createdAt stands in.

Prints one typed prompt per line, oldest first, as "YYYY-MM-DD<TAB>source<TAB>prompt".

Skipped: tool results, subagent turns (Claude sidechains, Codex subagent threads),
non-interactive runs (codex exec, and Codex sessions driven by Claude Code, whose
prompts the agent wrote, not the user), meta turns, injected context and system
wrappers, anything longer than --max-len (pasted documents, not asks), and anything
shorter than --min-words ("ok", "yes" and "push" carry no intent to cluster).

Secrets pasted into a prompt (keys, tokens, passwords, credentials in URLs) are replaced
with [REDACTED] before printing, because the list is handed to a model. --no-redact keeps
them.

--top N prints, instead of the prompts, the N asks typed most often (twice or more), most
frequent first, as "count<TAB>last_date<TAB>example prompt" (or jsonl with count, last_date
and prompt). Prompts are grouped only when their wording is the same once case, punctuation,
spacing and a few filler words (please, the, a, can you, ...) are ignored, so "deploy to
staging" and "deploy to production" stay apart. The faq-shortcuts skill groups by intent;
this is the quick look that needs no agent. With --top, --min-words defaults to 3.

Usage:
  extract_asks.py [project_dir] [--source all|claude|codex|cursor] [--since YYYY-MM-DD]
                  [--max-len 400] [--min-words N] [--format tsv|jsonl] [--no-redact]
                  [--top N]
"""
import argparse
import errno
import json
import os
import re
import sys
import unicodedata
from collections import Counter
from datetime import date, datetime, timezone
from functools import lru_cache
from pathlib import Path

# Codex session sources a person types into. "exec" is a scripted run, and a dict
# source ({"subagent": ...}) is a thread another agent spawned.
CODEX_INTERACTIVE = {"cli", "vscode"}
# Another agent driving Codex (e.g. a Claude Code plugin): its prompts are not the user's.
CODEX_AGENT_ORIGINATORS = {"Claude Code"}


def slug(path: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "-", os.path.abspath(path))


def norm_path(path: str) -> str:
    """Fold the ways a tool may record the same folder into one string. On Windows that
    means drive-letter case, / vs \\, and the \\\\?\\ prefix a canonicalized path carries."""
    if path.startswith("\\\\?\\"):
        path = path[4:]
    return os.path.normcase(os.path.abspath(path))


def spellings(project_dir):
    """The folder as given and with symlinks resolved. A tool records whichever path its
    working directory had, usually the resolved one, so a symlink must match either."""
    return list(dict.fromkeys([project_dir, os.path.realpath(project_dir)]))


def as_dict(value):
    return value if isinstance(value, dict) else {}


def as_text(value):
    return value if isinstance(value, str) else ""


def prompt_text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(
            as_text(part.get("text"))
            for part in content
            if isinstance(part, dict) and part.get("type") in ("text", "input_text")
        )
    return ""


def is_wrapper(text: str) -> bool:
    return text.startswith(("<", "[Request", "# AGENTS.md instructions"))


# history.jsonl records slash commands and ! shell input as typed; transcripts wrap them in
# tags that is_wrapper() already drops. A path such as /Users/me/cv.pdf is still an ask.
SLASH_OR_SHELL = re.compile(r"^(/[A-Za-z0-9:_-]+(\s|$)|!)")
PASTE_ONLY = re.compile(r"^\[Pasted text #\d+[^\]]*\]$")


# Secrets people paste into a prompt: vendor key prefixes, credentials in URLs and
# webhooks, then a catch-all for bare high-entropy tokens. Ordinary prose never matches.
URL_LOGIN = re.compile(r"(?<=://)[^\s:/@]+:[^\s@/]+(?=@)")
SECRETS = [URL_LOGIN] + [
    re.compile(p)
    for p in (
        r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}",  # Anthropic, OpenAI
        r"\b(?:gh[pousr]_|github_pat_)[A-Za-z0-9_]{20,}",  # GitHub
        r"\bglpat-[A-Za-z0-9_-]{20,}",  # GitLab
        r"\bxox[abprs]-[A-Za-z0-9-]{10,}",  # Slack
        r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b",  # AWS access key id
        r"\bAIza[0-9A-Za-z_-]{35}",  # Google API key
        r"\bhf_[A-Za-z0-9]{30,}",  # Hugging Face
        r"\b(?:re|rk|sk|pk)_(?:live_|test_)?(?=[A-Za-z0-9_]*\d)[A-Za-z0-9_]{20,}",  # Resend, Stripe
        r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}",  # JWT
        r"(?i)(?<=bearer )[A-Za-z0-9._~+/=-]{16,}",
        r"(?<=/api/webhooks/)\d+/[A-Za-z0-9_-]+",  # Discord webhook
        r"(?<=hooks\.slack\.com/services/)[A-Za-z0-9/]+",  # Slack webhook
        r"\b[MNO][A-Za-z0-9_-]{23,27}\.[A-Za-z0-9_-]{6}\.[A-Za-z0-9_-]{27,}",  # Discord bot
        r"\bsb_(?:secret|publishable)_[A-Za-z0-9_-]{20,}",  # Supabase
        r"\bKGAT_[A-Za-z0-9]{20,}",  # Kaggle
        r"\bSG\.[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,}",  # SendGrid
        r"\bkey-[0-9a-f]{32}\b",  # Mailgun
        # Any other bare token: 30+ characters mixing upper, lower and digits, standing alone
        # (a path, file name or URL has / . or \ in it and is left alone).
        r"(?<![^\s'\"=:])(?=[A-Za-z0-9_-]*[0-9])(?=[A-Za-z0-9_-]*[a-z])(?=[A-Za-z0-9_-]*[A-Z])"
        r"[A-Za-z0-9_-]{30,}(?![^\s'\",;])",
    )
]
# A labelled value keeps its label: "password=hunter2" becomes "password=[REDACTED]". The
# label may be a longer name ending in the keyword (DB_PASSWORD, PGPASSWORD,
# ANTHROPIC_API_KEY, aws_secret_access_key, auth_token) and may be quoted as in JSON; a quoted
# value may hold spaces. max_tokens, tokenizer or "token count: 500" are not labels.
SECRET_WORD = (
    r"(?:password|passwd|passphrase|pwd|secret|token|api[_-]?key|access[_-]?key"
    r"|private[_-]?key|credentials?)(?:[_-]?(?:access[_-]?)?key)?"
)
NOT_YET = r"(?!\[REDACTED\])"
# A lowercase hex key named in prose: "mailgun key 3f2a...". A bare 40-character git SHA
# has no such word before it and stays.
PROSE_KEY = re.compile(r"(?i)(\b(?:key|token|secret|password)\s+(?:is\s+)?)[0-9a-f]{32,}\b")
LABELLED = [
    re.compile(
        r"(?i)((?<![A-Za-z0-9_.-])[A-Za-z0-9_.-]*?" + SECRET_WORD + r"[\"']?\s*[=:]\s*)"
        r"(?:([\"'])" + NOT_YET + r"(?:(?!\2)[^\r\n]){1,200}\2"
        r"|(?![\"']?\[REDACTED\])[^\s,;\[]+)"
    ),
    # Authorization: Basic <base64> (and Token, Digest; Bearer is caught above), or a long
    # bare value. "authorization: required" is prose and stays.
    re.compile(
        r"(?i)(\bauthorization[\"']?\s*[=:]\s*[\"']?"
        r"(?:(?:basic|bearer|token|digest)\s+(?=[A-Za-z0-9+/=._~-]{4})|(?=[A-Za-z0-9+/=._~-]{20})))"
        + NOT_YET + r"[A-Za-z0-9+/=._~-]+"
    ),
    PROSE_KEY,
]


def _keep_label(match):
    quote = match.group(2) if match.re.groups >= 2 else None
    return match.group(1) + (f"{quote}[REDACTED]{quote}" if quote else "[REDACTED]")


# Keep this check in sync with the patterns above. Without : or =, the shortest
# match is a Slack token with a five-character prefix and ten more characters.
LONG_TOKEN = re.compile(r"\S{15}")


def redact(text):
    """The prompt with each pasted secret replaced, and how many were replaced."""
    has_separator = ":" in text or "=" in text
    has_long_token = LONG_TOKEN.search(text)
    if not has_separator and not has_long_token:
        return text, 0
    count = 0
    for pattern in SECRETS if has_long_token else (URL_LOGIN,):
        text, n = pattern.subn("[REDACTED]", text)
        count += n
    # Include any new LABELLED rule that needs no separator alongside PROSE_KEY.
    for pattern in LABELLED if has_separator else (PROSE_KEY,):
        text, n = pattern.subn(_keep_label, text)
        count += n
    return text, count


ESCAPED_USER_LETTER = re.compile(r"\\u00[67]")


def read_jsonl(path, user_only=False):
    # Keep the first object for session metadata. Escapes for u, s, e and r
    # all start with \u006 or \u007.
    first = True
    with open(path, encoding="utf-8", errors="ignore") as fh:
        for line in fh:
            if user_only and not first and '"user"' not in line and not ESCAPED_USER_LETTER.search(line):
                continue
            try:
                value = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(value, dict):
                first = False
                yield value


def add_ask(asks, day, text, filters):
    if filters is not None:
        if not text or len(text) > filters.max_len or day < filters.since or is_wrapper(text):
            return
        words = text.split()
        if len(words) < filters.min_words:
            return
        text = " ".join(words)
    asks.append((day, text))


def claude_asks(project_dir, distinct=False, filters=None):
    """With distinct, a turn whose uuid was already read is skipped: a resumed session can
    carry turns copied from an earlier transcript, which would otherwise count twice."""
    home = Path.home() / ".claude"
    folders = list(dict.fromkeys(home / "projects" / slug(p) for p in spellings(project_dir)))
    found = [d for d in folders if d.is_dir()]
    sessions = found[0] if found else folders[-1]
    history = home / "history.jsonl"
    if not found and not history.is_file():
        return None, sessions
    normalize = lru_cache(maxsize=128)(norm_path)
    asks, seen, uuids = [], set(), set()
    for f in (f for d in found for f in d.glob("*.jsonl")):
        seen.add(f.stem)
        for turn in read_jsonl(f, user_only=True):
            if turn.get("type") != "user" or turn.get("isMeta") or turn.get("isSidechain"):
                continue
            uuid = as_text(turn.get("uuid"))
            if distinct and uuid:
                if uuid in uuids:
                    continue
                uuids.add(uuid)
            seen.add(as_text(turn.get("sessionId")))
            text = prompt_text(as_dict(turn.get("message")).get("content")).strip()
            add_ask(asks, cursor_day(turn.get("timestamp")), text, filters)
    projects = {norm_path(p) for p in spellings(project_dir)}
    has_history = False
    for entry in read_jsonl(history) if history.is_file() else []:
        where = as_text(entry.get("project"))
        if not where or normalize(where) not in projects or as_text(entry.get("sessionId")) in seen:
            continue
        text = as_text(entry.get("display")).strip()
        if SLASH_OR_SHELL.match(text) or PASTE_ONLY.match(text):
            continue
        has_history = True
        add_ask(asks, cursor_day(entry.get("timestamp")), text, filters)
    if not has_history and not found:
        return None, sessions
    return asks, f"{' + '.join(map(str, found or [sessions]))} + {history}"


def codex_asks(project_dir, filters=None):
    root = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / "sessions"
    if not root.is_dir():
        return None, root
    projects = {norm_path(p) for p in spellings(project_dir)}
    asks, matched = [], 0
    for f in root.rglob("*.jsonl"):
        turns = read_jsonl(f, user_only=True)
        meta = next(turns, {})
        info = as_dict(meta.get("payload"))
        source = info.get("source")
        if (
            meta.get("type") != "session_meta"
            or not as_text(info.get("cwd"))
            or norm_path(info["cwd"]) not in projects
            or not isinstance(source, str)
            or source not in CODEX_INTERACTIVE
            or as_text(info.get("originator")) in CODEX_AGENT_ORIGINATORS
        ):
            continue
        matched += 1
        for turn in turns:
            item = as_dict(turn.get("payload"))
            if turn.get("type") != "response_item" or item.get("role") != "user":
                continue
            text = prompt_text(item.get("content")).strip()
            add_ask(asks, cursor_day(turn.get("timestamp")), text, filters)
    if not matched:
        return None, root
    return asks, root


def cursor_db_path():
    if sys.platform == "darwin":
        return (
            Path.home()
            / "Library"
            / "Application Support"
            / "Cursor"
            / "User"
            / "globalStorage"
            / "state.vscdb"
        )
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        if appdata:
            return Path(appdata) / "Cursor" / "User" / "globalStorage" / "state.vscdb"
        return (
            Path.home()
            / "AppData"
            / "Roaming"
            / "Cursor"
            / "User"
            / "globalStorage"
            / "state.vscdb"
        )
    config = os.environ.get("XDG_CONFIG_HOME")
    base = Path(config) if config else Path.home() / ".config"
    return base / "Cursor" / "User" / "globalStorage" / "state.vscdb"


format_day = lru_cache(maxsize=128)(date.isoformat)


def cursor_day(ts):
    """A Cursor timestamp as YYYY-MM-DD: epoch milliseconds, or ISO text in older data."""
    if isinstance(ts, (int, float)) and not isinstance(ts, bool):
        try:
            return format_day(datetime.fromtimestamp(ts / 1000, timezone.utc).date())
        except (OverflowError, OSError, ValueError):
            return ""
    if isinstance(ts, str):
        try:
            return format_day(date.fromisoformat(ts[:10]))
        except ValueError:
            pass
    return ""


def cursor_project(data):
    """The folders a Cursor conversation ran in: its workspace, else its tracked repos."""
    uri = as_dict(as_dict(data.get("workspaceIdentifier")).get("uri"))
    if as_text(uri.get("fsPath")):
        return [uri["fsPath"]]
    repos = data.get("trackedGitRepos") or []
    if not isinstance(repos, list):
        return []
    return [r["repoPath"] for r in repos if isinstance(r, dict) and as_text(r.get("repoPath"))]


def unreadable_db(db, exc):
    """A Cursor database that exists but cannot be read (locked, no permission, not SQLite),
    as the OSError main() reports as "could not read" rather than "nothing for this folder"."""
    return OSError(errno.EIO, f"{exc}: {db}")


def cursor_asks(project_dir, filters=None):
    db = cursor_db_path()
    if not db.is_file():
        return None, db
    import sqlite3
    projects = {norm_path(p) for p in spellings(project_dir)}
    try:
        # Read-only, so a running Cursor holding the database is no obstacle.
        conn = sqlite3.connect(f"{db.as_uri()}?mode=ro", uri=True)
    except sqlite3.Error as exc:
        raise unreadable_db(db, exc) from exc
    try:
        started = {}
        for key, value in conn.execute(
            "SELECT key, value FROM cursorDiskKV WHERE key GLOB 'composerData:*'"
        ):
            try:
                data = as_dict(json.loads(value))
            except (TypeError, json.JSONDecodeError):
                continue
            if any(norm_path(p) in projects for p in cursor_project(data)):
                started[key.split(":", 1)[1]] = cursor_day(data.get("createdAt"))
        if not started:
            return None, db
        asks = []
        for composer_id, day in started.items():
            # The range from ":" up to ";" matches the literal prefix using the key index.
            prefix = f"bubbleId:{composer_id}"
            for (value,) in conn.execute(
                "SELECT value FROM cursorDiskKV WHERE key >= ? AND key < ?",
                (prefix + ":", prefix + ";"),
            ):
                try:
                    bubble = as_dict(json.loads(value))
                except (TypeError, json.JSONDecodeError):
                    continue
                if bubble.get("type") != 1:
                    continue
                text = as_text(bubble.get("text")).strip()
                add_ask(asks, cursor_day(bubble.get("createdAt")) or day, text, filters)
    except sqlite3.Error as exc:
        if "no such table" in str(exc):  # a valid database Cursor has kept no chats in
            return None, db
        raise unreadable_db(db, exc) from exc
    finally:
        conn.close()
    return asks, db


SOURCES = {"claude": claude_asks, "codex": codex_asks, "cursor": cursor_asks}

# What a first-time user sees when there is nothing, or too little, to find repeats in.
NO_HISTORY_HINT = (
    "\nNo agent history for {project} yet. History is stored per folder: run this from the "
    "folder you opened in Claude Code, Codex or Cursor, or come back after a few sessions there."
)
FEW_PROMPTS = 20
FEW_PROMPTS_HINT = (
    "Only {count} {noun} so far, which is too few to show what you repeat. Shortcuts come "
    "from asks typed 5+ times; check the folder, drop --since or --min-words, or come back later."
)


# Words that change how an ask is phrased, not what it asks. Negations, numbers, names and
# verbs are never in this list, so "enable X" / "disable X" or "fix a.py" / "fix b.py" stay
# apart.
FILLER = frozenset(
    "please pls plz kindly the a an can could would you just ok okay hey hi".split()
)


# Callers must treat the cached word lists as read-only.
@lru_cache(maxsize=512)
def _words(token):
    """A token's words: letters, combining marks and digits of any script kept, format
    characters (the zero-width joiner) removed, anything else a separator."""
    if token.isalnum():
        return [token]
    chars = []
    for ch in token:
        kind = unicodedata.category(ch)
        if kind[0] in "LMN":
            chars.append(ch)
        elif kind != "Cf":
            chars.append(" ")
    return "".join(chars).split()


def group_key(text):
    """The words of a prompt with case, punctuation, spacing and filler ignored, in order.

    unicodedata is used rather than \\w, which drops the vowel signs of Bengali, Hindi and
    other Indic scripts. Punctuation separates words, so "a.py" and "apy" differ. A filler word
    is dropped only when it stands alone: "a" in "fix a.py" and "can" in "can't" are kept."""
    words, kept = [], []
    for token in unicodedata.normalize("NFKC", text).casefold().split():
        parts = _words(token)
        words.extend(parts)
        if len(parts) == 1 and parts[0] in FILLER:
            continue
        kept.extend(parts)
    # A prompt of only symbols or emoji has no words; it matches only itself.
    return tuple(kept or words) or (" ".join(text.split()),)


def top_asks(rows):
    """Groups of prompts typed twice or more: (count, last_date, example), most frequent first.

    The example is the wording typed most often in the group, the latest on a tie. Groups tie
    on count by most recent use, then alphabetically, so the order is the same on every run."""
    groups = {}
    for day, _, text in rows:
        key = " ".join(group_key(text))
        groups.setdefault(key, []).append((day, text))
    result = []
    for members in groups.values():
        if len(members) < 2:
            continue
        if all(text == members[0][1] for _, text in members):
            result.append((len(members), *max(members)))
            continue
        wordings = Counter(text for _, text in members)
        latest = {}
        for day, text in members:
            latest[text] = max(latest.get(text, ""), day)
        example = min(wordings, key=lambda t: (-wordings[t], _desc(latest[t]), t))
        result.append((len(members), max(day for day, _ in members), example))
    del groups
    result.sort(key=lambda g: (-g[0], _desc(g[1]), g[2]))
    _words.cache_clear()
    return result


@lru_cache(maxsize=256)
def _desc(day):
    """A sort key that puts later YYYY-MM-DD dates first (and an unknown date last)."""
    return tuple(-ord(c) for c in day) + (0,)


def since_date(value):
    try:
        parsed = date.fromisoformat(value)
        if parsed.isoformat() == value:
            return value
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("expected a valid date in YYYY-MM-DD format")


def positive_int(value):
    try:
        number = int(value)
        if number > 0:
            return number
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("expected a positive integer")


TOP_MIN_WORDS = 3
TOP_NOTE = (
    "--top groups only near-identical wording (case, punctuation, spacing and filler words "
    "ignored); the faq-shortcuts skill groups by intent, so it also finds asks phrased differently."
)


encode_json = json.JSONEncoder(ensure_ascii=False).encode


def main():
    # Run as "python3 - ..." from stdin, argv[0] is "-": name the script in usage instead.
    prog = "extract_asks.py" if sys.argv[0] in ("-", "", "-c") else None
    ap = argparse.ArgumentParser(prog=prog, description=__doc__.split("\n", 1)[0])
    ap.add_argument("project_dir", nargs="?", default=os.getcwd(), help="project folder (default: current directory)")
    ap.add_argument("--source", choices=["all", *SOURCES], default="all", help="history source (default: all)")
    ap.add_argument("--since", type=since_date, help="include prompts on or after YYYY-MM-DD (UTC)")
    ap.add_argument("--max-len", type=positive_int, default=400, help="maximum prompt length in characters (default: 400)")
    ap.add_argument("--min-words", type=positive_int, help=f"skip prompts with fewer words (default: 1, or {TOP_MIN_WORDS} with --top)")
    ap.add_argument("--no-redact", action="store_true", help="print pasted secrets as typed instead of [REDACTED]")
    ap.add_argument("--format", choices=["tsv", "jsonl"], default="tsv", help="output format (default: tsv)")
    ap.add_argument("--top", type=positive_int, metavar="N", help="print the N asks typed most often (2+ times), most frequent first, as count, last date and an example")
    args = ap.parse_args()
    args.since = args.since or ""
    if args.min_words is None:
        args.min_words = TOP_MIN_WORDS if args.top else 1
    args.project_dir = os.path.abspath(os.path.expanduser(args.project_dir))
    if not Path(args.project_dir).is_dir():
        ap.error("project_dir must be an existing directory")
    if sys.platform == "win32":
        # A pipe on Windows defaults to the ANSI code page, which can't print most prompts.
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")

    names = list(SOURCES) if args.source == "all" else [args.source]
    rows, missing, redacted = [], [], 0
    for name in names:
        try:
            opts = {"distinct": True} if args.top and name == "claude" else {}
            asks, where = SOURCES[name](args.project_dir, filters=args, **opts)
        except OSError as exc:
            missing.append(f"{name}: could not read session history ({exc.strerror or type(exc).__name__})")
            continue
        if asks is None:
            missing.append(f"{name}: checked, nothing for this folder ({where})")
            continue
        kept = 0
        redact_prompt = lru_cache(maxsize=256)(redact) if args.max_len <= 400 else redact
        for day, text in asks:
            if not args.no_redact:
                text, n = redact_prompt(text)
                redacted += n
            rows.append((day, name, text))
            kept += 1
        del redact_prompt
        print(f"{kept} prompts from {name} ({where})", file=sys.stderr)
        del asks

    if len(missing) == len(names):
        missing.append(NO_HISTORY_HINT.format(project=args.project_dir))
        sys.exit("\n".join(missing))
    for note in missing:
        print(note, file=sys.stderr)
    if redacted:
        print(f"{redacted} secrets replaced with [REDACTED] (--no-redact keeps them)", file=sys.stderr)
    if len(rows) < FEW_PROMPTS:
        print(FEW_PROMPTS_HINT.format(count=len(rows), noun="prompt" if len(rows) == 1 else "prompts"), file=sys.stderr)

    if args.top:
        print_top(rows, args)
        return
    rows.sort()
    for day, name, text in rows:
        if args.format == "jsonl":
            print(encode_json({"date": day, "source": name, "prompt": text}))
        else:
            print(f"{day}\t{name}\t{text}")


def print_top(rows, args):
    groups = top_asks(rows)
    print(TOP_NOTE, file=sys.stderr)
    if not groups:
        print(
            f"No ask was typed twice among {len(rows)} prompts (of {args.min_words}+ words). "
            "Come back after more sessions, or try --min-words 1 or a longer --max-len.",
            file=sys.stderr,
        )
        return
    shown = groups[: args.top]
    print(f"{len(groups)} asks typed 2+ times; showing the top {len(shown)}", file=sys.stderr)
    for count, day, text in shown:
        if args.format == "jsonl":
            print(encode_json({"count": count, "last_date": day, "prompt": text}))
        else:
            print(f"{count}\t{day}\t{text}")


if __name__ == "__main__":
    main()
