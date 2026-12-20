"""Only synthetic pinned chats and private, disposable profiles."""
import hashlib
import io
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import watch_quality as watcher
from test_metrics import A, B, EPOCH, NOW, PRIVATE, append, event, row


class QualityWatchTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name) / "token-optimizer-lab"
        watcher.install.validate_root(self.root, True)
        self.home = self.root / "profile/.codex"
        self.enterContext(patch.dict(os.environ, HOME=str(self.home.parent), CODEX_HOME=str(self.home)))
        self.path = self.home / "sessions" / f"rollout-2026-06-07T08-00-00-{A}.jsonl"
        self.path.parent.mkdir(parents=True)
        append(self.path, {"type": "session_meta", "timestamp": EPOCH - 10,
                           "payload": {"id": A, "model": "gpt-6.3-astra", "base_instructions": PRIVATE}},
               row("user_message", message=PRIVATE), event())
        sample = watcher.metrics.Reader(self.home).snapshot(A)
        sample["quality"] = {"score": 17, "grade": "F", "observedAtMs": NOW}
        watcher.publish.export_once(self.home, sample)
        self.anchor = self.home.parent / "Tokenstand.json"
        self.raw = self.anchor.read_bytes()
        self.pin = self.root / ".quality-anchor"
        self.pin.write_text(json.dumps(hashlib.sha256(self.raw).hexdigest()))
        self.pin.chmod(0o600)
        self.output = self.home.parent / "token-optimizer-ui" / (A + ".json")

    def test_quality_updates_only_after_change_and_throttle(self):
        job = watcher.QualityWatch(self.root)
        results = []
        job.refresh(results.append)
        first = results[0]
        self.assertEqual((first["status"], first["quality"]["score"], first["totalTokens"]), ("ok", 100, 28000))
        self.assertEqual(first["quality"]["curve"], "astra-proxy")
        self.assertNotIn(PRIVATE, json.dumps(first))
        self.assertIsNone(first["inputTokens"])
        self.assertGreaterEqual(first["quality"]["checkedAtMs"], first["quality"]["observedAtMs"])
        with patch.object(watcher.metrics, "startup_quality", side_effect=AssertionError):
            job.next_heartbeat = 0
            job.refresh(results.append)
            self.assertEqual(results[-1]["quality"]["observedAtMs"], first["quality"]["observedAtMs"])
            append(self.path, event(5000, total=34000))
            job.refresh(results.append)
            self.assertEqual(results[-1]["status"], "partial")
            self.assertIsNone(results[-1]["quality"])
            job.refresh(results.append)
            self.assertEqual(len(results), 3)
        job.next_score = 0
        job.refresh(results.append)
        self.assertEqual((results[-1]["contextTokens"], results[-1]["totalTokens"]), (6000, 34000))
        self.assertEqual(self.anchor.read_bytes(), self.raw)
        # Feed the actual samples through the renderer's comparison and
        # expiry checks, including the intermediate partial record.
        script = """
          import { readFileSync } from 'node:fs'
          import { Sessions } from './events.mjs'
          const records = JSON.parse(readFileSync(0,'utf8'))
          const sessions = new Sessions()
          const now = records.at(-1).quality.checkedAtMs
          const read = (file, at=now) => sessions.snapshot(file.sessionId, file, null, at).quality?.grade ?? null
          console.log(JSON.stringify([...records.map(f => read(f)), read(records.at(-1), now+30000)]))
        """
        check = subprocess.run(["node", "--input-type=module", "-e", script], cwd=Path(__file__).parent,
                               input=json.dumps(results), text=True, capture_output=True, check=True, timeout=5,
                               env={"HOME":str(self.home.parent), "CODEX_HOME":str(self.home), "PATH":"/usr/bin:/bin"})
        self.assertEqual(json.loads(check.stdout), ["S", "S", None, results[-1]["quality"]["grade"], None])

    def test_duplicate_or_replaced_rollout_stops_before_read(self):
        job = watcher.QualityWatch(self.root)
        other = self.home / "archived_sessions" / self.path.name.replace(A, B)
        other.parent.mkdir()
        append(other, row("user_message", message=PRIVATE))
        with patch.object(watcher.metrics, "startup_quality", side_effect=AssertionError):
            with self.assertRaises(ValueError):
                job.refresh(self.fail)
            other.replace(self.path)
            with self.assertRaises(ValueError):
                job.refresh(self.fail)

    def test_second_index_entry_stops_even_without_rollout_change(self):
        db = sqlite3.connect(self.home / "state_10.sqlite")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE threads(id TEXT PRIMARY KEY, rollout_path TEXT)")
        db.execute("INSERT INTO threads VALUES (?,?)", (A, str(self.path)))
        db.commit()
        job = watcher.QualityWatch(self.root)
        db.execute("INSERT INTO threads VALUES (?,?)", (B, str(self.path)))
        db.commit()
        with self.assertRaises(ValueError):
            job.refresh(self.fail)

    def test_anchor_or_pin_change_never_rebinds(self):
        with patch.object(watcher.metrics, "startup_quality", side_effect=AssertionError):
            job = watcher.QualityWatch(self.root)
            self.pin.chmod(0o644)
            with self.assertRaises(PermissionError):
                watcher.QualityWatch(self.root)
            with self.assertRaises(ValueError):
                job.refresh(self.fail)
            self.pin.chmod(0o600)
            job = watcher.QualityWatch(self.root)
            self.anchor.write_bytes(self.raw.rstrip())
            with self.assertRaises(ValueError):
                watcher.QualityWatch(self.root)
            with self.assertRaises(ValueError):
                job.refresh(self.fail)

    def test_changed_during_scoring_does_not_publish(self):
        job = watcher.QualityWatch(self.root)

        def append_during_read(*args, **kwargs):
            append(self.path, event(4500, total=30000))
            return {"sessionId": A, "quality": {"score": 99}}

        with patch.object(watcher.metrics, "startup_quality", side_effect=append_during_read):
            job.refresh(self.fail)

    def test_private_atomic_output_and_cleanup_on_ambiguity(self):
        def introduce_second(_):
            data = json.loads(self.output.read_bytes())
            self.assertEqual(data["sessionId"], A)
            self.assertIn("checkedAtMs", data["quality"])
            self.assertEqual(self.output.stat().st_mode & 0o777, 0o600)
            self.assertEqual(self.output.parent.stat().st_mode & 0o777, 0o700)
            append(self.path.with_name(B + ".jsonl"), row("user_message", message=PRIVATE))

        manifest = {"release": watcher.install.RELEASE, "mode": "preview"}
        clock = self.enterContext(patch.object(watcher, "time", wraps=watcher.time))
        clock.sleep.side_effect = introduce_second
        with (patch.object(watcher.install, "check_package"), patch.object(watcher.install, "check_engine"),
              patch.object(watcher.install, "verify_lab", return_value=manifest),
              patch("sys.stdout", new_callable=io.StringIO) as log, self.assertRaises(ValueError)):
            watcher.watch(self.root)
        self.assertNotIn(A, log.getvalue())
        self.assertEqual(list(self.output.parent.iterdir()), [])
        self.assertEqual(self.anchor.read_bytes(), self.raw)


if __name__ == "__main__":
    unittest.main()
