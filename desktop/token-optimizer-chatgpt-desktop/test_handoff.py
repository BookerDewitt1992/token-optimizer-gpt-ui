"""Only synthetic local data and an isolated CLI process."""
import json
import sqlite3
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

    def execute(self, sid=A, home=None, ok=False, args=(), **env):
        p = subprocess.run([sys.executable, "-I", "-B", SCRIPT, "--home", home or self.home, *args, sid],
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
        self.assertEqual(set(result), {"sessionId", "createdAtMs", "text", "source", "sourceAtMs"})
        self.assertEqual(result["source"], "rollout")
        self.assertEqual(result["sourceAtMs"], self.a.stat().st_mtime_ns // 1_000_000)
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

    def append(self, text):
        with self.a.open("a", encoding="utf-8") as file:
            file.write(text)

    def test_budget_protects_task_decisions_errors_files_and_questions(self):
        self.add(A, "Ziel Radlager. You must preserve the brake cable. " + "🚲" * 2800)
        self.append(record("response_item", type="function_call", name="update_plan",
                           call_id="plan", arguments={"plan": [
                               {"step": "Speichen messen", "status": "in_progress"},
                               {"step": "Probefahrt", "status": "pending"}]})
                    + record("response_item", type="function_call", name="apply_patch", call_id="patch",
                             arguments={"patch": "*** Update File: wheel.py\n"})
                    + record("response_item", type="function_call", name="exec_command", call_id="check",
                             arguments={"cmd": "pytest tests/test_axle.py"})
                    + record("event_msg", type="exec_command_end", call_id="check",
                             exit_code=1, aggregated_output="error")
                    + record("response_item", type="message", role="assistant", content=[
                        {"type": "output_text", "text": "Wir haben uns für Stahl entschieden. Welche Felge passt?"}]))
        self.execute(ok=True, args=("--budget", "900"))
        body = json.loads(self.target.read_bytes())["text"]
        self.assertLessEqual(len(body.encode("utf-16-le")) // 2, 900)
        markers = ("Ziel Radlager", "brake cable", "Speichen messen", "Probefahrt", "wheel.py",
                   "pytest tests/test_axle.py", "Stahl entschieden", "Welche Felge passt?")
        for marker in markers:
            self.assertIn(marker, body)
        self.assertIn("Vorgabe · You must preserve the brake cable.", body)
        self.assertIn("Nächster Schritt · Speichen messen", body)
        # Compare with the fork's unmodified checkpoint renderer on the
        # exact same artificial transcript and the same 900-unit budget.
        baseline = """
import sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
import compact_hooks, recovery
m = compact_hooks.engine(Path(sys.argv[2]), sys.argv[3])
state = m._extract_session_state(Path(sys.argv[4]), tail_lines=500)
body = m._render_checkpoint_sections(m._checkpoint_sections(state), budget=900-len(recovery.HEADER))
body = body.replace("lines omitted; full state in the .json sidecar", "lines omitted")
print(recovery.shorten(recovery.HEADER + m._neutralize_recovered_body(body), 900))
"""
        prior = subprocess.check_output([sys.executable, "-I", "-B", "-c", baseline, SCRIPT.parent,
                                         self.home, A, self.a], text=True, timeout=15, cwd=self.root,
                                        env={"HOME":str(self.profile), "CODEX_HOME":str(self.home),
                                             "LANG":"C.UTF-8", "PATH":"/usr/bin:/bin"})
        prior_hits = sum(marker in prior for marker in markers)
        self.assertLess(prior_hits, len(markers))
        print(f"900 UTF-16 · Checkpoint {prior_hits}/{len(markers)} · Übergabe {len(markers)}/{len(markers)}")
        self.assertIn("…", body)
        self.assertNotIn("blue car", body)
        self.assertNotIn("sidecar", body)

    def test_german_constraints_and_unconfirmed_next_step(self):
        self.a.write_text(record("session_meta", id=A)
                          + record("response_item", type="message", role="user", content=[
                              {"type":"input_text", "text":"Repariere das Hinterrad. " + "Blau " * 120
                               + "ist die Farbe. Die Speichen dürfen nicht verändert werden."}])
                          + record("response_item", type="message", role="assistant", content=[
                              {"type":"output_text", "text":"Ich habe mich für Stahl entschieden. "
                               "Als Nächstes prüfe ich die Nabe. Ist das Lager neu?"}]))
        self.execute(ok=True, args=("--budget", "512"))
        body = json.loads(self.target.read_bytes())["text"]
        self.assertIn("Vorgabe · Die Speichen dürfen nicht verändert werden.", body)
        self.assertIn("Vorschlag · Als Nächstes prüfe ich die Nabe.", body)
        self.assertIn("Entscheidung · Ich habe mich für Stahl entschieden.", body)
        self.assertIn("Ist das Lager neu?", body)
        self.assertNotIn("Nächster Schritt ·", body)

    def test_token_metadata_expires_on_new_turn_and_unsupported_ranges_fail(self):
        self.execute(args=("--budget", "511"))
        self.execute(args=("--budget", "4001"))
        self.append(record("event_msg", type="token_count", info={
            "last_token_usage": {"input_tokens": 2000, "output_tokens": 15},
            "total_token_usage": {"input_tokens": 5990, "output_tokens": 22, "total_tokens": 6012},
            "model_context_window": 8000}))
        self.execute(ok=True, args=("--budget", "512"))
        self.assertEqual(json.loads(self.target.read_bytes())["totalTokens"], 6012)
        self.append(record("event_msg", type="task_started", turn_id="next"))
        self.execute(ok=True)
        self.assertNotIn("totalTokens", json.loads(self.target.read_bytes()))

    def test_checkpoint_mode_has_no_fallback_and_rejects_rebinding(self):
        self.execute(args=("--from-checkpoint",))
        self.append(record("event_msg", type="task_started", turn_id="turn-1")
                    + record("event_msg", type="token_count", info={
                        "model_context_window": 64000, "last_token_usage": {"input_tokens": 26000, "output_tokens": 10}}))
        payload = {"session_id": A, "transcript_path": str(self.a), "hook_event_name": "Stop",
                   "turn_id": "turn-1", "stop_hook_active": False}
        proc = subprocess.run([sys.executable, "-I", "-B", SCRIPT.with_name("compact_hooks.py"),
                               "--home", self.home, "--event", "Stop"],
                              input=json.dumps(payload), text=True, capture_output=True, timeout=15, check=True,
                              cwd=self.root, env={"HOME":str(self.profile), "CODEX_HOME":str(self.home),
                                                 "PATH":"/usr/bin:/bin", "LANG":"C.UTF-8"})
        self.assertEqual(json.loads(proc.stdout), {})
        self.append(record("event_msg", type="task_complete", turn_id="turn-1"))
        self.execute(ok=True, args=("--from-checkpoint",))
        result = json.loads(self.target.read_bytes())
        self.assertEqual(result["source"], "checkpoint")
        self.assertLessEqual(result["sourceAtMs"], result["createdAtMs"])
        self.assertIn("red bicycle", result["text"])
        self.assertNotIn("blue car", result["text"])
        self.target.unlink()
        self.append(record("event_msg", type="user_message", message="Switch to a different project"))
        self.execute(args=("--from-checkpoint",))

    def test_ambiguous_index_and_inherited_rollouts(self):
        db = sqlite3.connect(self.home / "state_10.sqlite")
        try:
            db.execute("CREATE TABLE threads(id TEXT, rollout_path TEXT)")
            db.executemany("INSERT INTO threads VALUES (?,?)", [(A, str(self.a)), (B, str(self.a))])
            db.commit()
            self.execute()
            db.execute("DELETE FROM threads WHERE id=?", (B,))
            db.commit()
        finally:
            db.close()
        self.a.write_text(record("session_meta", id=A, forked_from_id=B)
                          + record("event_msg", type="user_message", message="Return the red bicycle"))
        self.execute()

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
