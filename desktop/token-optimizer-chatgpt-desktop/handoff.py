#!/usr/bin/env python3
"""Build a private, reviewable handoff for one local Codex test thread."""
from __future__ import annotations

import argparse
import contextlib
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import time
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compact_hooks
import metrics
import recovery


def source(home, sid):
    if (str(UUID(sid)) != sid or home.parts[-2:] != ("profile", ".codex")
            or home != home.resolve(strict=True)):
        raise ValueError
    for folder in (home.parent, home, home / "sessions"):
        info = folder.lstat()
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & 0o022):
            raise ValueError
    # Even two rollouts with the same UUID are ambiguous. Never pick by mtime.
    paths = (home / "sessions").rglob(f"rollout-*-{sid}.jsonl")
    path = next(paths, None)
    if path is None or next(paths, None) is not None:
        raise ValueError
    compact_hooks.rollout(home, {"session_id": sid, "transcript_path": path})
    return path


def read_source(m, path, sid, initial):
    if initial.st_size > m.codex_session.MAX_PARSE_FILE_BYTES:
        raise ValueError
    with metrics.open_readonly(path) as stream:
        limit = m.codex_session.MAX_JSONL_LINE_CHARS
        cursor = metrics.Cursor(path, sid, initial)
        header_seen = False
        while raw := stream.readline(limit + 1):
            if len(raw) > limit or not raw.endswith(b"\n"):
                raise ValueError
            row = json.loads(raw, object_pairs_hook=metrics._unique_keys)
            if row["type"] == "session_meta":
                if header_seen:
                    raise ValueError
                header_seen = True
            if row["type"] == "event_msg" and row.get("payload", {}).get("type") in (
                    "user_message", "task_started", "turn_started"):
                cursor.values["totalTokens"] = None
            cursor.event(row)
        if not header_seen or cursor.values["status"] != "ok":
            raise ValueError
        return cursor.values


def live_snapshot(m, path):
    # The same fields as the fork's v2 sidecar, all in memory. Do not mix in
    # cached direction, a previous checkpoint or session_log on a fresh read.
    state = m._extract_session_state(path, tail_lines=500)
    return {
        "active_task": state["current_step"]["last_user"],
        "continuation": state["current_step"]["last_assistant"],
        "modified_files": [{"path": p} for p, _, _ in state["active_files"]],
        "error_context": [{"error": e, "fix": f} for e, f in state["error_context"]],
        **{k: state[k] for k in ("decisions", "open_questions", "recent_reads", "task_state")},
    }


def prepare(home, sid, *, from_checkpoint=False, budget=recovery.MAX_LENGTH):
    if not recovery.MIN_LENGTH <= budget <= recovery.MAX_LENGTH:
        raise ValueError
    path = source(home, sid)
    initial = path.stat()
    os.chdir(home)
    m = compact_hooks.engine(home, sid)
    values = read_source(m, path, sid, initial)
    if from_checkpoint:
        snapshot, stamp = recovery.latest(m, sid, path, values["compactions"])
    else:
        snapshot, stamp = live_snapshot(m, path), initial.st_mtime_ns // 1_000_000
    text = recovery.digest(m, snapshot, budget)
    now = time.time_ns() // 1_000_000
    if type(stamp) is not int or not 0 < stamp <= now:
        raise ValueError
    result = {"sessionId": sid, "createdAtMs": now, "text": text,
              "source": "checkpoint" if from_checkpoint else "rollout", "sourceAtMs": stamp}
    if values["contextTokens"] and values["totalTokens"]:
        result["totalTokens"] = values["totalTokens"]
    target = home.parent / f"handoff-{sid}.json"
    try:
        info = target.lstat()
    except FileNotFoundError:
        pass
    else:
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1
                or stat.S_IMODE(info.st_mode) != 0o600):
            raise ValueError
    with tempfile.NamedTemporaryFile(dir=home.parent, prefix=".handoff-", delete=False) as tmp:
        try:
            os.fchmod(tmp.fileno(), 0o600)
            tmp.write(json.dumps(result, ensure_ascii=False).encode("utf-8"))
            tmp.flush()
            latest = source(home, sid).stat()
            if metrics._file_version(initial) != metrics._file_version(latest):
                raise ValueError
            os.replace(tmp.name, target)
        finally:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(tmp.name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", required=True, type=Path)
    parser.add_argument("--from-checkpoint", action="store_true",
                        help="Use the last matching, verified desktop checkpoint, never a fallback")
    parser.add_argument("--budget", type=int, default=recovery.MAX_LENGTH,
                        help="Maximum UTF-16 length including the data header (512–4000)")
    parser.add_argument("session_id")
    args = parser.parse_args()
    try:
        with contextlib.redirect_stdout(None), contextlib.redirect_stderr(None):
            prepare(args.home, args.session_id, from_checkpoint=args.from_checkpoint, budget=args.budget)
    except Exception:
        sys.exit("Keine Übergabe erstellt. Testprofil und eindeutigen, vollständigen Rollout prüfen.")
    print("Übergabe im Testprofil gespeichert. Vor dem Senden den Inhalt prüfen.")


if __name__ == "__main__":
    main()
