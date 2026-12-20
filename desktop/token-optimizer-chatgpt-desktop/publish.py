#!/usr/bin/env python3
"""Publish one private snapshot for explicit selection in the desktop app."""
from __future__ import annotations

import fcntl
import json
import os
import signal
import stat
import sys
import tempfile
from contextlib import contextmanager, suppress
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import metrics


def private(info, mode):
    if (info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != mode
            or (mode == 0o600 and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1))):
        raise PermissionError


@contextmanager
def output(home, sid):
    if not metrics.UUID.fullmatch(sid):
        raise ValueError
    folder = home / "token-optimizer-ui"
    folder.mkdir(mode=0o700, exist_ok=True)
    private(folder.lstat(), 0o700)
    if not folder.is_dir() or folder.resolve() != folder:
        raise PermissionError

    # A lock per UUID allows parallel threads without competing publishers.
    path = folder / (sid + ".json")
    lock = folder / ("." + sid + ".lock")
    flags = os.O_RDWR | os.O_CREAT | os.O_NONBLOCK | os.O_NOFOLLOW
    with os.fdopen(os.open(lock, flags, 0o600), "rb") as handle:
        private(os.fstat(handle.fileno()), 0o600)
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        owned = None
        try:
            # A hard stop can leave our last snapshot behind. Never replace
            # an unrelated private file solely because its name matches.
            with suppress(FileNotFoundError):
                private(path.lstat(), 0o600)
                previous, _ = metrics.read_object(path)
                if previous.get("sessionId") != sid or previous.keys() != metrics.empty(sid, "ok").keys():
                    raise ValueError

            def publish(result):
                nonlocal owned
                if result.get("sessionId") != sid:
                    raise ValueError
                with tempfile.NamedTemporaryFile(dir=folder, prefix="." + sid, delete=False) as temp:
                    try:
                        os.fchmod(temp.fileno(), 0o600)
                        temp.write(json.dumps(result, allow_nan=False, separators=(",", ":")).encode() + b"\n")
                        temp.flush()
                        owned = os.fstat(temp.fileno())
                        os.replace(temp.name, path)
                    finally:
                        with suppress(FileNotFoundError):
                            os.unlink(temp.name)

            yield publish
        finally:
            with suppress(FileNotFoundError):
                if owned and os.path.samestat(path.lstat(), owned):
                    path.unlink()
            with suppress(FileNotFoundError):
                if os.path.samestat(lock.lstat(), os.fstat(handle.fileno())):
                    lock.unlink()


def stop(signum, frame):
    raise KeyboardInterrupt


def main():
    if len(sys.argv) != 2 or not metrics.UUID.fullmatch(sys.argv[1]):
        sys.exit("publish.py UUID")
    sid = sys.argv[1]
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGHUP, stop)
    try:
        home = metrics.safe_home()
        with output(home, sid) as publish:
            for result in metrics.watch(metrics.Reader(home), sid):
                publish(result)
    except KeyboardInterrupt:
        return
    except BlockingIOError:
        sys.exit("Für diesen Thread läuft bereits eine Veröffentlichung.")
    except (OSError, RuntimeError, ValueError):
        sys.exit("Privater Status konnte nicht sicher geschrieben werden.")


if __name__ == "__main__":
    main()
