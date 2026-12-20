"""Integration and unit tests. Every process reads a fresh synthetic CODEX_HOME."""
import io
import json
import os
import select
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import metrics
import publish

A = "12345678-1000-7000-8000-000000000001"
B = "12345678-1000-7000-8000-000000000002"
EPOCH = 1780000000
NOW = EPOCH * 1000
PRIVATE = "this-must-not-leak"


def row(kind, family="event_msg", **fields):
    return {"timestamp": EPOCH, "type": family, "payload": {"type": kind, **fields}}


def event(input_tokens=4000, output=1000, total=28000, **fields):
    return row("token_count", info={
        "total_token_usage": {"input_tokens": total - output, "output_tokens": output,
                              "total_tokens": total, "cached_input_tokens": 2400},
        "last_token_usage": {"input_tokens": input_tokens, "output_tokens": output,
                             "cached_input_tokens": 500, "reasoning_output_tokens": 100},
        "model_context_window": 10000,
    }, **fields)


def append(path, *rows):
    with path.open("ab") as f:
        for record in rows:
            f.write(json.dumps(record).encode() + b"\n")


def save(path, **values):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(values), encoding="utf-8")


class MetricsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.home = self.root / "test home #1"
        self.data = self.home / "token-optimizer"
        self.sessions = self.home / "sessions/2026/06/07"
        self.sessions.mkdir(parents=True)
        self.reader = metrics.Reader(self.home)
        self.env = {"HOME": str(self.root), "CODEX_HOME": str(self.home)}
        self.command = [sys.executable, "-I", "-B", str(HERE / "metrics.py")]

    def rollout(self, sid=A, *records, filename=None, **meta):
        path = self.sessions / f"rollout-2026-06-07T08-00-00-{filename or sid}.jsonl"
        append(path, {"type": "session_meta", "timestamp": EPOCH - 10,
                      "payload": {"id": sid, "base_instructions": PRIVATE, **meta}}, *records)
        return path

    def snapshot(self, sid=A):
        return self.reader.snapshot(sid, NOW)

    def test_isolation_and_incremental_append(self):
        first = self.rollout(A, event(), row("task_started"),
                             row("function_call", "response_item", arguments=PRIVATE),
                             git={"branch": "feature/ä-1", "repository_url": PRIVATE})
        self.rollout(B, event(total=95000), row("task_complete"), session_id=A)
        with patch.object(metrics.Cursor, "event", autospec=True, side_effect=metrics.Cursor.event) as seen:
            snap = self.snapshot()
            self.assertEqual(snap["status"], "ok")
            self.assertEqual(snap["startedAtMs"], NOW - 10000)
            self.assertEqual(snap["branch"], "feature/ä-1")
            self.assertTrue(snap["working"])
            self.assertEqual(snap["toolCalls"], 1)
            self.assertEqual(snap["compactions"], 0)
            self.assertEqual(snap["totalTokens"], 28000)
            self.assertEqual(snap["inputTokens"], 27000)
            self.assertEqual(snap["cachedInputTokens"], 2400)
            self.assertEqual(snap["contextPercent"], 50)
            self.assertEqual(snap["contextTokens"], 5000)
            self.assertIsNone(snap["cacheExpiresAtMs"])
            self.assertNotIn(PRIVATE, json.dumps(snap))
            self.assertEqual(self.snapshot(B)["totalTokens"], 95000)
            seen.reset_mock()
            self.assertEqual(self.snapshot(), snap)
            seen.assert_not_called()
            append(first, row("task_complete"))
            self.assertFalse(self.snapshot()["working"])
            self.assertEqual(seen.call_count, 1)
            self.assertFalse(self.snapshot(B)["working"])

    def test_no_guessing_or_arbitrary_paths(self):
        for sid in ("", "b", "ABCDEF012", "../" + A, A + "\n", None, [], {}, 123, True):
            self.assertEqual(self.snapshot(sid), metrics.empty(None, "invalid"))
        self.rollout(B, event())
        self.assertEqual(self.snapshot(), metrics.empty(A, "missing"))
        path = self.rollout(B, event(), filename=A)
        self.assertEqual(self.snapshot(), metrics.empty(A, "unavailable"))
        path.write_text("", encoding="utf-8")
        append(path, row("token_count"))
        self.assertEqual(self.snapshot(), metrics.empty(A, "unavailable"))
        path.unlink()
        self.rollout(A, event(), row("meta", "session_meta", id=B))
        self.assertEqual(self.snapshot(), metrics.empty(A, "unavailable"))

    def test_duplicate_archive_and_symlink(self):
        path = self.rollout(A, event())
        archive = self.home / "archived_sessions"
        archive.mkdir()
        copy = archive / path.name
        copy.write_bytes(path.read_bytes())
        self.assertEqual(self.snapshot(), metrics.empty(A, "ambiguous"))
        path.unlink()
        self.assertEqual(self.snapshot()["status"], "ok")
        outside = self.root / path.name
        copy.rename(outside)
        path.symlink_to(outside)
        self.assertEqual(self.snapshot()["status"], "missing")
        path.unlink()
        os.mkfifo(path)
        self.assertEqual(self.snapshot()["status"], "missing")

    def test_indexed_revert_and_conflicting_meta(self):
        self.rollout(A, event())
        active = self.rollout(A, event(total=19000), filename=B,
                              history_base={"thread_id": A, "end_ordinal_exclusive": 3})
        database = self.home / "state_10.sqlite"
        conn = sqlite3.connect(database)
        self.addCleanup(conn.close)
        conn.execute("CREATE TABLE threads(id TEXT PRIMARY KEY, rollout_path TEXT)")
        conn.execute("INSERT INTO threads VALUES (?,?)", (A, str(active)))
        conn.commit()
        original = database.read_bytes()
        snap = self.snapshot()
        self.assertEqual(snap["totalTokens"], 19000)
        self.assertEqual(snap["status"], "partial")
        self.assertIsNone(snap["toolCalls"])
        self.assertEqual(database.read_bytes(), original)
        active.write_text("", encoding="utf-8")
        self.rollout(B, event())
        self.assertEqual(self.snapshot(), metrics.empty(A, "unavailable"))
        conn.execute("UPDATE threads SET rollout_path=?", (str(self.root / active.name),))
        conn.commit()
        self.assertEqual(self.snapshot(), metrics.empty(A, "unavailable"))

    def test_rotation_truncation_and_streaming(self):
        path = self.rollout(A, event(), row("function_call", "response_item"))
        self.assertEqual(self.snapshot()["toolCalls"], 1)
        with path.open("ab") as f:
            f.write(json.dumps(event(total=50000)).encode())
        self.assertEqual(self.snapshot()["totalTokens"], 28000)
        with path.open("ab") as f:
            f.write(b"\n")
        self.assertEqual(self.snapshot()["totalTokens"], 50000)
        path.write_bytes(b"")
        self.rollout(A)
        self.assertIsNone(self.snapshot()["totalTokens"])
        self.assertEqual(self.snapshot()["toolCalls"], 0)
        new_file = self.rollout(A, event(total=10000), filename=B)
        new_file.replace(path)
        self.assertEqual(self.snapshot()["totalTokens"], 10000)
        # Truncate + regrow larger than the cached offset on the same inode.
        path.write_bytes(b"")
        self.rollout(A, event(total=23456), row("agent_message", message="x" * 100))
        self.assertEqual(self.snapshot()["totalTokens"], 23456)

    def test_compactions_and_context_recovery(self):
        path = self.rollout(A, event(), row(None, "compacted", replacement_history=[PRIVATE]))
        snap = self.snapshot()
        self.assertEqual(snap["compactions"], 1)
        self.assertIsNone(snap["contextTokens"])
        append(path, row("context_compacted"), row("context_compacted"))
        self.assertEqual(self.snapshot()["compactions"], 2)
        append(path, event())
        self.assertIsNone(self.snapshot()["contextTokens"])
        append(path, event(8000, 1000, 37000))
        self.assertEqual(self.snapshot()["contextPercent"], 90)
        self.assertIn("Kontext", self.snapshot()["recommendation"])

    def test_limits_match_by_duration_not_position(self):
        five = {"window_minutes": 300, "used_percent": 113.1, "resets_at": EPOCH + 25}
        week = {"window_minutes": 10080, "used_percent": 26, "resets_at": EPOCH + 250}
        path = self.rollout(A, event(rate_limits={"limit_id": "codex", "primary": week, "secondary": five,
                                                  "credits": PRIVATE}))
        snap = self.snapshot()
        self.assertEqual(snap["fiveHour"], {"percentUsed": 113.1, "observedAtMs": NOW,
                                            "resetsAtMs": NOW + 25000})
        self.assertEqual(snap["week"]["percentUsed"], 26)
        self.assertIn("Limit", snap["recommendation"])
        self.assertNotIn(PRIVATE, json.dumps(snap))
        append(path, row("token_count", info=None, rate_limits={"limit_id": "codex_other", "primary": five}))
        self.assertEqual(self.snapshot(), snap)
        self.assertIsNone(self.reader.snapshot(A, NOW + 25000)["fiveHour"])
        self.assertIsNotNone(self.reader.snapshot(A, NOW + 25000)["week"])
        append(path, row("token_count", rate_limits={"primary": {**five, "window_minutes": 15}}))
        self.assertIsNone(self.snapshot()["fiveHour"])
        self.assertIsNone(self.snapshot()["week"])

    def test_invalid_unsupported_missing_fields(self):
        path = self.rollout(A, row("token_count", info={"total_token_usage": {"total_tokens": 100}}),
                             git={"branch": "sk-" + "x" * 60})
        snap = self.snapshot()
        self.assertEqual(snap["totalTokens"], 100)
        self.assertIsNone(snap["contextTokens"])
        self.assertIsNone(snap["branch"])
        self.assertIsNone(snap["inputTokens"])
        self.assertIsNone(snap["quality"])
        self.assertIsNone(snap["checkpoints"])
        append(path, row("token_count", rate_limits={"primary": {"used_percent": float("nan"),
                                                                  "window_minutes": 300}},
                         info={"model_context_window": False, "last_token_usage": {"total_tokens": "1"},
                               "total_token_usage": {"total_tokens": -80, "input_tokens": True}}))
        snap = self.snapshot()
        self.assertIsNone(snap["totalTokens"])
        self.assertIsNone(snap["contextTokens"])
        self.assertIsNone(snap["contextWindow"])
        self.assertIsNone(snap["fiveHour"])
        json.dumps(snap, allow_nan=False)

    def test_malformed_and_oversized_records(self):
        path = self.rollout(A, event(), row("function_call", "response_item"))
        with path.open("ab") as f:
            f.write(b"{broken\n")
        append(path, row("message", "response_item", text="x" * 2000), event(total=10000))
        with patch.object(metrics, "MAX_LINE", 1000):
            snap = self.snapshot()
        self.assertEqual(snap["status"], "partial")
        self.assertEqual(snap["totalTokens"], 10000)
        self.assertIsNone(snap["toolCalls"])
        self.assertIsNone(snap["compactions"])

    def test_optimizer_sources_are_bound_to_thread(self):
        path = self.rollout(A, event())
        report = self.data / f"quality-cache-{path.stem}.json"
        save(report, resource_health=39, topic=PRIVATE, resource_health_grade="F", session_file=path.name)
        save(self.data / f"quality-cache-{B}.json", resource_health=88)
        save(self.data / "checkpoints" / f"{B}-wrong.md", text=PRIVATE)
        save(self.data / "checkpoints" / f"{A}-first.md", text=PRIVATE)
        save(self.data / "checkpoints" / f"{path.stem}-second.md", text=PRIVATE)
        status = self.home / "_backups/token-optimizer/status-bar"
        save(status / "global.json", session_tokens=500000)
        save(status / f"session-{B}.session", session_tokens=48888)
        snap = self.snapshot()
        self.assertEqual(snap["checkpoints"], 2)
        self.assertTrue(snap["checkpointAtMs"])
        self.assertEqual(snap["quality"]["score"], 39)
        self.assertEqual(snap["quality"]["grade"], "F")
        self.assertIsNone(snap["measuredSavings"])
        self.assertIsNone(snap["estimatedSavings"])
        self.assertNotIn(PRIVATE, json.dumps(snap))
        save(report, resource_health=100, measured=False)
        self.assertIsNone(self.snapshot()["quality"])
        save(report, score=100, session_file=B + ".jsonl")
        self.assertIsNone(self.snapshot()["quality"])
        saving = status / f"session-{A}.session"
        save(saving, session_tokens=725)
        os.utime(saving, (EPOCH, EPOCH))
        self.assertIsNone(self.snapshot()["measuredSavings"])
        self.assertEqual(self.snapshot()["estimatedSavings"], 725)
        self.assertIsNone(self.reader.snapshot(A, NOW + 300_001)["estimatedSavings"])

    def test_paired_compaction_report_only_until_rollout_changes(self):
        path = self.rollout(A, event(), row(None, "compacted"))
        report = self.data / "checkpoints" / f"desktop-compact-{A}.json"
        info = path.stat()
        save(report, session_id=A, identity=[info.st_dev, info.st_ino],
             after={"resource_health": 74.4, "grade": "B", "compactions": 1})
        self.assertEqual(self.snapshot()["quality"]["score"], 74.4)
        os.utime(path, (time.time() + 2, time.time() + 2))
        self.assertIsNone(self.snapshot()["quality"])

    def test_publisher_rejects_bad_permissions_symlinks_and_conflicting_writer(self):
        folder = self.home / "token-optimizer-ui"
        folder.mkdir()
        folder.chmod(0o755)
        with self.assertRaises(PermissionError), publish.output(self.home, A):
            pass
        folder.chmod(0o700)
        path = folder / (A + ".json")
        path.symlink_to(self.root / "other")
        with self.assertRaises(PermissionError), publish.output(self.home, A):
            pass
        self.assertTrue(path.is_symlink())
        path.unlink()
        save(path, unrelated=PRIVATE)
        path.chmod(0o600)
        with self.assertRaises(ValueError), publish.output(self.home, A):
            pass
        self.assertEqual(json.loads(path.read_bytes()), {"unrelated": PRIVATE})
        path.unlink()
        with publish.output(self.home, A) as send_a, publish.output(self.home, B) as send_b:
            with self.assertRaises(BlockingIOError), publish.output(self.home, A):
                pass
            with self.assertRaises(ValueError):
                send_a(self.snapshot(B))
            send_a(self.snapshot())
            send_b(self.snapshot(B))
            self.assertEqual(json.loads(path.read_bytes())["sessionId"], A)
            self.assertEqual(json.loads((folder / (B + ".json")).read_bytes())["sessionId"], B)
        self.assertEqual(list(folder.iterdir()), [])

    def test_publish_cli_private_atomic_and_removed_on_stop(self):
        rollout = self.rollout(A, event())
        folder = self.home / "token-optimizer-ui"
        path = folder / (A + ".json")
        child = subprocess.Popen([*self.command[:-1], str(HERE / "publish.py"), A], env=self.env,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            def receive(tokens):
                deadline = time.monotonic() + 4
                while time.monotonic() < deadline:
                    if path.exists():
                        data = path.read_bytes()
                        self.assertNotIn(PRIVATE.encode(), data)
                        if json.loads(data)["totalTokens"] == tokens:
                            return path.stat()
                    time.sleep(0.01)
                self.fail("Publisher did not update")

            first = receive(28000)
            self.assertEqual(folder.stat().st_mode & 0o777, 0o700)
            self.assertEqual(first.st_mode & 0o777, 0o600)
            append(rollout, event(total=29000))
            self.assertNotEqual(first.st_ino, receive(29000).st_ino)
            child.terminate()
            self.assertEqual(child.wait(timeout=3), 0)
            self.assertEqual(child.stderr.read(), b"")
            self.assertEqual(child.stdout.read(), b"")
            self.assertEqual(list(folder.iterdir()), [])
        finally:
            child.terminate()
            child.wait(timeout=3)
            child.stdout.close()
            child.stderr.close()

    def test_cli_stdio_and_invalid_home(self):
        self.rollout(A, event())
        self.rollout(B, event(total=55555))
        stdin = b"".join(json.dumps({"sessionId": sid}).encode() + b"\n" for sid in (A, B, A))
        stdin += b"broken\n{}\n" + b"x" * 2000 + b"\n"
        run = subprocess.run(self.command + ["--stdio"], input=stdin, env=self.env,
                             capture_output=True, check=True, timeout=5)
        self.assertFalse(run.stderr)
        self.assertNotIn(PRIVATE.encode(), run.stdout)
        self.assertEqual([json.loads(line)["totalTokens"] for line in run.stdout.splitlines()],
                         [28000, 55555, 28000, None, None, None])
        bad = {**self.env, "CODEX_HOME": str(self.root.parent)}
        out = subprocess.check_output(self.command + [A], env=bad, timeout=5)
        self.assertEqual(json.loads(out)["status"], "unavailable")
        self.assertEqual(list(metrics.requests(io.BytesIO(b'{"path":"file"}\n'))), [None])

    def test_watch_deduplicates_and_follows_changes(self):
        path = self.rollout(A, event())
        child = subprocess.Popen(self.command + ["--watch", A], env=self.env,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            def receive():
                self.assertTrue(select.select([child.stdout], [], [], 4)[0])
                return json.loads(child.stdout.readline())

            self.assertEqual(receive()["totalTokens"], 28000)
            append(path, event())
            self.assertFalse(select.select([child.stdout], [], [], 0.35)[0])
            append(path, event(total=75000))
            self.assertEqual(receive()["totalTokens"], 75000)
            path.unlink()
            self.assertEqual(receive()["status"], "missing")
            child.stdout.close()
            self.assertEqual(child.wait(timeout=3), 0)
            self.assertEqual(child.stderr.read(), b"")
        finally:
            child.terminate()
            child.wait(timeout=3)
            child.stdout.close()
            child.stderr.close()


if __name__ == "__main__":
    unittest.main()
