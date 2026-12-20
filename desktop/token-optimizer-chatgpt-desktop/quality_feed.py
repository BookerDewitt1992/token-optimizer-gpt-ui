"""One-way, per-run local data for explicitly authorized test chats."""
from contextlib import contextmanager
import hmac
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
import time

from metrics import selected_ids
import renderer_package as renderer
from watch_quality import QualityWatch, POLL_SECONDS


# The order also defines the numeric extension in quality-feed.mjs.
FACTS = ("startedAtMs", "toolCalls", "compactions", "checkpoints", "checkpointAtMs")
FAILURES = (OSError, ValueError, TypeError, KeyError, RuntimeError, sqlite3.Error)
START_DELAY = 4


class QualityFeed:
    def __init__(self, *samples, selected=()):
        if samples and selected:
            raise ValueError("Getrennte Chat-Auswahl erforderlich")
        self.selected_threads = selected
        self.ids = ([renderer.digest(sid.encode("ascii")) for sid in selected] if selected
                    else [renderer.quality_fields(sample)[0] for sample in samples])
        if not 1 <= len(self.ids) <= renderer.QUALITY_SLOTS or len(set(self.ids)) != len(self.ids):
            raise ValueError("Ungültige Chat-Auswahl")
        self.key = os.urandom(32)
        self.lock = threading.Lock()
        self.path = None
        self.records = [self.encode(None)] * len(self.ids)
        self.size = renderer.QUALITY_BYTES * len(self.ids)

    @classmethod
    def selected(cls, stream):
        # The host must open its own SQLite state before we can verify
        # the selected threads. No transcripts are read while building.
        return cls(selected=selected_ids(stream))

    def meta(self, sample):
        if sample is None:
            if not self.selected_threads:
                raise ValueError("Fehlende Startzuordnung")
        elif self.selected_threads or self.ids[0] != renderer.quality_fields(sample)[0]:
            raise ValueError("Abweichende Startzuordnung")
        value = ".".join([*self.ids, self.key.hex()])
        return f'<meta name="token-optimizer-feed" content="{value}">'.encode()

    def initialize(self, archive):
        # The launcher owns this transient directory. The app sees it via
        # its existing read-only /preview mount, never as a profile path.
        folder = Path(str(archive) + ".unpacked")
        folder.mkdir(mode=0o700)
        self.path = folder / renderer.QUALITY_DATA
        self.path.parent.mkdir(mode=0o700)
        return self.publish(None)

    def encode(self, fields):
        body = json.dumps(fields, allow_nan=False, separators=(",", ":")).encode("ascii")
        tag = hmac.digest(self.key, body, "sha256").hex().encode()
        record = (b'["' + tag + b'",' + body + b']').ljust(renderer.QUALITY_BYTES)
        if len(record) != renderer.QUALITY_BYTES:
            raise ValueError("Zu große Messung")
        return record

    def publish(self, sample, slot=0):
        fields = None
        if sample is not None:
            if renderer.digest(sample["sessionId"].encode("ascii")) != self.ids[slot]:
                raise ValueError("Fremde Messung")
            if sample["status"] == "ok":
                fields = renderer.quality_fields(sample)
                checked = sample["quality"]["checkedAtMs"]
                if type(checked) is not int or not fields[4] <= checked < 2**53:
                    raise ValueError("Ungültige Bestätigung")
                facts = [sample.get(key) for key in FACTS]
                if any(n is not None and (type(n) is not int or not 0 <= n < 2**53) for n in facts):
                    raise ValueError("Ungültige Sitzungsdaten")
                fields.extend([checked, *facts])
            elif sample["status"] != "partial":
                raise ValueError("Ungültiger Messstatus")
        # No raw session ID, file path, messages or host account data.
        record = self.encode(fields)
        with self.lock:
            self.records[slot] = record
            data = b"".join(self.records)
            with tempfile.NamedTemporaryFile(dir=self.path.parent, delete=False) as out:
                out.write(data)
            os.replace(out.name, self.path)
            return data

    @contextmanager
    def updating(self, root, *, fixture=None):
        stopped = threading.Event()

        def run(slot):
            def send(sample):
                self.publish(sample, slot)

            try:
                if fixture is not None:
                    # Only used in the network-free component test.
                    source = fixture[slot]
                    for score in ((86, 89) if slot == 0 else (73, 78)):
                        if stopped.wait(2):
                            return
                        send({**source, "status":"ok", "quality":{
                            **source["quality"], "score":score, "checkedAtMs":time.time_ns() // 1_000_000}})
                    return
                if stopped.wait(START_DELAY):
                    return
                if self.selected_threads:
                    from approved_threads import ApprovedWatch
                    job = ApprovedWatch(root, self.selected_threads[slot])
                else:
                    # This mode always retains the original anchor and
                    # uniqueness checks, even after a restart.
                    job = QualityWatch(root)
                if renderer.digest(job.sid.encode("ascii")) != self.ids[slot]:
                    raise ValueError
                while not stopped.is_set():
                    job.refresh(send)
                    stopped.wait(POLL_SECONDS)
            except FAILURES:
                send(None)
                print("Live-Bewertung für einen Chat beendet. Zuordnung und Quelle prüfen.", flush=True)

        workers = [threading.Thread(target=run, args=(i,), name="bound-chat-quality")
                   for i in range(len(self.ids))]
        try:
            for worker in workers:
                worker.start()
            yield
        finally:
            stopped.set()
            for worker in workers:
                if worker.ident is not None:
                    worker.join()
