"""Synthetic, explicitly selected threads. No running desktop or real account."""
import io
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import install
import metrics
import quality_feed
from approved_threads import ApprovedWatch
from test_metrics import A, B, EPOCH, NOW, PRIVATE, append, event, row


class ApprovedWatchTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name) / "token-optimizer-lab"
        install.validate_root(self.root, True)
        self.home = self.root / "profile/.codex"
        self.enterContext(patch.dict(os.environ, HOME=str(self.home.parent), CODEX_HOME=str(self.home)))
        folder = self.home / "sessions/2026/06/07"
        folder.mkdir(parents=True)
        self.a, self.b = [folder / f"rollout-2026-06-07T08-00-00-{sid}.jsonl" for sid in (A, B)]
        for path, sid, usage in ((self.a, A, event()), (self.b, B, event(8000, total=92000))):
            append(path, {"type": "session_meta", "timestamp": EPOCH - 10,
                          "payload": {"id": sid, "model": "gpt-6.3-astra", "base_instructions": PRIVATE}},
                   row("user_message", message=PRIVATE), usage)
        append(self.a, row("function_call", "response_item", arguments=PRIVATE))
        self.db = self.index("state_10.sqlite")

    def index(self, name):
        db = sqlite3.connect(self.home / name)
        self.addCleanup(db.close)
        db.execute("CREATE TABLE threads(id TEXT, rollout_path TEXT)")
        db.executemany("INSERT INTO threads VALUES (?,?)", [(A, str(self.a)), (B, str(self.b))])
        db.commit()
        return db

    def test_select_only_one_and_recheck_checkpoint_without_rereading_content(self):
        with (patch.object(metrics, "open_readonly", wraps=metrics.open_readonly) as opened,
              patch.object(metrics, "optimizer_data", side_effect=AssertionError)):
            job = ApprovedWatch(self.root, A)
            updates = []
            job.refresh(updates.append)
            sample = job.sample
            self.assertEqual((sample["sessionId"], sample["totalTokens"], sample["toolCalls"],
                              sample["compactions"], sample["startedAtMs"]), (A, 28000, 1, 0, NOW - 10000))
            self.assertIsNone(sample["checkpoints"])
            self.assertNotIn(PRIVATE, json.dumps(sample))
            self.assertNotIn(B, json.dumps(sample))
            self.assertNotIn("branch", sample)
            directory = self.home / "token-optimizer/checkpoints"
            directory.mkdir(parents=True)
            for sid in (A, B):
                (directory / f"{sid}-20260607-080000.md").write_text(PRIVATE)
            job.next_heartbeat = 0
            with patch.object(metrics, "score_rollout", side_effect=AssertionError):
                job.refresh(updates.append)
            result = updates[-1]
            self.assertEqual(result["checkpoints"], 1)
            self.assertGreater(result["checkpointAtMs"], 0)
            self.assertGreaterEqual(result["quality"]["checkedAtMs"], sample["quality"]["observedAtMs"])
            self.assertNotIn(PRIVATE, json.dumps(result))
            self.assertEqual([call.args[0] for call in opened.call_args_list
                              if call.args[0].suffix in (".jsonl", ".md")], [self.a])

    def test_two_selections_update_independently(self):
        first, second = [ApprovedWatch(self.root, sid) for sid in (A, B)]
        updates = []
        first.refresh(updates.append)
        second.refresh(updates.append)
        old_a, old_b = first.sample, second.sample
        self.assertNotEqual(old_a["totalTokens"], old_b["totalTokens"])
        append(self.a, event(5000, total=33000))
        updates.clear()
        first.refresh(updates.append)
        self.assertEqual(updates, [metrics.empty(A, "partial")])
        second.next_heartbeat = 0
        second.refresh(updates.append)
        self.assertEqual((updates[-1]["sessionId"], updates[-1]["toolCalls"], updates[-1]["totalTokens"]),
                         (B, 0, 92000))
        first.next_score = 0
        first.refresh(updates.append)
        self.assertEqual((updates[-1]["sessionId"], updates[-1]["status"], updates[-1]["totalTokens"]),
                         (A, "ok", 33000))
        self.assertEqual(second.sample, old_b)

    def test_selected_feed_concurrent_real_scores_and_independent_withdrawal(self):
        source = io.BytesIO(json.dumps([A, B]).encode())
        feed = quality_feed.QualityFeed.selected(source)
        feed.initialize(self.root / "preview.asar")

        def wait_for(expected):
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                data = feed.path.read_bytes()
                size = quality_feed.renderer.QUALITY_BYTES
                fields = [json.loads(data[start:start + size])[1] for start in (0, size)]
                if [bool(slot) for slot in fields] == expected:
                    for private in (PRIVATE, A, B):
                        self.assertNotIn(private.encode(), data)
                    return fields
                time.sleep(0.05)
            self.fail("Auswahl wurde nicht aktualisiert")

        with (patch.object(quality_feed, "START_DELAY", 0), patch.object(quality_feed, "POLL_SECONDS", 0.1),
              patch("sys.stdout", new_callable=io.StringIO), feed.updating(self.root)):
            a, b = wait_for([True, True])
            self.assertEqual((a[3], b[3]), (28000, 92000))
            self.assertEqual((a[10], b[10]), (1, 0))
            duplicate = self.home / "archived_sessions" / self.a.name
            duplicate.parent.mkdir()
            duplicate.write_bytes(self.a.read_bytes())
            self.assertEqual(wait_for([False, True]), [None, b])

    def test_no_fallback_to_unindexed_or_ambiguous_chat(self):
        with patch.object(metrics, "bound_quality", side_effect=AssertionError):
            for key in ("", A + "\n", None, "../" + A, 3, B.replace("2", "7")):
                with self.assertRaises(ValueError):
                    ApprovedWatch(self.root, key)
            for sql, args in (
                    ("UPDATE threads SET rollout_path=? WHERE id=?", (str(self.b), A)),
                    ("UPDATE threads SET rollout_path=? WHERE id=?", (str(self.a), B)),
                    ("INSERT INTO threads VALUES (?,?)", (A, str(self.a))),
                    ("DELETE FROM threads WHERE id=?", (A,))):
                self.db.execute(sql, args)
                self.db.commit()
                with self.assertRaises(ValueError):
                    ApprovedWatch(self.root, A)
                self.db.execute("DELETE FROM threads")
                self.db.executemany("INSERT INTO threads VALUES (?,?)", [(A, str(self.a)), (B, str(self.b))])
                self.db.commit()
            self.db.close()
            (self.home / "state_10.sqlite").unlink()
            with self.assertRaises(ValueError):
                ApprovedWatch(self.root, A)

    def test_older_conflicting_index_and_archive_duplicate_disable_only_selection(self):
        first, second = [ApprovedWatch(self.root, sid) for sid in (A, B)]
        old = self.index("state_9.sqlite")
        old.execute("UPDATE threads SET rollout_path='missing' WHERE id=?", (A,))
        old.commit()
        with self.assertRaises(ValueError):
            first.refresh(self.fail)
        old.close()
        (self.home / "state_9.sqlite").unlink()
        duplicate = self.home / "archived_sessions" / self.a.name
        duplicate.parent.mkdir()
        duplicate.write_bytes(self.a.read_bytes())
        with self.assertRaises(ValueError):
            ApprovedWatch(self.root, A)
        updates = []
        second.refresh(updates.append)
        self.assertEqual(updates[0]["sessionId"], B)

    def test_reject_foreign_duplicate_inherited_or_undated_header_before_processing_usage(self):
        raw = self.a.read_bytes()
        with (patch.object(metrics, "usage", side_effect=AssertionError),
              patch.object(metrics, "score_rollout", side_effect=AssertionError)):
            for invalid in (raw.replace(A.encode(), B.encode()),
                            raw.replace(b'"id":', b'"id":"wrong","id":'),
                            raw.replace(b'"id":', b'"history_base":{},"id":'),
                            raw.replace(str(EPOCH - 10).encode(), b"null")):
                self.a.write_bytes(invalid)
                with self.assertRaises(ValueError):
                    ApprovedWatch(self.root, A).refresh(self.fail)

    def test_replacement_symlink_and_in_place_rebinding_never_rescore(self):
        job = ApprovedWatch(self.root, A)
        job.refresh(lambda _: None)
        raw = self.a.read_bytes()
        self.a.write_bytes(raw.replace(str(EPOCH - 10).encode(), str(EPOCH - 3).encode()) + b"\n")
        job.next_score = 0
        updates = []
        with patch.object(metrics, "score_rollout", side_effect=AssertionError):
            with self.assertRaises(ValueError):
                job.refresh(updates.append)
            self.assertEqual(updates, [metrics.empty(A, "partial")])
            replacement = self.a.with_suffix(".new")
            replacement.write_bytes(raw)
            replacement.replace(self.a)
            with self.assertRaises(ValueError):
                job.refresh(self.fail)
            self.a.unlink()
            self.a.symlink_to(self.b)
            with self.assertRaises(ValueError):
                ApprovedWatch(self.root, A)

    def test_recheck_binding_during_score(self):
        job = ApprovedWatch(self.root, A)

        def reassign(*_):
            self.db.execute("UPDATE threads SET rollout_path=? WHERE id=?", (str(self.a), B))
            self.db.commit()
            return {"score": 98, "grade": "S", "observedAtMs": NOW}

        with patch.object(metrics, "score_rollout", side_effect=reassign), self.assertRaises(ValueError):
            job.refresh(self.fail)
        self.assertIsNone(job.sample)


if __name__ == "__main__":
    unittest.main()
