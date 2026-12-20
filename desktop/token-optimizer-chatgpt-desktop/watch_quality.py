#!/usr/bin/env python3
"""Re-evaluate the single pinned lab chat while this optional process is running."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import install
import metrics
import publish

POLL_SECONDS = 2
HEARTBEAT_SECONDS = 10


def private_read(path, limit):
    with metrics.open_readonly(path) as stream:
        info = os.fstat(stream.fileno())
        publish.private(info, 0o600)
        raw = stream.read(limit + 1)
        if not 0 < info.st_size <= limit or len(raw) != info.st_size or not publish.unchanged(info, path.lstat()):
            raise ValueError
        return raw, info


class BoundWatch:
    """Maintain one verified binding. No rollover to a replacement chat or file."""
    def __init__(self, root, sid):
        self.home = root / "profile/.codex"
        self.dirs = {p: p.lstat() for p in (root, self.home.parent, self.home)}
        self.sid = sid
        if not isinstance(self.sid, str) or not metrics.UUID.fullmatch(self.sid):
            raise ValueError
        self.path, self.version = self.check()
        self.sample = None
        self.next_score = self.next_heartbeat = 0

    def check(self):
        for path, info in self.dirs.items():
            current = path.lstat()
            if not os.path.samestat(info, current) or current.st_uid != os.getuid() or path.resolve() != path:
                raise ValueError
        publish.private(self.home.parent.parent.lstat(), 0o700)
        return self.rollout()

    def refresh(self, send):
        path, version = self.check()
        # _file_version returns device, inode, ctime and size. Neither a
        # replacement nor a truncation is an append to this watched chat.
        if path != self.path or version[:2] != self.version[:2] or version[3] < self.version[3]:
            raise ValueError
        if version != self.version:
            self.version = version
            if self.sample:
                self.sample = None
                send(metrics.empty(self.sid, "partial"))
        now = time.monotonic()
        if not self.sample and now >= self.next_score:
            score = self.score()
            self.next_score = time.monotonic() + metrics.QUALITY_INTERVAL
            if self.check() != (path, version) or not score or score["sessionId"] != self.sid:
                return
            self.sample = score
            self.next_heartbeat = 0
        if self.sample and now >= self.next_heartbeat:
            # Keep the actual score time. checkedAtMs expires independently
            # in the renderer if the writer dies or its file handle goes stale.
            result = metrics.empty(self.sid, "ok")
            result.update(self.sample)
            # Checkpoints can change independently of the transcript.
            result.update(metrics.checkpoint_stats(self.home, path, self.sid))
            result["quality"] = dict(self.sample["quality"], checkedAtMs=time.time_ns() // 1_000_000)
            send(result)
            self.next_heartbeat = time.monotonic() + HEARTBEAT_SECONDS


class QualityWatch(BoundWatch):
    def __init__(self, root):
        self.pin = root / ".quality-anchor"
        self.anchor = root / "profile/Tokenstand.json"
        pin, self.pin_info = private_read(self.pin, 128)
        self.expected = json.loads(pin)
        raw, self.anchor_info = private_read(self.anchor, 16384)
        if hashlib.sha256(raw).hexdigest() != self.expected:
            raise ValueError
        # The ID only selects the output filename and the metadata to watch.
        # startup_quality validates the full anchor and transcript before use.
        sid = metrics.obj(json.loads(raw, object_pairs_hook=metrics._unique_keys)).get("sessionId")
        super().__init__(root, sid)

    def rollout(self):
        if (not publish.unchanged(self.pin_info, self.pin.lstat())
                or not publish.unchanged(self.anchor_info, self.anchor.lstat())):
            raise ValueError
        # Check names and every existing state index, including while idle.
        # A second chat invalidates this watch before any new transcript read.
        return metrics._startup_rollout(self.home, self.sid)

    def score(self):
        return metrics.startup_quality(self.home, expected_anchor=self.expected)


def watch(root):
    marker = install.validate_root(root, False)
    with marker.open("rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
        install.check_package()
        manifest = install.verify_lab(root)
        install.check_engine(root / "image")
        if manifest["mode"] != "preview" or manifest["release"] != install.RELEASE:
            raise ValueError
        job = QualityWatch(root)
        # Separate from both Tokenstand.json and publish.py's .codex directory.
        with publish.output(job.home.parent, job.sid) as send:
            job.refresh(send)
            if not job.sample:
                raise ValueError
            print("Bewertung aktiv. Im Testprofil die JSON-Datei unter token-optimizer-ui wählen. "
                  "Strg+C beendet die Messung.", flush=True)
            while True:
                time.sleep(POLL_SECONDS)
                job.refresh(send)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    signal.signal(signal.SIGTERM, publish.stop)
    signal.signal(signal.SIGHUP, publish.stop)
    try:
        watch(args.root)
    except KeyboardInterrupt:
        pass
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, sqlite3.Error, subprocess.SubprocessError):
        sys.exit("Bewertung gestoppt. Testkopie, Dateizugriff und eindeutige Bindung prüfen.")
