"""Run extract_asks.py against synthetic Claude Code, Codex and Cursor history.

CI runs this on Linux, macOS and Windows, so each OS's paths, drive letters and
encodings are exercised: python -m unittest discover tests
"""
import json
import io
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "extract_asks.py"
sys.path.insert(0, str(SCRIPT.parent))
from extract_asks import slug  # noqa: E402
import extract_asks  # noqa: E402

WINDOWS = sys.platform == "win32"
# Read or printed as cp1252 (the Windows default), "à" turns into a no-break space that the
# whitespace cleanup splits on, and the 0x9D byte in "Н" is dropped.
ASK = "voilà, Нет ✓ 日本語"


def write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def spelled_differently(project):
    """The same folder as another tool on Windows may record it: other drive-letter
    case, forward slashes, and the \\\\?\\ prefix of a canonicalized path."""
    if not WINDOWS:
        return project
    return "\\\\?\\" + (project[0].swapcase() + project[1:]).replace("\\", "/")


class ExtractAsks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / "home"
        self.project = os.path.abspath(Path(tmp.name) / "my proj")
        os.makedirs(self.project)
        # Only what the interpreter needs to start, never the developer's whole environment.
        # PYTHONIOENCODING and PYTHONUTF8 stay out too: the script must pick UTF-8 itself.
        # Each name is spelled out so a reader (or a scanner) can see none is a credential.
        passthrough = {
            "PATH": os.environ.get("PATH"),
            "PATHEXT": os.environ.get("PATHEXT"),
            "COMSPEC": os.environ.get("COMSPEC"),
            "SYSTEMROOT": os.environ.get("SYSTEMROOT"),
            "SYSTEMDRIVE": os.environ.get("SYSTEMDRIVE"),
            "WINDIR": os.environ.get("WINDIR"),
            "TEMP": os.environ.get("TEMP"),
            "TMP": os.environ.get("TMP"),
            "TMPDIR": os.environ.get("TMPDIR"),
            "LANG": os.environ.get("LANG"),
            "LC_ALL": os.environ.get("LC_ALL"),
            "LC_CTYPE": os.environ.get("LC_CTYPE"),
        }
        self.env = {name: value for name, value in passthrough.items() if value is not None}
        self.env.update(
            HOME=str(self.home),
            USERPROFILE=str(self.home),  # Path.home() on Windows
            CODEX_HOME=str(self.home / ".codex"),
            APPDATA=str(self.home / "AppData" / "Roaming"),
            XDG_CONFIG_HOME=str(self.home / ".config"),
        )

    def run_script(self, *args):
        out = subprocess.run(
            [sys.executable, str(SCRIPT), self.project, *args],
            env=self.env,
            capture_output=True,
        )
        self.assertEqual(out.returncode, 0, out.stderr.decode("utf-8", "replace"))
        rows = out.stdout.decode("utf-8").splitlines()
        return [row.split("\t") for row in rows]

    def test_claude_transcript(self):
        write_jsonl(
            self.home / ".claude" / "projects" / slug(self.project) / "s1.jsonl",
            [
                {"type": "user", "sessionId": "s1", "timestamp": "2026-09-01T10:00:00Z",
                 "message": {"content": ASK}},
                {"type": "user", "sessionId": "s1", "isSidechain": True,
                 "timestamp": "2026-09-01T10:01:00Z", "message": {"content": "subagent turn"}},
            ],
        )
        self.assertEqual(self.run_script("--source", "claude"), [["2026-09-01", "claude", ASK]])

    def test_claude_history_log(self):
        write_jsonl(
            self.home / ".claude" / "history.jsonl",
            [
                {"display": ASK, "project": spelled_differently(self.project),
                 "sessionId": "old", "timestamp": 1756720800000},
                {"display": "no project recorded", "sessionId": "x", "timestamp": 1756720800000},
            ],
        )
        self.assertEqual(self.run_script("--source", "claude"), [["2025-09-01", "claude", ASK]])

    def test_codex_session(self):
        write_jsonl(
            self.home / ".codex" / "sessions" / "2026" / "09" / "02" / "rollout.jsonl",
            [
                {"type": "session_meta",
                 "payload": {"cwd": spelled_differently(self.project), "source": "cli"}},
                {"type": "response_item", "timestamp": "2026-09-02T09:00:00Z",
                 "payload": {"role": "user", "content": [{"type": "input_text", "text": ASK}]}},
            ],
        )
        write_jsonl(
            self.home / ".codex" / "sessions" / "2026" / "09" / "02" / "exec.jsonl",
            [
                {"type": "session_meta", "payload": {"cwd": self.project, "source": "exec"}},
                {"type": "response_item", "timestamp": "2026-09-02T09:05:00Z",
                 "payload": {"role": "user", "content": [{"type": "input_text", "text": "scripted"}]}},
            ],
        )
        self.assertEqual(self.run_script("--source", "codex"), [["2026-09-02", "codex", ASK]])

    def cursor_db(self, conversations, ids=None):
        """A fake Cursor state.vscdb: {composer data: [bubbles]}, keyed in insertion order."""
        if sys.platform == "darwin":
            base = self.home / "Library" / "Application Support"
        else:
            base = self.home / ("AppData/Roaming" if WINDOWS else ".config")
            self.env["APPDATA" if WINDOWS else "XDG_CONFIG_HOME"] = str(base)
        db = base / "Cursor" / "User" / "globalStorage" / "state.vscdb"
        db.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(db)
        conn.execute("CREATE TABLE cursorDiskKV (key TEXT PRIMARY KEY, value BLOB)")
        for i, (composer, bubbles) in enumerate(conversations):
            chat_id = ids[i] if ids else f"c{i}"
            conn.execute(
                "INSERT INTO cursorDiskKV VALUES (?, ?)", (f"composerData:{chat_id}", json.dumps(composer))
            )
            for j, bubble in enumerate(bubbles):
                conn.execute(
                    "INSERT INTO cursorDiskKV VALUES (?, ?)",
                    (f"bubbleId:{chat_id}:b{j}", json.dumps(bubble, ensure_ascii=False)),
                )
        conn.commit()
        conn.close()

    def test_cursor_history(self):
        workspace = {"workspaceIdentifier": {"uri": {"fsPath": spelled_differently(self.project)}}}
        self.cursor_db(
            [
                (
                    workspace,
                    [
                        {"type": 1, "createdAt": "2026-09-03T10:00:00.000Z", "text": ASK},
                        {"type": 2, "createdAt": "2026-09-03T10:01:00.000Z", "text": "reply"},
                    ],
                ),
                (
                    {"workspaceIdentifier": {"uri": {"fsPath": self.project + "-other"}}},
                    [{"type": 1, "text": "another project"}],
                ),
            ],
            ids=["a_b%", "axb10"],
        )
        self.assertEqual(self.run_script("--source", "cursor"), [["2026-09-03", "cursor", ASK]])

    def test_cursor_epoch_and_repo_fallback(self):
        # Current Cursor stores epoch milliseconds; older bubbles have no createdAt at all,
        # and a conversation without a workspace names its folder in trackedGitRepos.
        self.cursor_db(
            [
                (
                    {"createdAt": 1788000000000, "trackedGitRepos": [{"repoPath": self.project}]},
                    [
                        {"type": 1, "createdAt": 1788500000000, "text": "timed"},
                        {"type": 1, "text": "untimed"},
                    ],
                )
            ]
        )
        self.assertEqual(
            self.run_script("--source", "cursor"),
            [["2026-08-29", "cursor", "untimed"], ["2026-09-04", "cursor", "timed"]],
        )

    def test_malformed_records_do_not_hide_valid_prompts(self):
        transcript = self.home / ".claude" / "projects" / slug(self.project) / "s1.jsonl"
        write_jsonl(transcript, [
            None, [], "not an object",
            {"type": "user", "message": None, "timestamp": None, "sessionId": []},
            {"type": "user", "message": {"content": [{"type": "text", "text": {}}]}},
            {"type": "user", "timestamp": "2026-09-01T10:00:00Z", "message": {"content": ASK}},
        ])
        with transcript.open("a", encoding="utf-8") as fh:
            fh.write('{"unfinished":')
        self.assertEqual(self.run_script("--source", "claude"), [["2026-09-01", "claude", ASK]])

    def test_malformed_codex_payloads(self):
        root = self.home / ".codex" / "sessions"
        write_jsonl(root / "bad.jsonl", [{"type": "session_meta", "payload": []}])
        write_jsonl(root / "good.jsonl", [
            None,
            {"type": "session_meta", "payload": {"cwd": self.project, "source": "vscode"}},
            {"type": "response_item", "payload": "invalid"},
            {"type": "response_item", "timestamp": "2026-09-02", "payload": {
                "role": "user", "content": [{"type": "input_text", "text": ASK}]}},
        ])
        with (root / "good.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(r'{"type":"response_item","payload":{"role":"us\u0065r","content":"escaped"}}')
        self.assertEqual(self.run_script("--source", "codex"),
                         [["", "codex", "escaped"], ["2026-09-02", "codex", ASK]])

    def test_cursor_malformed_records_and_timestamps(self):
        self.cursor_db([
            (None, []),
            ({"workspaceIdentifier": "invalid", "trackedGitRepos": 42}, []),
            ({"createdAt": 10**100, "trackedGitRepos": [{"repoPath": self.project}]}, [
                None, [], {"type": 1, "text": []},
                {"type": 1, "createdAt": 10**100, "text": ASK},
            ]),
        ])
        self.assertEqual(self.run_script("--source", "cursor"), [["", "cursor", ASK]])
        self.assertEqual(self.run_script("--source", "cursor", "--since", "2026-01-01"), [])

    def test_filters_and_history_deduplication(self):
        write_jsonl(self.home / ".claude" / "projects" / slug(self.project) / "s1.jsonl", [
            {"type": "user", "timestamp": "2026-09-01", "message": {"content": "older"}},
            {"type": "user", "timestamp": "2026-09-02", "message": {"content": "keep\tthis\nask"}},
            {"type": "user", "timestamp": "2026-09-02", "message": {"content": "x" * 401}},
            {"type": "user", "timestamp": "2026-09-02", "message": {"content": "<system>context"}},
        ])
        write_jsonl(self.home / ".claude" / "history.jsonl", [
            {"project": self.project, "sessionId": "s1", "display": "duplicate"},
            {"project": self.project, "sessionId": "old", "display": "/help"},
        ])
        self.assertEqual(self.run_script("--source", "claude", "--since", "2026-09-02"),
                         [["2026-09-02", "claude", "keep this ask"]])

    def test_jsonl_output_keeps_unicode_and_metadata(self):
        write_jsonl(self.home / ".claude" / "history.jsonl", [
            {"project": self.project, "display": ASK, "timestamp": 1756720800000},
        ])
        rows = self.run_script("--source", "claude", "--format", "jsonl")
        self.assertEqual([json.loads(row[0]) for row in rows],
                         [{"date": "2025-09-01", "source": "claude", "prompt": ASK}])

    def test_min_words_drops_acknowledgements(self):
        write_jsonl(self.home / ".claude" / "history.jsonl", [
            {"project": self.project, "display": text, "timestamp": 1756720800000}
            for text in ("ok", "yes do", "commit and push", "how many signed up?")
        ])
        self.assertEqual([row[2] for row in self.run_script("--min-words", "3")],
                         ["commit and push", "how many signed up?"])
        self.assertEqual(len(self.run_script()), 4)

    def test_secrets_are_redacted(self):
        # Built from pieces so the fixtures never look like a live secret to a scanner.
        token = "A1b2C3d4" * 5
        cases = {
            "xoxb-" + "1" * 10: "[REDACTED]",
            "pwd=x": "pwd=[REDACTED]",
            "a://b:c@d": "a://[REDACTED]@d",
            "here is the key: re_" + token: "here is the key: [REDACTED]",
            "use sk-ant-" + token + " for it": "use [REDACTED] for it",
            "push with ghp_" + token: "push with [REDACTED]",
            "db is postgresql://app:" + token + "@db.example.com:5432/app":
                "db is postgresql://[REDACTED]@db.example.com:5432/app",
            "set password=hunter2 then retry": "set password=[REDACTED] then retry",
            "post to /api/webhooks/123/" + token:
                "post to /api/webhooks/[REDACTED]",
            "the token is " + token: "the token is [REDACTED]",
            # Longer names ending in a secret word, JSON and shell forms. All values are fake.
            "DB_PASSWORD=hunter2fake": "DB_PASSWORD=[REDACTED]",
            "PGPASSWORD=hunter2fake psql": "PGPASSWORD=[REDACTED] psql",
            "export ANTHROPIC_API_KEY=notprefixedFAKE1": "export ANTHROPIC_API_KEY=[REDACTED]",
            '{"api_key": "abcfake123zzz"}': '{"api_key": "[REDACTED]"}',
            "{'password': 'fake pass phrase'} fails": "{'password': '[REDACTED]'} fails",
            # Quotes, "&" and braces inside a value must not leave part of it behind.
            "password=\"hunt'er2fake\" quoted": 'password="[REDACTED]" quoted',
            "password=ab&cd{ef}fake amp": "password=[REDACTED] amp",
            'password="unclosedfake open': "password=[REDACTED] open",
            "aws_secret_access_key=wJalrFAKE/K7MDENGFAKE/bPxRfiFAKE":
                "aws_secret_access_key=[REDACTED]",
            "auth_token=" + "0f1e" * 8 + " now": "auth_token=[REDACTED] now",
            "send with SG." + "fake" * 5 + "." + "FAKE" * 6: "send with [REDACTED]",
            "mailgun key " + "3f2a" * 8: "mailgun key [REDACTED]",
            "mailgun key-" + "3f2a" * 8: "mailgun [REDACTED]",
            "curl -H 'Authorization: Basic ZmFrZTpmYWtlZmFrZQ==' x":
                "curl -H 'Authorization: Basic [REDACTED]' x",
            # Not secrets: a document id in a URL, a file name, ordinary words.
            "the password reset page": "the password reset page",
            "token count: 500 and max_tokens: 4096": "token count: 500 and max_tokens: 4096",
            "tokenizer: bpe": "tokenizer: bpe",
            "authorization: required here": "authorization: required here",
            "revert " + "a94a8fe5cc" * 4: "revert " + "a94a8fe5cc" * 4,
            "row 123e4567-e89b-12d3-a456-426614174000": "row 123e4567-e89b-12d3-a456-426614174000",
            "open /Users/me/Proj2024/src/App.tsx": "open /Users/me/Proj2024/src/App.tsx",
            "see https://example.com/a?b=c": "see https://example.com/a?b=c",
            "read /document/d/" + token + "/edit":
                "read /document/d/" + token + "/edit",
            "open AMS598_03b-BagsOfLittleBootstrapNotes.pdf":
                "open AMS598_03b-BagsOfLittleBootstrapNotes.pdf",
            "preprocessing_function_name_is_long": "preprocessing_function_name_is_long",
        }
        write_jsonl(self.home / ".claude" / "history.jsonl", [
            {"project": self.project, "display": text, "timestamp": 1756720800000}
            for text in cases
        ])
        self.assertEqual(sorted(row[2] for row in self.run_script()), sorted(cases.values()))
        self.assertEqual(sorted(row[2] for row in self.run_script("--no-redact")), sorted(cases))

    def test_invalid_arguments(self):
        for args in [("--since", "yesterday"), ("--since", "2026-02-30"),
                     ("--since", "20260901"), ("--max-len", "0"), ("--max-len", "-1"),
                     ("--max-len", "many"), ("--format", "xml"), ("--min-words", "0"),
                     ("--top", "0"), ("--top", "-3"), ("--top", "many")]:
            with self.subTest(args=args):
                out = subprocess.run([sys.executable, str(SCRIPT), self.project, *args],
                                     env=self.env, capture_output=True)
                self.assertEqual(out.returncode, 2)
                self.assertEqual(out.stdout, b"")
                self.assertNotIn(b"Traceback", out.stderr)

    def test_missing_project(self):
        out = subprocess.run([sys.executable, str(SCRIPT), str(self.home / "missing")],
                             env=self.env, capture_output=True)
        self.assertEqual(out.returncode, 2)
        self.assertIn(b"existing directory", out.stderr)

    def test_no_history(self):
        out = subprocess.run([sys.executable, str(SCRIPT), self.project],
                             env=self.env, capture_output=True)
        self.assertEqual(out.returncode, 1)
        self.assertEqual(out.stdout, b"")
        self.assertIn(b"checked, nothing for this folder", out.stderr)
        self.assertIn(b"come back after a few sessions", out.stderr)
        self.assertNotIn(b"Traceback", out.stderr)

    def test_few_prompts_hint_goes_to_stderr_only(self):
        write_jsonl(self.home / ".claude" / "history.jsonl", [
            {"project": self.project, "display": "how many signed up", "timestamp": 1756720800000},
        ])
        out = subprocess.run([sys.executable, str(SCRIPT), self.project, "--source", "claude"],
                             env=self.env, capture_output=True)
        self.assertEqual(out.returncode, 0)
        self.assertEqual(out.stdout.decode("utf-8").split("\t")[-1].strip(), "how many signed up")
        self.assertIn(b"Only 1 prompt so far", out.stderr)

    def test_unreadable_source_does_not_block_another_source(self):
        def unreadable(_, filters):
            raise PermissionError(13, "Permission denied")

        sources = {"claude": unreadable, "codex": lambda _, filters: ([("2026-09-01", ASK)], "synthetic")}
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.object(extract_asks, "SOURCES", sources), \
                patch.object(sys, "argv", [str(SCRIPT), self.project]), \
                patch.object(sys, "platform", "linux"), \
                redirect_stdout(stdout), redirect_stderr(stderr):
            extract_asks.main()
        self.assertEqual(stdout.getvalue(), f"2026-09-01\tcodex\t{ASK}\n")
        self.assertIn("claude: could not read session history", stderr.getvalue())

    def test_unreadable_cursor_database(self):
        """A Cursor store that is not SQLite is a read failure, not an empty history, and
        does not stop another source."""
        self.cursor_db([])
        db = next(self.home.rglob("state.vscdb"))
        db.write_bytes(b"not a database")
        self.history(("from claude history", "2026-09-01"))
        out = subprocess.run([sys.executable, str(SCRIPT), self.project],
                             env=self.env, capture_output=True)
        self.assertEqual(out.returncode, 0)
        self.assertEqual(out.stdout.decode("utf-8").split("\t")[-1].strip(), "from claude history")
        self.assertIn(b"cursor: could not read session history", out.stderr)
        self.assertNotIn(b"cursor: checked, nothing", out.stderr)
        out = subprocess.run([sys.executable, str(SCRIPT), self.project, "--source", "cursor"],
                             env=self.env, capture_output=True)
        self.assertEqual(out.returncode, 1)
        self.assertIn(b"cursor: could not read session history", out.stderr)
        self.assertNotIn(b"Traceback", out.stderr)

    def test_symlinked_project(self):
        """Tools record the resolved folder; a symlink to it must still find the history."""
        real = os.path.realpath(self.project)
        link = os.path.join(os.path.dirname(real), "link")
        try:
            os.symlink(real, link, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks need extra privileges here")
        self.check_linked_project(real, link)
        same_slug = os.path.join(os.path.dirname(real), "my-proj")
        os.symlink(real, same_slug, target_is_directory=True)
        self.check_linked_project(real, same_slug)

    @unittest.skipUnless(WINDOWS, "directory junctions are Windows-only")
    def test_junctioned_project(self):
        """Without admin rights Windows links a folder with a junction, not a symlink."""
        real = os.path.realpath(self.project)
        link = os.path.join(os.path.dirname(real), "link")
        subprocess.run(["cmd", "/c", "mklink", "/J", link, real], check=True, capture_output=True)
        self.addCleanup(os.rmdir, link)  # removes the junction, not its target
        self.check_linked_project(real, link)

    def check_linked_project(self, real, link):
        write_jsonl(
            self.home / ".claude" / "projects" / slug(real) / "s1.jsonl",
            [{"type": "user", "sessionId": "s1", "timestamp": "2026-09-01T10:00:00Z",
              "message": {"content": "from transcript"}}],
        )
        write_jsonl(
            self.home / ".claude" / "history.jsonl",
            [{"display": "from history", "project": real, "sessionId": "old",
              "timestamp": 1756720800000}],
        )
        write_jsonl(
            self.home / ".codex" / "sessions" / "2026" / "09" / "02" / "r.jsonl",
            [
                {"type": "session_meta", "payload": {"cwd": real, "source": "cli"}},
                {"type": "response_item", "timestamp": "2026-09-02T09:00:00Z",
                 "payload": {"role": "user", "content": [{"type": "input_text",
                                                          "text": "from codex"}]}},
            ],
        )
        self.project = link
        self.assertEqual(
            sorted(row[2] for row in self.run_script("--source", "claude")),
            ["from history", "from transcript"],
        )
        self.assertEqual(self.run_script("--source", "codex"), [["2026-09-02", "codex", "from codex"]])

    # --top: the asks typed most often, grouped by near-identical wording.

    def history(self, *prompts):
        """history.jsonl with each (text, YYYY-MM-DD) typed once in its own old session."""
        write_jsonl(self.home / ".claude" / "history.jsonl", [
            {"project": self.project, "display": text, "sessionId": f"h{i}", "timestamp": day}
            for i, (text, day) in enumerate(prompts)
        ])

    def run_top(self, *args, stdin=None):
        cmd = [sys.executable, str(SCRIPT), self.project, "--top", *args]
        if stdin is not None:
            cmd[1] = "-"
        out = subprocess.run(cmd, env=self.env, capture_output=True, stdin=stdin)
        self.assertEqual(out.returncode, 0, out.stderr.decode("utf-8", "replace"))
        rows = [row.split("\t") for row in out.stdout.decode("utf-8").splitlines()]
        return rows, out.stderr.decode("utf-8")

    BENGALI = "কমিট করো এবং পুশ করো"

    def test_top_groups_wording_and_orders_by_count(self):
        self.history(
            ("Run the tests please", "2026-09-01"),
            ("run the tests", "2026-09-02"),
            ("run the tests", "2026-09-03"),
            ("Can you run the tests?", "2026-09-04"),
            ("deploy to staging now", "2026-09-01"),
            ("deploy to staging now", "2026-09-02"),
            ("Deploy to staging now.", "2026-09-05"),
            ("deploy to production now", "2026-09-06"),
            ("deploy to production now", "2026-09-06"),
            ("deploy to production now", "2026-09-06"),
            ("enable dark mode", "2026-09-03"),
            ("enable dark mode", "2026-09-03"),
            ("disable dark mode", "2026-09-03"),
            ("disable dark mode", "2026-09-03"),
            (self.BENGALI, "2026-09-01"),
            (self.BENGALI + "।", "2026-09-02"),
            ("ok", "2026-09-01"), ("ok", "2026-09-01"), ("ok", "2026-09-01"),
            ("typed only once here", "2026-09-01"),
        )
        rows, err = self.run_top("10", "--source", "claude")
        self.assertEqual(rows, [
            ["4", "2026-09-04", "run the tests"],
            # Same count: the one used more recently first.
            ["3", "2026-09-06", "deploy to production now"],
            ["3", "2026-09-05", "deploy to staging now"],
            # Same count and date: alphabetical. Opposites stay apart.
            ["2", "2026-09-03", "disable dark mode"],
            ["2", "2026-09-03", "enable dark mode"],
            ["2", "2026-09-02", self.BENGALI + "।"],
        ])
        self.assertIn("groups by intent", err)
        self.assertIn("6 asks typed 2+ times", err)
        self.assertEqual(self.run_top("2", "--source", "claude")[0], rows[:2])

    def test_top_keeps_different_targets_apart(self):
        pairs = [
            ("fix the bug in a.py", "fix the bug in b.py"),
            ("bump the version to 1.2", "bump the version to 12"),
            ("do not push to main", "push to main please"),
            ("can't reach the server", "reach the server"),
            ("show issue 41 again", "show issue 42 again"),
            ("পুশ করো এখনই", "পুল করো এখনই"),
            ("কি হয়েছে এখানে", "কী হয়েছে এখানে"),
        ]
        self.history(*[(text, "2026-09-01") for pair in pairs for text in pair])
        rows, err = self.run_top("10")
        self.assertEqual(rows, [])
        self.assertIn("No ask was typed twice", err)

    def test_top_min_words_default_and_override(self):
        self.history(*[("ok", "2026-09-01")] * 5, *[("commit and push", "2026-09-02")] * 2)
        self.assertEqual(self.run_top("5")[0], [["2", "2026-09-02", "commit and push"]])
        self.assertEqual(self.run_top("5", "--min-words", "1")[0],
                         [["5", "2026-09-01", "ok"], ["2", "2026-09-02", "commit and push"]])
        # Without --top the default stays 1 and every prompt is listed as before.
        self.assertEqual(len(self.run_script()), 7)
        self.assertEqual(self.run_script()[0], ["2026-09-01", "claude", "ok"])

    def test_top_since_and_max_len(self):
        self.history(("check the build status", "2026-08-01"),
                     ("check the build status", "2026-09-01"),
                     ("check the build status", "2026-09-02"),
                     ("x " * 300, "2026-09-02"), ("x " * 300, "2026-09-03"))
        self.assertEqual(self.run_top("5", "--since", "2026-09-01")[0],
                         [["2", "2026-09-02", "check the build status"]])
        self.assertEqual(self.run_top("5", "--max-len", "1000")[0][0][0], "3")

    def test_top_jsonl(self):
        self.history((ASK, "2026-09-01"), (ASK + "!", "2026-09-02"), (ASK, "2026-09-03"))
        rows, _ = self.run_top("3", "--format", "jsonl")
        self.assertEqual([json.loads(row[0]) for row in rows],
                         [{"count": 3, "last_date": "2026-09-03", "prompt": ASK}])

    def test_top_redacts_before_grouping(self):
        first, second = "A1b2C3d4" * 5, "Z9y8X7w6" * 5
        self.history(("deploy it with sk-ant-" + first, "2026-09-01"),
                     ("deploy it with sk-ant-" + second, "2026-09-02"))
        rows, err = self.run_top("5")
        self.assertEqual(rows, [["2", "2026-09-02", "deploy it with [REDACTED]"]])
        self.assertIn("2 secrets replaced", err)
        self.assertEqual(self.run_top("5", "--no-redact")[0], [])

    def test_top_counts_each_typed_prompt_once(self):
        """A resumed session copies earlier turns (same uuid) into a new transcript, and
        history.jsonl logs every prompt of a session whose transcript survives."""
        folder = self.home / ".claude" / "projects" / slug(self.project)
        typed = {"type": "user", "sessionId": "s1", "uuid": "u1",
                 "timestamp": "2026-09-01T10:00:00Z", "message": {"content": "review the open PRs"}}
        write_jsonl(folder / "s1.jsonl", [typed])
        write_jsonl(folder / "s2.jsonl", [
            dict(typed, sessionId="s2"),
            {"type": "user", "sessionId": "s2", "uuid": "u2",
             "timestamp": "2026-09-02T10:00:00Z", "message": {"content": "review the open PRs"}},
        ])
        write_jsonl(self.home / ".claude" / "history.jsonl", [
            {"project": self.project, "display": "review the open PRs", "sessionId": "s1",
             "timestamp": "2026-09-01"},
        ])
        self.assertEqual(self.run_top("5")[0], [["2", "2026-09-02", "review the open PRs"]])

    def test_top_counts_across_sources(self):
        self.history(("summarise the latest logs", "2026-09-01"))
        write_jsonl(self.home / ".codex" / "sessions" / "2026" / "09" / "02" / "r.jsonl", [
            {"type": "session_meta", "payload": {"cwd": self.project, "source": "cli"}},
            {"type": "response_item", "timestamp": "2026-09-02T09:00:00Z", "payload": {
                "role": "user", "content": [{"type": "input_text",
                                             "text": "Summarise the latest logs."}]}},
        ])
        self.assertEqual(self.run_top("5")[0], [["2", "2026-09-02", "Summarise the latest logs."]])

    def test_top_from_stdin(self):
        """The README's no-install trial: python3 - . --top 10 < scripts/extract_asks.py"""
        self.history(*[("open the dashboard page", "2026-09-01")] * 2)
        with open(SCRIPT, "rb") as script:
            rows, err = self.run_top("10", stdin=script)
        self.assertEqual(rows, [["2", "2026-09-01", "open the dashboard page"]])
        with open(SCRIPT, "rb") as script:
            out = subprocess.run([sys.executable, "-", "--help"], env=self.env,
                                 capture_output=True, stdin=script)
        self.assertEqual(out.returncode, 0)
        self.assertIn(b"usage: extract_asks.py", out.stdout)
        self.assertIn(b"--top N", out.stdout)
        with open(SCRIPT, "rb") as script:
            out = subprocess.run([sys.executable, "-", "--top", "0"], env=self.env,
                                 capture_output=True, stdin=script)
        self.assertEqual(out.returncode, 2)
        self.assertIn(b"extract_asks.py: error:", out.stderr)

    def test_top_group_key(self):
        key = extract_asks.group_key
        self.assertEqual(key("Please, can you run the TESTS?"), key("run tests"))
        self.assertNotEqual(key("fix a.py"), key("fix py"))
        # A question and an action on the same thing stay in separate groups.
        self.assertNotEqual(key("check the point mapping"), key("fix the point mapping"))
        # Bengali vowel signs (combining marks) are part of the word, and a zero-width
        # joiner does not split it.
        self.assertEqual(key("কী"), ("কী",))
        self.assertEqual(key("র\u200d্যাব"), key("র্যাব"))
        self.assertNotEqual(key("🚀 🚀 🚀"), key("✅ ✅ ✅"))

    @unittest.skipUnless(WINDOWS, "Windows path layout")
    def test_windows_slug(self):
        self.assertEqual(slug("C:\\Users\\me\\proj"), "C--Users-me-proj")


if __name__ == "__main__":
    unittest.main()
