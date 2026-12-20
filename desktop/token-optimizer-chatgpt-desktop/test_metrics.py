"""Integration and unit tests. Every process reads a fresh synthetic CODEX_HOME."""
import hashlib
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
    def test_replacement_size_is_not_a_zero_fill_or_new_invocation(self):
        state = metrics.empty(A, "ok")
        payload = {"info":{"model_context_window":64000, "last_token_usage":{
            "input_tokens":0,"output_tokens":0,"total_tokens":5673}}}
        self.assertFalse(metrics.usage(payload, state))
        self.assertIsNone(state["contextTokens"])

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.home = self.root / "test home #1/profile/.codex"
        self.data = self.home / "token-optimizer"
        self.sessions = self.home / "sessions/2026/06/07"
        self.sessions.mkdir(parents=True)
        self.reader = metrics.Reader(self.home)
        self.env = {"HOME": str(self.home.parent), "CODEX_HOME": str(self.home)}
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

    def test_reasoning_is_only_the_cumulative_component(self):
        path = self.rollout(A, event())
        self.assertIsNone(self.snapshot()["reasoningOutputTokens"])
        usage = event()
        totals = usage["payload"]["info"]["total_token_usage"]
        totals["reasoning_output_tokens"] = 717
        append(path, usage, usage)
        snap = self.snapshot()
        self.assertEqual(snap["reasoningOutputTokens"], 717)
        self.assertEqual(snap["outputTokens"], 1000)
        self.assertEqual(snap["totalTokens"], 28000)
        self.assertEqual(snap["contextTokens"], 5000)
        for value in (0, -1, True, 717):
            totals["reasoning_output_tokens"] = value
            append(path, usage)
            self.assertEqual(self.snapshot()["reasoningOutputTokens"], metrics.count(value))
        append(path, row("thread_rolled_back"))
        self.assertIsNone(self.snapshot()["reasoningOutputTokens"])

    def test_quality_cli_uses_only_bound_rollout_and_never_writes(self):
        path = self.rollout(A, row("user_message", message=PRIVATE), event(), model="gpt-5.5")
        self.rollout(B, row("agent_message", message=PRIVATE), event(9000), model="gpt-5.5")
        save(self.data / f"quality-cache-{A}.json", resource_health=13)
        save(self.data / "live-fill.json", session_id=A, used_percentage=99,
             timestamp=int(time.time() * 1000))
        self.assertEqual(self.snapshot()["quality"]["score"], 13)

        def files():
            return {p: p.read_bytes() if p.is_file() else None for p in self.root.rglob("*")}

        def evaluate():
            before = files()
            env = dict(self.env, TOKEN_OPTIMIZER_RUNTIME="claude", TOKEN_OPTIMIZER_CONTEXT_SIZE="1",
                       TOKEN_OPTIMIZER_SNAPSHOT_DIR=str(self.data), CODEX_THREAD_ID=B)
            run = subprocess.run(self.command + ["--quality", A], env=env, capture_output=True,
                                 timeout=8, check=True)
            self.assertEqual(run.stderr, b"")
            self.assertNotIn(PRIVATE.encode(), run.stdout)
            self.assertNotIn(str(path).encode(), run.stdout)
            self.assertEqual(files(), before)
            return json.loads(run.stdout)["quality"]

        clean = evaluate()
        self.assertEqual(clean["score"], 100)
        self.assertEqual(clean["grade"], "S")
        # Same fill. A bloated tool output costs the entire 2/7 waste term.
        append(path, row("function_call_output", "response_item", output=PRIVATE * 300))
        score = evaluate()
        self.assertEqual(score["score"], 71.4)
        self.assertEqual(score["grade"], "B")
        self.assertEqual(set(score), {"score", "grade", "observedAtMs"})

    def test_quality_needs_a_complete_supported_sample_after_compaction(self):
        path = self.rollout(A, event())
        save(self.data / f"quality-cache-{A}.json", resource_health=97)

        def sample():
            return metrics.Reader(self.home, quality=True).snapshot(A, NOW)["quality"]

        self.assertIsNone(sample())
        append(path, row("user_message", message=PRIVATE))
        self.assertIsNone(sample())  # No explicit model.
        append(path, row(None, "turn_context", model="gpt-5.5"),
               row(None, "compacted", replacement_history=[{"role": "assistant", "content": PRIVATE}]),
               row("context_compacted"), row("user_message", message=PRIVATE))
        self.assertIsNone(sample())
        append(path, event())  # A repeated pre-compact usage is not new context.
        self.assertIsNone(sample())
        append(path, event(2000, total=31000))
        self.assertIsNotNone(sample())
        with patch.object(metrics, "score_rollout") as scorer:
            append(path, event(10001))
            self.assertIsNone(sample())
            append(path, row("token_count", info={"total_token_usage": {"input_tokens": 4000},
                                                  "model_context_window": 10000}))
            self.assertIsNone(sample())
            append(path, event(), row("thread_rolled_back"))
            self.assertIsNone(sample())
            scorer.assert_not_called()

    def test_quality_uses_only_explicit_astra_aliases_and_labels_proxies(self):
        counts = event(127000, total=280000)
        counts["payload"]["info"]["model_context_window"] = 200000
        path = self.rollout(A, row("user_message", message=PRIVATE))

        def score(model):
            append(path, row(None, "turn_context", model=model), counts)
            return metrics.Reader(self.home, quality=True).snapshot(A, NOW)["quality"]

        gpt55 = score("gpt-5.5")
        self.assertNotIn("curve", gpt55)
        self.assertEqual(gpt55["score"], 61.1)
        for model in ("gpt-6-astra", "gpt-6.1-astra", "gpt-6.12-astra-2026-12-20"):
            with self.subTest(model=model):
                self.assertEqual(score(model), {**gpt55, "curve": "astra-proxy"})
        self.assertEqual(score("gpt-5.6"), {**gpt55, "curve": "proxy"})
        for model in ("future-model", "gpt-6.1", "gpt-7-astra", "gpt-6-astraX", "other-gpt-6-astra"):
            with self.subTest(model=model):
                self.assertIsNone(score(model))

    def test_quality_rechecks_identity_and_limits_repeated_work(self):
        path = self.rollout(A, event(), model="gpt-5.5")
        reader = metrics.Reader(self.home, quality=True)
        result = {"score": 65, "grade": "C", "observedAtMs": NOW}
        with patch.object(metrics, "score_rollout", return_value=result) as scorer, \
                patch.object(metrics.time, "monotonic", return_value=1) as clock:
            self.assertEqual(reader.snapshot(A, NOW)["quality"], result)
            self.assertEqual(reader.snapshot(A, NOW)["quality"], result)
            append(path, event(7000))
            self.assertIsNone(reader.snapshot(A, NOW)["quality"])
            self.assertEqual(scorer.call_count, 1)
            clock.return_value += metrics.QUALITY_INTERVAL
            with path.open("ab") as f:
                f.write(b'{"type":')
            self.assertIsNone(reader.snapshot(A, NOW)["quality"])
            self.assertEqual(scorer.call_count, 1)
            with path.open("ab") as f:
                f.write(b'"event_msg","payload":{"type":"task_complete"}}\n')

            def rotate(*args):
                other = self.rollout(A, event(), filename=B)
                other.replace(path)
                return result

            scorer.side_effect = rotate
            self.assertEqual(reader.snapshot(A, NOW), metrics.empty(A, "unavailable"))
            self.assertEqual(scorer.call_count, 2)

    def test_quality_waits_for_usage_from_the_selected_model(self):
        path = self.rollout(A, row("user_message", message=PRIVATE), event(), model="gpt-5.5")
        append(path, row(None, "turn_context", model="gpt-6.3-astra"),
               row("token_count", rate_limits={"limit_id": "codex"}))
        reader = metrics.Reader(self.home, quality=True)
        switched = reader.snapshot(A, NOW)
        self.assertIsNone(switched["quality"])
        self.assertEqual(switched["totalTokens"], 28000)
        append(path, event(5000, total=34000))
        self.assertEqual(reader.snapshot(A, NOW)["quality"]["curve"], "astra-proxy")

    def test_quality_timeout_allows_retry_and_in_place_rewrite_invalidates_counts(self):
        path = self.rollout(A, event(), model="gpt-5.5")
        reader = metrics.Reader(self.home, quality=True)
        timeout = subprocess.TimeoutExpired("quality", 5)
        result = {"score": 65, "grade": "C", "observedAtMs": NOW}
        with patch.object(metrics, "score_rollout", side_effect=[timeout, result]), \
                patch.object(metrics.time, "monotonic", return_value=1) as clock:
            self.assertIsNone(reader.snapshot(A, NOW)["quality"])
            clock.return_value += metrics.QUALITY_INTERVAL
            self.assertEqual(reader.snapshot(A, NOW)["quality"], result)

        def rewrite(*args):
            path.write_bytes(b"")
            self.rollout(B, event(total=18000), filename=A, model="gpt-5.5")
            return result

        with patch.object(metrics, "score_rollout", side_effect=rewrite):
            reader = metrics.Reader(self.home, quality=True)
            self.assertEqual(reader.snapshot(A, NOW), metrics.empty(A, "unavailable"))

    def test_rebound_index_invalidates_entire_sample(self):
        original = self.rollout(A, event(), model="gpt-5.5")
        latest = self.rollout(A, event(total=18000), filename=B)
        conn = sqlite3.connect(self.home / "state_10.sqlite")
        self.addCleanup(conn.close)
        conn.execute("CREATE TABLE threads(id TEXT PRIMARY KEY, rollout_path TEXT)")
        conn.execute("INSERT INTO threads VALUES (?,?)", (A, str(original)))
        conn.commit()
        reader = metrics.Reader(self.home, quality=True)

        def rebind(*args):
            conn.execute("UPDATE threads SET rollout_path=? WHERE id=?", (str(latest), A))
            conn.commit()
            return {"score": 80, "grade": "A", "observedAtMs": NOW}

        with patch.object(metrics, "score_rollout", side_effect=rebind):
            self.assertEqual(reader.snapshot(A, NOW), metrics.empty(A, "unavailable"))
        self.assertEqual(reader.snapshot(A, NOW)["totalTokens"], 18000)

    def test_quality_opt_in_requires_test_profile(self):
        env = {"HOME": str(self.root), "CODEX_HOME": str(self.root / ".codex")}
        Path(env["CODEX_HOME"]).mkdir()
        out = subprocess.check_output(self.command + ["--quality", A], env=env, timeout=5)
        self.assertEqual(json.loads(out)["status"], "unavailable")
        run = subprocess.run([*self.command[:-1], str(HERE / "publish.py"), "--quality", A],
                             capture_output=True, timeout=5, env=env)
        self.assertNotEqual(run.returncode, 0)
        self.assertFalse(list(Path(env["CODEX_HOME"]).iterdir()))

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

    def test_checkpoint_stats_only_inspect_bound_metadata(self):
        path = self.rollout(A, event())
        cps = self.data / "checkpoints"
        unknown = {"checkpoints": None, "checkpointAtMs": None}
        empty = {"checkpoints": 0, "checkpointAtMs": None}
        self.assertEqual(metrics.checkpoint_stats(self.home, path, A), unknown)
        other = cps / f"{B}-20260607-080000-stop.md"
        save(other, text=PRIVATE)
        save(cps / f"{A}-unrelated-20260607-080000.md", text=PRIVATE)
        save(cps / f"{A}-20260607-080000.json", text=PRIVATE)
        (cps / f"{A}-20260607-080000-empty.md").touch()
        (cps / f"{A}-20260607-080000-link.md").symlink_to(other)
        (cps / f"{A}-20260607-080000-hardlink.md").hardlink_to(other)
        self.assertEqual(metrics.checkpoint_stats(self.home, path, A), empty)
        first = cps / f"{A}-20260607-080000.md"
        second = cps / f"{path.stem}-20260607-090000-u0123456789abcdef-progressive.md"
        save(first, text=PRIVATE)
        save(second, text=PRIVATE)
        os.utime(first, (EPOCH - 2, EPOCH - 2))
        os.utime(second, (EPOCH, EPOCH))
        with patch("builtins.open", side_effect=AssertionError), patch("io.open", side_effect=AssertionError):
            self.assertEqual(metrics.checkpoint_stats(self.home, path, A),
                             {"checkpoints": 2, "checkpointAtMs": NOW})
        save(cps / f"{B}-20260607-090000.md", text=PRIVATE)
        self.assertEqual(metrics.checkpoint_stats(self.home, path.with_name(B + ".jsonl"), A),
                         {"checkpoints": 1, "checkpointAtMs": NOW - 2000})
        cps.rename(self.data / "other")
        cps.symlink_to(self.data / "other", target_is_directory=True)
        self.assertEqual(metrics.checkpoint_stats(self.home, path, A), unknown)

    def test_optimizer_sources_are_bound_to_thread(self):
        path = self.rollout(A, event())
        report = self.data / f"quality-cache-{path.stem}.json"
        save(report, resource_health=39, topic=PRIVATE, resource_health_grade="F", session_file=path.name)
        save(self.data / f"quality-cache-{B}.json", resource_health=88)
        save(self.data / "checkpoints" / f"{B}-20260607-080000.md", text=PRIVATE)
        save(self.data / "checkpoints" / f"{A}-20260607-080000.md", text=PRIVATE)
        save(self.data / "checkpoints" / f"{path.stem}-20260607-090000-stop.md", text=PRIVATE)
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

    def test_saved_quality_keeps_proxy_label_and_checks_model_and_compactions(self):
        path = self.rollout(A, event(), model="gpt-6-astra")
        report = self.data / f"quality-cache-{path.stem}.json"

        def cached(model, curve, compactions=0):
            save(report, resource_health=80, resource_health_grade="A", model=model,
                 session_file=path.name, compactions=compactions,
                 breakdown={"context_fill_degradation": {"quality_curve": curve, "detail": PRIVATE}})
            return self.snapshot()["quality"]

        astra = "openai-gpt-5.5-proxy-for-astra (uncalibrated)"
        proxy = "openai-gpt-5.5-proxy (uncalibrated)"
        self.assertEqual(cached("gpt-6-astra", astra)["curve"], "astra-proxy")
        self.assertNotIn(PRIVATE, json.dumps(self.snapshot()))
        self.assertIsNone(cached("gpt-6-astra", "anthropic-default"))
        self.assertIsNone(cached("gpt-6-astra", []))
        self.assertIsNone(cached("gpt-5.6", proxy))
        append(path, row(None, "turn_context", model="gpt-5.6"), event())
        self.assertEqual(self.snapshot()["quality"]["curve"], "proxy")
        append(path, row(None, "compacted"))
        self.assertIsNone(self.snapshot()["quality"])
        self.assertEqual(cached("gpt-5.6", proxy, compactions=1)["score"], 80)

    def test_one_time_export_is_private_and_never_overwrites(self):
        self.rollout(A, row("user_message", message=PRIVATE), event(), model="gpt-6.3-astra")
        cmd = [*self.command[:-1], str(HERE / "publish.py"), "--once", "--quality", A]
        result = subprocess.run(cmd, env=self.env, check=True, capture_output=True, timeout=10)
        self.assertNotIn(A.encode(), result.stdout)
        path = self.home.parent / "Tokenstand.json"
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(path.stat().st_nlink, 1)
        original = path.read_text()
        self.assertNotIn(PRIVATE, original)
        self.assertEqual(json.loads(original)["quality"]["curve"], "astra-proxy")
        with self.assertRaises(FileExistsError):
            publish.export_once(self.home, self.snapshot())
        self.assertEqual(path.read_text(), original)
        path.unlink()
        path.symlink_to(self.root / "missing")
        with self.assertRaises(FileExistsError):
            publish.export_once(self.home, self.snapshot())
        self.assertFalse((self.root / "missing").exists())
        with self.assertRaises(ValueError):
            publish.export_once(self.home, self.snapshot(B))

    def startup_fixture(self):
        self.home.parent.parent.chmod(0o700)
        path = self.rollout(A, row("user_message", message=PRIVATE), event(), model="gpt-6.3-astra",
                            git={"branch": "old-branch"})
        sample = self.snapshot()
        sample["quality"] = {"score": 17, "grade": "F", "observedAtMs": NOW, "curve": "astra-proxy"}
        publish.export_once(self.home, sample)
        return path, self.home.parent / "Tokenstand.json"

    def test_startup_scores_only_the_bound_thread_without_importing_old_values(self):
        path, anchor = self.startup_fixture()
        digest = hashlib.sha256(anchor.read_bytes()).hexdigest()
        append(path, event(5000, total=34000))
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        with patch.object(metrics, "optimizer_data", side_effect=AssertionError):
            update = metrics.startup_quality(self.home, expected_anchor=digest)
        self.assertEqual(set(update), {"sessionId", "contextTokens", "contextWindow", "totalTokens", "quality",
                                       "startedAtMs", "toolCalls", "compactions", "checkpoints", "checkpointAtMs"})
        self.assertEqual((update["startedAtMs"], update["toolCalls"], update["compactions"],
                          update["checkpoints"], update["checkpointAtMs"]), (NOW - 10000, 0, 0, None, None))
        self.assertEqual((update["sessionId"], update["contextTokens"], update["contextWindow"],
                          update["totalTokens"]), (A, 6000, 10000, 34000))
        self.assertEqual(update["quality"], {"score": 100, "grade": "S", "curve": "astra-proxy",
                                             "observedAtMs": update["quality"]["observedAtMs"]})
        self.assertNotIn(PRIVATE, json.dumps(update))
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()})

    def test_startup_rejects_changed_anchor_before_any_rollout_search(self):
        _, anchor = self.startup_fixture()
        raw = anchor.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        with patch.object(metrics, "_startup_rollout", side_effect=AssertionError):
            anchor.write_bytes(raw.rstrip())
            self.assertIsNone(metrics.startup_quality(self.home, expected_anchor=digest))
            anchor.write_bytes(raw)
            self.assertIsNone(metrics.startup_quality(self.home, expected_anchor=""))
            anchor.chmod(0o644)
            self.assertIsNone(metrics.startup_quality(self.home))
            anchor.chmod(0o600)
            for record in (raw.replace(b'{', b'{"status":"ok",', 1), b"{}",
                           json.dumps({**json.loads(raw), "quality": None}).encode(), b"x" * 17000):
                anchor.write_bytes(record)
                self.assertIsNone(metrics.startup_quality(self.home))
            anchor.write_bytes(raw)
            target = anchor.with_suffix(".other")
            os.link(anchor, target)
            self.assertIsNone(metrics.startup_quality(self.home))
            anchor.unlink()
            anchor.symlink_to(target)
            self.assertIsNone(metrics.startup_quality(self.home))
            anchor.unlink()
            self.assertIsNone(metrics.startup_quality(self.home))

    def test_startup_rejects_other_rollouts_even_in_archive_before_open(self):
        path, anchor = self.startup_fixture()
        other = self.rollout(B, event())
        archive = self.home / "archived_sessions"
        archive.mkdir()
        with patch.object(metrics, "open_readonly", wraps=metrics.open_readonly) as opened:
            self.assertIsNone(metrics.startup_quality(self.home))
            other.rename(archive / other.name)
            self.assertIsNone(metrics.startup_quality(self.home))
            (archive / other.name).unlink()
            (archive / "alias").symlink_to(self.sessions)
            self.assertIsNone(metrics.startup_quality(self.home))
            (archive / "alias").unlink()
            path.rename(other)
            self.assertIsNone(metrics.startup_quality(self.home))
            self.assertTrue(all(call.args == (anchor,) for call in opened.call_args_list))

    def test_startup_requires_matching_indexes_and_never_repairs_missing_wal_files(self):
        path, _ = self.startup_fixture()
        database = self.home / "state_10.sqlite"
        conn = sqlite3.connect(database)
        try:
            conn.execute("CREATE TABLE threads(id TEXT PRIMARY KEY, rollout_path TEXT)")
            conn.execute("INSERT INTO threads VALUES (?,?)", (A, str(path)))
            conn.commit()
            self.assertEqual(metrics.startup_quality(self.home)["sessionId"], A)
            with patch.object(metrics.Cursor, "read", side_effect=AssertionError):
                conn.execute("INSERT INTO threads VALUES (?,?)", (B, str(path)))
                conn.commit()
                self.assertIsNone(metrics.startup_quality(self.home))
                conn.execute("DELETE FROM threads WHERE id=?", (B,))
                conn.execute("UPDATE threads SET rollout_path=?", (str(path.with_name(B + ".jsonl")),))
                conn.commit()
                self.assertIsNone(metrics.startup_quality(self.home))
                conn.execute("DELETE FROM threads")
                conn.commit()
                self.assertIsNone(metrics.startup_quality(self.home))
            conn.execute("INSERT INTO threads VALUES (?,?)", (A, str(path)))
            conn.commit()
            conn.execute("PRAGMA journal_mode=WAL").fetchall()
        finally:
            conn.close()
        original = database.read_bytes()
        with patch.object(metrics.codex_state, "_ro_connect", side_effect=AssertionError):
            self.assertIsNone(metrics.startup_quality(self.home))
        self.assertEqual(original, database.read_bytes())
        self.assertEqual(list(self.home.glob("state_*")), [database])

    def test_startup_rejects_foreign_header_incomplete_context_and_changed_profile(self):
        path, _ = self.startup_fixture()
        raw = path.read_bytes()
        with patch.object(metrics, "score_rollout", side_effect=AssertionError):
            path.write_bytes(raw.replace(A.encode(), B.encode()))
            self.assertIsNone(metrics.startup_quality(self.home))
            path.write_bytes(raw.replace(str(EPOCH - 10).encode(), str(EPOCH - 5).encode()))
            with patch.object(metrics, "usage", side_effect=AssertionError):
                self.assertIsNone(metrics.startup_quality(self.home))
            path.write_bytes(raw + b'{"payload":')
            self.assertIsNone(metrics.startup_quality(self.home))
            path.write_bytes(raw)
            append(path, row(None, "compacted"))
            self.assertIsNone(metrics.startup_quality(self.home))
        path.write_bytes(raw)

        def create_second_thread(*args):
            self.rollout(B, event())
            return {"score": 80, "grade": "A", "observedAtMs": NOW}

        with patch.object(metrics, "score_rollout", side_effect=create_second_thread) as scorer:
            self.assertIsNone(metrics.startup_quality(self.home))
            scorer.assert_called_once()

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

    def test_publisher_preserves_intervening_files_and_edits(self):
        self.rollout(A, event())
        path = self.home / "token-optimizer-ui" / (A + ".json")
        for change in ("create", "replace", "edit", "edit-before-stop"):
            with self.subTest(change=change):
                with publish.output(self.home, A) as send:
                    if change != "create":
                        send(self.snapshot())
                    destination = path.with_suffix(".other") if change == "replace" else path
                    save(destination, unrelated=PRIVATE)
                    if change == "replace":
                        destination.replace(path)
                    if change != "edit-before-stop":
                        with self.assertRaises((PermissionError, FileExistsError)):
                            send(self.snapshot())
                self.assertEqual(json.loads(path.read_bytes()), {"unrelated": PRIVATE})
                path.unlink()
                self.assertEqual(list(path.parent.iterdir()), [])

    def test_publish_quality_accepts_exact_legacy_export(self):
        self.rollout(A, row("user_message", message=PRIVATE), event(), model="gpt-5.5")
        folder = self.home / "token-optimizer-ui"
        folder.mkdir(mode=0o700)
        path = folder / (A + ".json")
        previous = metrics.empty(A, "ok")
        del previous["reasoningOutputTokens"]
        save(path, **previous)
        path.chmod(0o600)
        child = subprocess.Popen([*self.command[:-1], str(HERE / "publish.py"), "--quality", A],
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=self.env)
        try:
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline and child.poll() is None:
                data = json.loads(path.read_bytes())
                if data["quality"]:
                    self.assertEqual(data["quality"]["score"], 100)
                    self.assertIn("reasoningOutputTokens", data)
                    self.assertNotIn(PRIVATE, json.dumps(data))
                    break
                time.sleep(0.02)
            else:
                self.fail("No quality score published")
        finally:
            child.terminate()
            self.assertEqual(child.communicate(timeout=5), (b"", b""))
        self.assertEqual(child.returncode, 0)
        self.assertFalse(list(folder.iterdir()))
        self.assertFalse(self.data.exists())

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
