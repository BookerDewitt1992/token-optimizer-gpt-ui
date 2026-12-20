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


def unchanged(expected, current):
    return (os.path.samestat(expected, current)
            and expected.st_ctime_ns == current.st_ctime_ns
            and expected.st_size == current.st_size)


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
        initial = owned = None
        try:
            # A hard stop can leave our last snapshot behind. Never replace
            # an unrelated private file solely because its name matches.
            with suppress(FileNotFoundError):
                initial = path.lstat()
                private(initial, 0o600)
                previous, _ = metrics.read_object(path)
                fields = metrics.empty(sid, "ok").keys()
                if (previous.get("sessionId") != sid
                        or previous.keys() not in (fields, fields - {"reasoningOutputTokens"})):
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
                        # The lock coordinates publishers, but an editor or
                        # file manager can still take over the selected path.
                        expected = owned or initial
                        if expected is None:
                            os.link(temp.name, path)
                            os.unlink(temp.name)
                        else:
                            if not unchanged(expected, path.lstat()):
                                raise PermissionError
                            os.replace(temp.name, path)
                        owned = os.fstat(temp.fileno())
                    finally:
                        with suppress(FileNotFoundError):
                            os.unlink(temp.name)

            yield publish
        finally:
            with suppress(FileNotFoundError):
                if owned and unchanged(owned, path.lstat()):
                    path.unlink()
            with suppress(FileNotFoundError):
                if os.path.samestat(lock.lstat(), os.fstat(handle.fileno())):
                    lock.unlink()


def stop(signum, frame):
    raise KeyboardInterrupt


def export_once(home, result):
    """Offer one selected test measurement in the file picker's home folder."""
    if (home.parts[-2:] != ("profile", ".codex") or home.resolve(strict=True) != home
            or home.parent.stat().st_uid != os.getuid() or result["status"] not in ("ok", "partial")
            or not metrics.UUID.fullmatch(result["sessionId"])):
        raise ValueError
    with tempfile.NamedTemporaryFile(dir=home.parent) as temp:
        os.fchmod(temp.fileno(), 0o600)
        temp.write(json.dumps(result, allow_nan=False, separators=(",", ":")).encode() + b"\n")
        temp.flush()
        # Publish only if the name is still unused, including dangling links.
        os.link(temp.name, home.parent / "Tokenstand.json")


def main():
    flags = sys.argv[1:-1]
    if (len(sys.argv) < 2 or set(flags) - {"--quality", "--once"} or len(flags) != len(set(flags))
            or not metrics.UUID.fullmatch(sys.argv[-1])):
        sys.exit("publish.py [--once] [--quality] UUID")
    sid = sys.argv[-1]
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGHUP, stop)
    try:
        home = metrics.safe_home()
        reader = metrics.Reader(home, quality="--quality" in flags)
        if "--once" in flags:
            export_once(home, reader.snapshot(sid))
            print("Tokenstand.json im separaten Testprofil erstellt.")
            return
        with output(home, sid) as publish:
            for result in metrics.watch(reader, sid):
                publish(result)
    except KeyboardInterrupt:
        return
    except BlockingIOError:
        sys.exit("Für diesen Thread läuft bereits eine Veröffentlichung.")
    except FileExistsError:
        sys.exit("Zieldatei bereits vorhanden. Vorhandene Datei bleibt unverändert.")
    except (OSError, RuntimeError, ValueError):
        sys.exit("Privater Status konnte nicht sicher geschrieben werden.")


if __name__ == "__main__":
    main()
