"""One-way, per-run local data for an explicitly authorized test chat."""
from contextlib import contextmanager
import hmac
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
import time

import renderer_package as renderer
from watch_quality import QualityWatch, POLL_SECONDS


class QualityFeed:
    def __init__(self, sample):
        self.identity = renderer.quality_fields(sample)[0]
        self.key = os.urandom(32)
        self.path = None

    def meta(self, sample):
        if self.identity != renderer.quality_fields(sample)[0]:
            raise ValueError("Abweichende Startzuordnung")
        return (f'<meta name="token-optimizer-feed" content="{self.identity}.{self.key.hex()}">').encode()

    def initialize(self, archive):
        # The launcher owns this transient directory. The app sees it via
        # its existing read-only /preview mount, never as a profile path.
        folder = Path(str(archive) + ".unpacked")
        folder.mkdir(mode=0o700)
        self.path = folder / renderer.QUALITY_DATA
        self.path.parent.mkdir(mode=0o700)
        return self.publish(None)

    def publish(self, sample):
        fields = None
        if sample is not None:
            if renderer.digest(sample["sessionId"].encode("ascii")) != self.identity:
                raise ValueError("Fremde Messung")
            if sample["status"] == "ok":
                fields = renderer.quality_fields(sample)
                checked = sample["quality"]["checkedAtMs"]
                if type(checked) is not int or not fields[4] <= checked < 2**53:
                    raise ValueError("Ungültige Bestätigung")
                fields.append(checked)
            elif sample["status"] != "partial":
                raise ValueError("Ungültiger Messstatus")
        # No raw session ID, file path, messages or host account data.
        body = json.dumps(fields, allow_nan=False, separators=(",", ":")).encode("ascii")
        tag = hmac.digest(self.key, body, "sha256").hex().encode()
        record = (b'["' + tag + b'",' + body + b']').ljust(renderer.QUALITY_BYTES)
        if len(record) != renderer.QUALITY_BYTES:
            raise ValueError("Zu große Messung")
        with tempfile.NamedTemporaryFile(dir=self.path.parent, delete=False) as out:
            out.write(record)
        os.replace(out.name, self.path)
        return record

    @contextmanager
    def updating(self, root, *, fixture=None):
        stopped = threading.Event()

        def run():
            try:
                if fixture is not None:
                    # Only used in the network-free component test.
                    for score in (86, 89):
                        if stopped.wait(2):
                            return
                        self.publish({**fixture, "status":"ok", "quality":{
                            **fixture["quality"], "score":score, "checkedAtMs":time.time_ns() // 1_000_000}})
                    return
                # A freshly launched app may still be opening its state
                # index. Never change identity or read another transcript.
                if stopped.wait(4):
                    return
                job = QualityWatch(root)
                if renderer.digest(job.sid.encode("ascii")) != self.identity:
                    raise ValueError
                while not stopped.is_set():
                    job.refresh(self.publish)
                    stopped.wait(POLL_SECONDS)
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, sqlite3.Error):
                self.publish(None)
                print("Live-Bewertung beendet. Zuordnung und Quelle prüfen.", flush=True)

        worker = threading.Thread(target=run, name="bound-chat-quality")
        worker.start()
        try:
            yield
        finally:
            stopped.set()
            worker.join()
