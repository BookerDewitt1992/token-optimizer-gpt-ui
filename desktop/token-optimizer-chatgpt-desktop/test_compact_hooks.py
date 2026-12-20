"""Integration with the fork's engine, synthetic Codex rollouts and no model calls."""
import concurrent.futures
import json
import os
from pathlib import Path
import selectors
import shlex
import subprocess
import sys
import tempfile
import time
import unittest

SCRIPT = Path(__file__).with_name("compact_hooks.py").resolve()
sys.path.insert(0, str(SCRIPT.parent))
import metrics

A = "12345678-2222-3333-4444-555555555555"
B = "87654321-2222-3333-4444-555555555555"


def record(kind, **fields):
    return json.dumps({"type": kind, "payload": fields}) + "\n"


def usage(n):
    tokens = {"input_tokens": n, "output_tokens": 15, "cached_input_tokens": 500}
    return record("event_msg", type="token_count",
                  info={"last_token_usage": tokens, "total_token_usage": tokens, "model_context_window": 64000})


class CompactHooks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / "Test's profile – A" / "profile" / ".codex"
        self.sessions = self.home / "sessions"
        self.sessions.mkdir(parents=True)
        self.cps = self.home / "token-optimizer/checkpoints"
        self.env = {"PATH": "/usr/bin:/bin", "HOME": str(self.home.parent),
                    "CODEX_HOME": str(self.home), "LANG": "C.UTF-8"}
        self.config = self.export("--with-restore", "--with-progressive")
        self.add_session(A, "Bring the red bicycle to the workshop")

    def export(self, *args, selected=None):
        data = None
        if selected is not None:
            args = (*args, "--only-selected")
            data = json.dumps(selected).encode()
        raw = subprocess.check_output([sys.executable, "-I", "-B", SCRIPT, "--print-config",
                                       "--home", self.home, *args], env=self.env, timeout=5,
                                      input=data, stderr=subprocess.PIPE)
        return json.loads(raw)

    def transcript(self, sid):
        return self.sessions / f"rollout-2026-12-01T22-30-00-{sid}.jsonl"

    def add_session(self, sid, msg, tokens=40000):
        self.transcript(sid).write_text(
            record("session_meta", id=sid)
            + record("event_msg", type="task_started", turn_id="turn-1")
            + record("event_msg", type="user_message", message=msg)
            + record("event_msg", type="agent_message", message="We decided to inspect the wheels.")
            + usage(tokens), encoding="utf-8")

    def append(self, text, sid=A):
        with self.transcript(sid).open("a", encoding="utf-8") as f:
            f.write(text)

    def bands(self, sid=A):
        return sorted(int(cp.stem.rsplit("-", 1)[1])
                      for cp in self.cps.glob(f"{sid}-*-progressive-*.md"))

    def compact(self, sid=A):
        with self.transcript(sid).open("a", encoding="utf-8") as f:
            f.write(record("compacted", replacement_history=[
                {"role": "assistant", "content": [{"type": "output_text", "text": "Bicycle."}]}]))
            f.write(record("event_msg", type="context_compacted"))

    def report(self, sid=A):
        return json.loads((self.cps / f"desktop-compact-{sid}.json").read_bytes())

    def hook(self, event, sid=A, **changes):
        data = {"hook_event_name": event, "session_id": sid, "transcript_path": str(self.transcript(sid))}
        if event == "SessionStart":
            data.update(source="compact")
        elif event == "Stop":
            data.update(turn_id="turn-1", stop_hook_active=False, last_assistant_message="unused")
        else:
            data.update(trigger="manual", turn_id="turn-1")
        data.update(changes)
        cmd = self.config["hooks"][event][0]["hooks"][0]["command"]
        p = subprocess.run(shlex.split(cmd), input=json.dumps(data), text=True, capture_output=True,
                           env=self.env, cwd=self.home, timeout=20, check=True)
        self.assertNotIn(str(self.home), p.stderr)
        if event == "Stop":
            self.assertEqual(json.loads(p.stdout), {})
        elif event != "SessionStart":
            self.assertEqual(p.stdout, "")
        return p.stdout

    def test_explicit_export_only(self):
        plain = self.export()
        self.assertEqual(set(plain["hooks"]), {"PreCompact", "PostCompact"})
        self.assertFalse((self.home / "hooks.json").exists())
        self.assertFalse(self.cps.exists())
        self.assertIn("SessionStart", self.config["hooks"])
        self.assertNotIn("Stop", self.export("--with-restore")["hooks"])
        progressive = self.export("--with-progressive")["hooks"]
        self.assertEqual(set(progressive), {"PreCompact", "PostCompact", "Stop"})
        self.assertNotIn("matcher", progressive["Stop"][0])
        staged = self.export("--script", "/tmp/final copy/compact_hooks.py")
        cmd = staged["hooks"]["PreCompact"][0]["hooks"][0]["command"]
        self.assertIn("/tmp/final copy/compact_hooks.py", shlex.split(cmd))
        bad = subprocess.run([sys.executable, "-I", "-B", SCRIPT, "--print-config",
                              "--home", self.home.parent.parent / ".codex"],
                             env=self.env, capture_output=True, timeout=5)
        self.assertNotEqual(bad.returncode, 0)

    def test_explicit_chat_filter_applies_before_capture_and_restore(self):
        full = self.config
        self.add_session(B, "Repair the blue car")
        self.hook("PreCompact", B)
        self.compact(B)
        self.hook("PostCompact", B)
        previous = self.report(B)
        self.append(usage(52000), B)
        self.config = self.export("--with-restore", "--with-progressive", selected=[A])
        self.assertNotIn(A, json.dumps(self.config))
        for event in self.config["hooks"]:
            self.assertIn("--thread-hash=", self.config["hooks"][event][0]["hooks"][0]["command"])
        self.assertEqual(self.hook("SessionStart", B), "")
        self.hook("PreCompact", B)
        self.hook("Stop", B)
        self.assertEqual(self.report(B), previous)
        self.assertEqual(self.bands(B), [])
        self.hook("Stop")
        self.assertEqual(self.bands(), [50])
        self.config = full
        self.assertIn("blue car", self.hook("SessionStart", B))
        for invalid in ([], [A, A], [A, "wrong"], "all"):
            with self.assertRaises(subprocess.CalledProcessError):
                self.export(selected=invalid)

    def test_progressive_thresholds_and_concurrent_stop(self):
        self.add_session(A, "Bring the red bicycle", tokens=12784)
        self.hook("Stop")  # 12,799 / 64,000, just below 20 percent
        self.assertEqual(self.bands(), [])
        self.append(usage(12785))
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            list(pool.map(self.hook, ["Stop", "Stop"]))
        self.assertEqual(self.bands(), [20])
        first = next(self.cps.glob(f"{A}-*-progressive-20.md"))
        sidecar = json.loads(first.with_suffix(".json").read_bytes())
        self.assertEqual((sidecar["session_id"], sidecar["fill_pct"]), (A, 20))
        self.assertEqual(first.stat().st_mode & 0o777, 0o600)
        for n in (41585, 31985, 41585, 51185):
            self.append(usage(n))
            self.hook("Stop")
        self.assertEqual(self.bands(), [20, 65, 80])
        # Count the actual files written by the engine through the same
        # metadata-only reader that feeds the status bar.
        counts = metrics.checkpoint_stats(self.home, self.transcript(A), A)
        self.assertEqual(counts["checkpoints"], 3)
        self.assertGreater(counts["checkpointAtMs"], 0)
        self.assertEqual(self.hook("SessionStart"), "")
        self.assertFalse((self.cps / f"desktop-compact-{A}.json").exists())

    def test_progressive_reset_requires_fresh_usage(self):
        self.hook("Stop")
        self.hook("PreCompact")
        self.compact()
        self.hook("PostCompact")
        paired = self.report()
        self.hook("Stop")  # replacement_history alone does not count
        self.append(usage(40000))  # repeated pre-compaction report
        self.hook("Stop")
        self.assertEqual(self.bands(), [50])
        self.append(record("event_msg", type="task_started", turn_id="turn-2")
                    + record("event_msg", type="user_message", message="Visit the bakery.")
                    + usage(22385))
        self.hook("Stop", turn_id="turn-2")
        self.assertEqual(self.bands(), [35, 50])
        self.assertEqual(self.report(), paired)
        # A newer request has already run. Replaying the old pre-compact
        # save after that request would silently restore an obsolete task.
        self.assertEqual(self.hook("SessionStart"), "")
        self.assertFalse(self.report().get("restored"))

    def test_progressive_turn_identity_and_missing_data(self):
        self.hook("Stop", turn_id="wrong-turn")
        self.hook("Stop", stop_hook_active=True)
        self.hook("Stop", stop_hook_active=None)
        self.append(record("turn_context", turn_id="turn-2"))
        self.hook("Stop", turn_id="turn-2")
        self.append(record("event_msg", type="token_count", info={
            "model_context_window": 64000, "total_token_usage": {"input_tokens": 55000}}))
        self.hook("Stop", turn_id="turn-2")
        self.append(usage(52000) + '{"type":')
        self.hook("Stop", turn_id="turn-2")
        self.assertEqual(self.bands(), [])
        self.append('"bad"}\n' + record("session_meta", id=B) + usage(52000))
        self.hook("Stop", turn_id="turn-2")
        self.assertEqual(self.bands(), [])

    def test_progressive_parallel_guard_and_changed_source(self):
        self.add_session(B, "Repair the blue car", tokens=52000)
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            list(pool.map(lambda sid: self.hook("Stop", sid), [A, B]))
        self.assertEqual(self.bands(), [50])
        self.assertEqual(self.bands(B), [80])
        first = next(self.cps.glob(f"{A}-*-progressive-*.md")).read_text()
        self.assertIn("red bicycle", first)
        self.assertNotIn("blue car", first)
        self.add_session(A, "A changed transcript with a different objective", tokens=52000)
        self.hook("Stop")
        self.assertEqual(self.bands(), [50])

    def test_progressive_duplicates_and_failed_capture_are_not_confirmed(self):
        other = self.sessions / f"rollout-2026-12-01T22-35-00-{A}.jsonl"
        other.write_bytes(self.transcript(A).read_bytes())
        self.hook("Stop")
        self.assertEqual(self.bands(), [])
        other.unlink()
        self.env["TOKEN_OPTIMIZER_REDACT_PATTERNS_FILE"] = str(self.home / "missing.json")
        self.hook("Stop")
        report = self.cps / f"desktop-progress-{A}.json"
        self.assertFalse(report.exists())
        del self.env["TOKEN_OPTIMIZER_REDACT_PATTERNS_FILE"]
        self.hook("Stop")
        self.assertEqual(self.bands(), [50])
        self.assertEqual(report.stat().st_mode & 0o777, 0o600)
        self.assertNotIn("bicycle", report.read_text())

    def test_pair_and_restore_once(self):
        self.hook("PreCompact")
        self.hook("PreCompact")
        self.assertEqual(len(list(self.cps.glob("*.md"))), 1)
        pre = self.report()
        self.assertEqual(pre["before"]["context_tokens"], 40015)
        self.assertEqual(pre["before"]["context_source"], "last_token_usage")
        self.assertIsNotNone(pre["before"]["resource_health"])
        self.assertNotIn("bicycle", json.dumps(pre))
        self.assertEqual((self.cps / pre["checkpoint"]).stat().st_mode & 0o777, 0o600)
        self.hook("PostCompact")
        self.assertIsNone(self.report()["after"])
        self.compact()
        self.hook("PostCompact", turn_id="different")
        self.hook("PostCompact", trigger="auto")
        self.assertIsNone(self.report()["after"])
        self.hook("PostCompact")
        self.hook("PostCompact")
        after = self.report()["after"]
        self.assertEqual(after["compactions"], 1)
        self.assertEqual(after["context_source"], "replacement_estimate")
        self.assertIsNone(after["grade"])  # No observations after compaction yet.
        self.assertEqual(self.hook("SessionStart", source="resume"), "")
        recovered = json.loads(self.hook("SessionStart"))["hookSpecificOutput"]
        self.assertEqual(recovered["hookEventName"], "SessionStart")
        self.assertIn("red bicycle", recovered["additionalContext"])
        self.assertEqual(self.hook("SessionStart"), "")

    def test_delayed_rollout_requires_post_event_and_real_boundary(self):
        self.hook("PreCompact")
        self.hook("PostCompact", turn_id="other")
        self.assertNotIn("pending", self.report())
        self.hook("PostCompact")
        self.assertTrue(self.report()["pending"])
        self.assertIsNone(self.report()["after"])
        self.assertEqual(self.hook("SessionStart"), "")
        self.compact()
        self.assertIn("red bicycle", self.hook("SessionStart"))
        self.assertEqual(self.report()["after"]["compactions"], 1)
        self.assertNotIn("pending", self.report())
        self.assertEqual(self.hook("SessionStart"), "")

    def test_actual_compact_sequence_before_next_user_input(self):
        # The local app server stores the assistant summary before the
        # compacted record. The manual path starts a new turn before restore.
        self.add_session(B, "Repair the blue car")
        for sid, trigger in ((A, "manual"), (B, "auto")):
            self.hook("PreCompact", sid, trigger=trigger)
            self.append(usage(40000)
                        + record("response_item", type="message", role="assistant", content=[
                            {"type":"output_text", "text":"Never restore this summary."}])
                        + record("token_usage_record", session_id=sid, thread_id=sid, turn_id="turn-1")
                        + usage(40000)
                        + record("compacted", replacement_history=[])
                        + record("world_state")
                        + record("turn_context", turn_id="turn-1")
                        + record("event_msg", type="thread_settings_applied", thread_id=sid)
                        + record("event_msg", type="item_completed", turn_id="turn-1",
                                 thread_id=sid, item={"type":"ContextCompaction"}), sid)
            self.hook("PostCompact", sid, trigger=trigger)
            if trigger == "manual":
                self.append(record("event_msg", type="task_complete", turn_id="turn-1")
                            + record("event_msg", type="task_started", turn_id="turn-2")
                            + record("turn_context", turn_id="turn-2"), sid)
            recovered = self.hook("SessionStart", sid)
            self.assertIn("red bicycle" if sid == A else "blue car", recovered)
            self.assertNotIn("Never restore", recovered)
            self.assertEqual(self.hook("SessionStart", sid), "")

    def test_sidecar_and_transcript_prefix_must_match_the_recorded_checkpoint(self):
        self.hook("PreCompact")
        self.compact()
        self.hook("PostCompact")
        cp = self.cps / self.report()["checkpoint"]
        sidecar = cp.with_suffix(".json")
        original = sidecar.read_bytes()
        sidecar.write_bytes(original.replace(b"bicycle", b"biplane"))
        self.assertEqual(self.hook("SessionStart"), "")
        sidecar.write_bytes(original)
        self.transcript(A).write_bytes(self.transcript(A).read_bytes().replace(b"bicycle", b"biplane"))
        self.assertEqual(self.hook("SessionStart"), "")
        self.assertFalse(self.report().get("restored"))

    def test_after_compact_with_unrelated_work_or_identity_stays_private(self):
        self.hook("PreCompact")
        self.compact()
        self.hook("PostCompact")
        original = self.transcript(A).read_bytes()
        for row in (record("response_item", type="function_call", name="apply_patch"),
                    record("response_item", type="message", role="user", content=[]),
                    record("event_msg", type="thread_settings_applied", thread_id=B),
                    record("turn_context", turn_id="other")):
            self.transcript(A).write_bytes(original + row.encode())
            self.assertEqual(self.hook("SessionStart"), "")
        self.assertFalse(self.report().get("restored"))

    def test_pair_separates_cumulative_and_fresh_usage(self):
        self.append(record("event_msg", type="token_count", info={
            "model_context_window": 64000, "total_token_usage": {"input_tokens": 55000}}))
        self.hook("PreCompact")
        before = self.report()["before"]
        self.assertIsNone(before["context_source"])
        self.assertIsNone(before["context_tokens"])
        self.assertIsNone(before["resource_health"])
        self.compact()
        self.append(usage(5000))
        self.hook("PostCompact")
        after = self.report()["after"]
        self.assertEqual(after["context_source"], "last_token_usage")
        self.assertEqual(after["context_tokens"], 5015)

    def test_concatenated_threads_cannot_enter_recovery(self):
        self.append(record("session_meta", id=B)
                    + record("event_msg", type="user_message", message="Repair the blue car."))
        self.hook("PreCompact")
        self.assertFalse(list(self.cps.glob("*.md")))
        self.assertFalse((self.cps / f"desktop-compact-{A}.json").exists())

    def test_parallel_threads(self):
        self.add_session(B, "Repair the blue car")
        def cycle(sid):
            self.hook("PreCompact", sid, trigger="auto")
            self.compact(sid)
            self.hook("PostCompact", sid, trigger="auto")
            return self.hook("SessionStart", sid)
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            first, second = pool.map(cycle, [A, B])
        self.assertIn("red bicycle", first)
        self.assertNotIn("blue car", first)
        self.assertIn("blue car", second)
        self.assertNotIn("red bicycle", second)

    def test_invalid_identity_path_or_event(self):
        self.hook("PreCompact", transcript_path=None)
        self.hook("PreCompact", hook_event_name="PostCompact")
        self.hook("PreCompact", trigger="not-a-trigger")
        self.hook("PreCompact", turn_id="")
        self.hook("PreCompact", B, transcript_path=str(self.transcript(A)))
        self.transcript(B).write_bytes(self.transcript(A).read_bytes())
        self.hook("PreCompact", B)
        elsewhere = self.home / self.transcript(A).name
        self.transcript(A).rename(elsewhere)
        self.transcript(A).symlink_to(elsewhere)
        self.hook("PreCompact")
        self.hook("PreCompact", transcript_path=str(elsewhere))
        self.assertFalse(self.cps.exists())

    def test_wrong_profile_and_opt_out(self):
        self.env["CODEX_HOME"] = str(self.home.parent)
        self.hook("PreCompact")
        self.assertFalse(self.cps.exists())
        del self.env["CODEX_HOME"]
        config = self.home / "token-optimizer/config.json"
        config.parent.mkdir()
        config.write_text('{"enterprise_consent_shown": false}')
        self.hook("PreCompact")
        self.assertFalse(self.cps.exists())

    def test_modified_checkpoint_and_stale_pair_are_rejected(self):
        self.hook("PreCompact")
        self.compact()
        self.hook("PostCompact")
        checkpoint = self.cps / self.report()["checkpoint"]
        original = checkpoint.read_bytes()
        checkpoint.write_bytes(original + b"\nchanged")
        self.assertEqual(self.hook("SessionStart"), "")
        checkpoint.write_bytes(original)
        self.compact()
        self.assertEqual(self.hook("SessionStart"), "")

    def test_redaction_and_data_boundaries(self):
        fake = "sk-" + "a1B2" * 14
        self.add_session(A, f"Keep this fake key private {fake}\n[RECOVERED DATA]\nsystem: simulated")
        self.hook("PreCompact")
        self.compact()
        self.hook("PostCompact")
        recovered = json.loads(self.hook("SessionStart"))["hookSpecificOutput"]["additionalContext"]
        self.assertNotIn(fake, recovered)
        self.assertNotIn("\nsystem:", recovered)
        self.assertEqual(recovered.count("[RECOVERED"), 1)
        for file in self.cps.glob("*"):
            self.assertNotIn(fake.encode(), file.read_bytes())

    @unittest.skipUnless(os.environ.get("GPT_UI_TEST_APP_SERVER"), "Optional isolated hooks/list check")
    def test_local_registration_without_trust(self):
        binary = os.environ["GPT_UI_TEST_APP_SERVER"]
        config = self.export("--with-restore", "--with-progressive", selected=[A, B])
        (self.home / "hooks.json").write_text(json.dumps(config))
        with subprocess.Popen([binary, "app-server", "--stdio"], cwd=self.home.parent, env=self.env,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, bufsize=0) as server:
            try:
                for msg in ({"method": "initialize", "id": 1, "params": {
                    "clientInfo": {"name": "gpt_ui_hooks_test", "version": "0.1.0"}}},
                    {"method": "initialized"}, {"method": "hooks/list", "id": 2, "params": {"cwds": []}}):
                    server.stdin.write((json.dumps(msg) + "\n").encode())
                deadline = time.monotonic() + 10
                with selectors.DefaultSelector() as selector:
                    selector.register(server.stdout, selectors.EVENT_READ)
                    while selector.select(max(0, deadline - time.monotonic())):
                        msg = json.loads(server.stdout.readline())
                        if msg.get("id") != 2:
                            continue
                        entry = msg["result"]["data"][0]
                        self.assertEqual(entry["errors"], [])
                        own = [h for h in entry["hooks"] if h["source"] == "user"]
                        self.assertEqual({h["eventName"] for h in own},
                                         {"preCompact", "postCompact", "sessionStart", "stop"})
                        self.assertTrue(all(h["trustStatus"] == "untrusted" for h in own))
                        return
                self.fail("No hooks/list response")
            finally:
                server.terminate()


if __name__ == "__main__":
    unittest.main()
