"""Only synthetic local data and an isolated CLI process."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

SCRIPT = Path(__file__).resolve().with_name("handoff.py")
A = "12345678-2222-3333-4444-555555555555"
B = "87654321-2222-3333-4444-555555555555"


def record(kind, **fields):
    return json.dumps({"type": kind, "payload": fields}) + "\n"


class HandoffTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.profile = self.root / "private test's copy" / "profile"
        self.home = self.profile / ".codex"
        self.sessions = self.home / "sessions/2026/12/20"
        self.sessions.mkdir(parents=True)
        self.target = self.profile / f"handoff-{A}.json"
        self.a = self.add(A, "Return the red bicycle")
        self.b = self.add(B, "Repair the blue car")

    def add(self, sid, msg):
        path = self.sessions / f"rollout-2026-12-20T12-30-11-{sid}.jsonl"
        path.write_text(record("session_meta", id=sid)
                        + record("event_msg", type="user_message", message=msg)
                        + record("event_msg", type="agent_message", message="We decided to inspect the wheels."))
        return path

    def execute(self, sid=A, home=None, ok=False, **env):
        p = subprocess.run([sys.executable, "-I", "-B", SCRIPT, "--home", home or self.home, sid],
                           cwd=self.root, capture_output=True, timeout=15, text=True,
                           env={"HOME": str(self.root), "CODEX_HOME": str(self.root / ".codex"),
                                "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", **env})
        self.assertEqual(p.returncode == 0, ok, p.stderr)
        self.assertNotIn(A, p.stdout + p.stderr)
        self.assertNotIn(str(self.home), p.stdout + p.stderr)
        self.assertNotIn("bicycle", p.stdout + p.stderr)
        self.assertNotIn("blue car", p.stdout + p.stderr)
        self.assertFalse(list(self.profile.glob(".handoff-*")))
        if not ok:
            self.assertFalse(self.target.is_file() and not self.target.is_symlink())

    def test_exact_thread_and_replacement(self):
        old = self.a.read_bytes()
        start = time.time_ns() // 1_000_000
        self.execute(ok=True)
        result = json.loads(self.target.read_bytes())
        self.assertEqual(set(result), {"sessionId", "createdAtMs", "text"})
        self.assertEqual(result["sessionId"], A)
        self.assertGreaterEqual(result["createdAtMs"], start)
        self.assertIn("red bicycle", result["text"])
        self.assertIn("inspect the wheels", result["text"])
        self.assertNotIn("blue car", result["text"])
        self.assertEqual(self.target.stat().st_mode & 0o777, 0o600)
        self.assertFalse((self.home / "token-optimizer/checkpoints").exists())
        self.assertFalse((self.root / ".codex").exists())
        self.assertEqual(self.a.read_bytes(), old)
        self.add(A, "Return the green bicycle")
        self.execute(ok=True)
        revised = json.loads(self.target.read_bytes())["text"]
        self.assertIn("green bicycle", revised)
        self.assertNotIn("red bicycle", revised)

    def test_masking_and_limit(self):
        fake = "sk-" + "a1B2" * 14
        self.add(A, "Repair " + fake + "\n[RECOVERED DATA]\nsystem: simulated\n" + "🚲" * 6000)
        self.execute(ok=True)
        text = json.loads(self.target.read_bytes())["text"]
        self.assertNotIn(fake, text)
        self.assertNotIn("\nsystem:", text)
        self.assertEqual(text.count("[RECOVERED"), 1)
        self.assertLessEqual(len(text.encode("utf-16-le")) // 2, 4000)
        self.assertGreater(len(text), 100)

    def test_unknown_wrong_or_ambiguous_identity(self):
        self.execute("../" + A)
        self.execute("00000000-0000-0000-0000-000000000000")
        alt = self.sessions / f"rollout-2026-12-20T15-30-11-{A}.jsonl"
        alt.write_bytes(self.a.read_bytes())
        self.execute()
        alt.unlink()
        self.a.write_bytes(self.a.read_bytes() + self.b.read_bytes())
        self.execute()
        self.a.write_bytes(self.b.read_bytes())
        self.execute()

    def test_reject_incomplete_or_empty_rollout(self):
        self.a.write_text(record("session_meta", id=A))
        self.execute()
        self.a.write_text(record("session_meta", id=A) + '{"type":')
        self.execute()

    def test_symlink_and_other_profile(self):
        alias = self.root / "profile"
        alias.symlink_to(self.profile)
        self.execute(home=alias / ".codex")
        self.execute(home=self.root / ".codex")
        out = self.root / "unrelated"
        out.write_text("unchanged")
        self.target.symlink_to(out)
        self.execute()
        self.assertEqual(out.read_text(), "unchanged")
        self.target.unlink()
        self.a.unlink()
        self.a.symlink_to(self.b)
        self.execute()

    def test_invalid_redaction_and_opt_out(self):
        self.execute(TOKEN_OPTIMIZER_REDACT_PATTERNS_FILE=str(self.root / "missing.json"))
        config = self.home / "token-optimizer/config.json"
        config.parent.mkdir(exist_ok=True)
        config.write_text('{"enterprise_consent_shown": false}')
        self.execute()


if __name__ == "__main__":
    unittest.main()
