#!/usr/bin/env python3
"""Optional Codex compaction hooks for a separate ChatGPT test profile on Linux."""
from __future__ import annotations

import argparse
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import sys
import time
from uuid import UUID

SCRIPTS = Path(__file__).resolve().parents[2] / "skills/token-optimizer/scripts"
EVENTS = ("PreCompact", "PostCompact", "SessionStart", "Stop")
MAX_AGE = 600


def metrics_module():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import metrics
    return metrics


def thread_hash(sid):
    return hashlib.sha256(sid.encode("ascii")).hexdigest()


def configuration(home, script, restore, progressive=False, selected=()):
    """Render a reviewable config. Only the explicit opt-in adds model context."""
    hooks = {}
    filters = [f"--thread-hash={thread_hash(sid)}" for sid in selected]
    for event in EVENTS:
        if (event == "SessionStart" and not restore) or (event == "Stop" and not progressive):
            continue
        command = shlex.join([sys.executable, "-I", "-B", str(script),
                              "--home", str(home), "--event", event, *filters])
        group = {}
        if event != "Stop":
            group["matcher"] = "^compact$" if event == "SessionStart" else "^(auto|manual)$"
        group["hooks"] = [{"type": "command", "command": command, "timeout": 20}]
        hooks[event] = [group]
    return {"hooks": hooks}


def rollout(home, payload):
    """Require the path, filename and metadata to identify the same active rollout."""
    sid = payload["session_id"]
    path = Path(payload["transcript_path"])
    if (str(UUID(sid)) != sid or not path.is_relative_to(home / "sessions")
            or not re.fullmatch(r"rollout-\d{4}-\d\d-\d\dT[0-9:.-]+-" + sid + r"\.jsonl", path.name)
            or path.resolve(strict=True) != path or not path.is_file()
            or path.stat().st_nlink != 1 or path.stat().st_uid != os.getuid()):
        raise ValueError
    active = (home / "sessions").rglob(f"rollout-*-{sid}.jsonl")
    if next(active, None) != path or next(active, None) is not None:
        raise ValueError
    metrics = metrics_module()
    if next((home / "archived_sessions").rglob(f"rollout-*-{sid}.jsonl"), None):
        raise ValueError
    metrics.indexed_path(home, sid, expected=path)
    with metrics.open_readonly(path) as stream:
        first = json.loads(stream.readline(8 * 1024 * 1024), object_pairs_hook=metrics._unique_keys)
    if first["type"] != "session_meta" or first["payload"]["id"] != sid:
        raise ValueError
    return sid, path


def engine(home, sid):
    # This process is disposable. Ignore inherited plugin paths and inherited
    # interpreter/Git settings, while retaining the operator's redaction policy.
    patterns = os.environ.get("TOKEN_OPTIMIZER_REDACT_PATTERNS_FILE")
    os.environ.clear()
    os.environ.update(HOME=str(home.parent), CODEX_HOME=str(home), CODEX_THREAD_ID=sid,
                      TOKEN_OPTIMIZER_RUNTIME="codex", PATH="/usr/bin:/bin",
                      TOKEN_OPTIMIZER_SNAPSHOT_DIR=str(home / "_backups/token-optimizer"))
    if patterns:
        os.environ["TOKEN_OPTIMIZER_REDACT_PATTERNS_FILE"] = patterns
    os.umask(0o077)
    for p in (home / "token-optimizer/checkpoints", home / "_backups/token-optimizer"):
        if p.resolve() != p:
            raise ValueError
    config = home / "token-optimizer/config.json"
    if config.is_symlink() or (config.exists() and not json.loads(
            config.read_text(encoding="utf-8")).get("enterprise_consent_shown", False)):
        raise ValueError
    sys.path.insert(0, str(SCRIPTS))
    import measure
    if measure.RUNTIME_DIR != home or measure.CHECKPOINT_DIR != home / "token-optimizer/checkpoints":
        raise ValueError
    return measure


def sample(m, path, sid):
    # Validate the whole rollout before the engine can turn any of it into
    # recovery context. The first header alone cannot rule out a second ID.
    metrics = metrics_module()
    with metrics.open_readonly(path) as stream:
        info = os.fstat(stream.fileno())
        if info.st_size > m.codex_session.MAX_PARSE_FILE_BYTES:
            raise ValueError
        cursor = metrics.Cursor(path, sid, info)
        cursor.read(stream, info)
        values = cursor.values
        if cursor.offset != info.st_size or values["status"] != "ok":
            raise ValueError
    # Use the Codex parser directly. The generic post_compact=True cache path
    # bumps the Claude count even if the Codex boundary is already on disk.
    data = m._parse_jsonl_for_quality(path)
    if (not data or data["compactions"] != values["compactions"]
            or metrics._file_version(info) != metrics._file_version(path.lstat())):
        raise ValueError
    # The generic parser can substitute cumulative usage for missing last
    # usage. Keep the report's measured fields bound to the explicit sample.
    source = None
    context = data.get("context_tokens")
    quality = {}
    if (context and cursor.quality_usage and context == values["contextTokens"]
            and data.get("model_context_window") == values["contextWindow"]):
        source = "last_token_usage"
        if data["messages"]:
            quality = m.compute_quality_score(data, session_id=sid)
    elif (context and data["compactions"] and len(data["compaction_ratios"]) == data["compactions"]
          and context == data["compaction_ratios"][-1]["after_context_tokens"]):
        source = "replacement_estimate"
    return {
        "compactions": data["compactions"],
        "context_tokens": context if source else None,
        "context_source": source,
        "resource_health": quality.get("resource_health"),
        "grade": quality.get("grade"),
    }


def progressive(m, sid, path, turn):
    """Capture only the highest new measured band in this compaction cycle."""
    metrics = metrics_module()
    import recovery

    class StopCursor(metrics.Cursor):
        turn_id = None

        def event(self, row):
            # A delayed Stop must not use a previous turn's usage, or the
            # following turn's transcript. Require a matching ID on disk.
            payload = metrics.obj(row.get("payload"))
            kind = payload.get("type") if row.get("type") == "event_msg" else row.get("type")
            if kind in ("task_started", "turn_started", "turn_aborted"):
                self.turn_id = None if kind == "turn_aborted" else payload.get("turn_id")
                self.quality_usage = False
            elif kind in ("turn_context", "task_complete", "turn_complete"):
                if payload.get("turn_id") and payload["turn_id"] != self.turn_id:
                    self.turn_id = payload["turn_id"]
                    self.quality_usage = False
            super().event(row)

    report = m.CHECKPOINT_DIR / f"desktop-progress-{sid}.json"
    state = recovery.report(report)
    with metrics.open_readonly(path) as stream:
        info = os.fstat(stream.fileno())
        if info.st_size > m.codex_session.MAX_PARSE_FILE_BYTES:
            return
        cursor = StopCursor(path, sid, info)
        if state is not None:
            offset = state["offset"]
            if (state["session_id"] != sid or state["identity"] != list(cursor.identity)
                    or not 0 < offset <= info.st_size or state["band"] not in m._PROGRESSIVE_BANDS
                    or state["signature"] != metrics.signature(stream, offset).hex()):
                raise ValueError
            if offset == info.st_size:
                return
        cursor.read(stream, info)
        data = cursor.values
        if (cursor.offset != info.st_size or data["status"] != "ok"
                or not cursor.quality_usage or not data["contextTokens"]
                or cursor.turn_id != turn):
            return
        cycle = data["compactions"]
        if state is not None and cycle < state["compactions"]:
            raise ValueError
        last = state["band"] if state and state["compactions"] == cycle else 0
        fill = 100 * data["contextTokens"] / data["contextWindow"]
        band = max((b for b in m._PROGRESSIVE_BANDS if last < b <= fill), default=None)
        if not band or metrics._file_version(info) != metrics._file_version(path.lstat()):
            return
        # The generic progressive helper uses the filename stem as session
        # ID. Use the actual Codex UUID so all checkpoints share one history.
        cp = m.compact_capture(transcript_path=str(path), session_id=sid, cwd=os.getcwd(),
                               trigger=f"progressive-{band}", fill_pct=fill, backfill_tools=False)
        if not cp:
            return
        state = dict(session_id=sid, turn_id=turn, identity=cursor.identity, signature=cursor.digest.hex(),
                     compactions=cycle, band=band, **recovery.receipt(m, sid, path, info, cp))
        if not m._write_checkpoint_atomic(report, json.dumps(state)):
            raise OSError


def process(m, event, payload, sid, path):
    if event == "Stop":
        return progressive(m, sid, path, payload["turn_id"])
    metrics = metrics_module()
    import recovery
    report = m.CHECKPOINT_DIR / f"desktop-compact-{sid}.json"
    initial = path.lstat()
    identity = [initial.st_dev, initial.st_ino]
    state = recovery.report(report)
    if state is not None and (state["session_id"] != sid or state["identity"] != identity
                              or not 0 <= time.time() - state["created"] <= MAX_AGE):
        state = None
    trigger, turn = payload.get("trigger"), payload.get("turn_id")
    if event == "PreCompact":
        before = sample(m, path, sid)
        if (state and state["after"] is None and state["turn_id"] == turn
                and state["trigger"] == trigger and state["before"] == before
                and state.get("offset") == initial.st_size):
            recovery.verify(m, sid, path, state)
            return
        cp = m.compact_capture(transcript_path=str(path), session_id=sid, trigger=trigger,
                               cwd=os.getcwd(), backfill_tools=False)
        if not cp:
            raise ValueError
        state = dict(session_id=sid, trigger=trigger, turn_id=turn, created=time.time(),
                     before=before, after=None, identity=identity,
                     **recovery.receipt(m, sid, path, initial, cp))
    else:
        if not state:
            return
        if event == "PostCompact":
            if state["after"] or state["trigger"] != trigger or state["turn_id"] != turn:
                return
            after = sample(m, path, sid)
            count = after["compactions"] - state["before"]["compactions"]
            if count == 0:
                # The hook can precede the writer. Record receipt only, not a
                # fabricated measurement. SessionStart may confirm the pair.
                state["pending"] = True
            elif count == 1:
                state["after"] = after
                state.pop("pending", None)
            else:
                return
        else:
            if state.get("restored") or not (state["after"] or state.get("pending")):
                return
            after = sample(m, path, sid)
            if after["compactions"] != state["before"]["compactions"] + 1:
                return
            snapshot = recovery.verify(m, sid, path, state, restoring=True)
            safe = recovery.digest(m, snapshot)
            if state.pop("pending", False):
                state["after"] = after
            state["restored"] = True
    if metrics._file_version(initial) != metrics._file_version(path.lstat()):
        raise ValueError
    if not m._write_checkpoint_atomic(report, json.dumps(state, allow_nan=False)):
        raise OSError
    if event == "SessionStart":
        return {"hookSpecificOutput": {"hookEventName": event,
                "additionalContext": safe}}


def dispatch(args):
    home = args.home
    actual = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    if actual != home or not home.is_dir():
        raise ValueError
    data = sys.stdin.buffer.read(65537)
    if len(data) > 65536:
        raise ValueError
    payload = json.loads(data)
    if payload.get("hook_event_name") != args.event:
        raise ValueError
    # Apply the opt-in list to every hook, before inspecting any transcript.
    if args.thread_hash and thread_hash(payload["session_id"]) not in args.thread_hash:
        return
    if args.event == "SessionStart":
        if payload.get("source") != "compact":
            return
    elif not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", payload["turn_id"]):
        raise ValueError
    elif args.event == "Stop":
        if payload.get("stop_hook_active") is not False:
            return
    elif payload.get("trigger") not in ("manual", "auto"):
        raise ValueError
    sid, path = rollout(home, payload)
    m = engine(home, sid)
    root = m.CHECKPOINT_DIR
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    # Serialize concurrent duplicate deliveries for this session only.
    fd = os.open(root / f".desktop-{sid}.lock", os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w"):
        fcntl.flock(fd, fcntl.LOCK_EX)
        return process(m, args.event, payload, sid, path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", required=True, type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--print-config", action="store_true")
    mode.add_argument("--event", choices=EVENTS)
    parser.add_argument("--script", type=Path, default=Path(__file__).resolve())
    parser.add_argument("--with-restore", action="store_true")
    parser.add_argument("--with-progressive", action="store_true",
                        help="include local context-band checkpoints on Stop")
    parser.add_argument("--only-selected", action="store_true",
                        help="restrict exported hooks to the local thread IDs in a JSON array on stdin")
    parser.add_argument("--thread-hash", action="append", help=argparse.SUPPRESS)
    args = parser.parse_args()
    home = args.home
    if home.parts[-2:] != ("profile", ".codex") or home.resolve() != home:
        parser.error("--home requires a canonical absolute test path ending in profile/.codex")
    if args.print_config:
        if args.thread_hash or (args.only_selected and sys.stdin.isatty()):
            parser.error("--only-selected requires a JSON array on stdin")
        if not args.script.is_absolute() or args.script.name != "compact_hooks.py":
            parser.error("--script requires the absolute final path of compact_hooks.py")
        try:
            selected = metrics_module().selected_ids(sys.stdin.buffer) if args.only_selected else ()
        except ValueError:
            parser.error("Ungültige Chat-Auswahl")
        config = configuration(home, args.script, args.with_restore, args.with_progressive, selected)
        print(json.dumps(config, indent=2))
        return
    if args.only_selected:
        parser.error("--only-selected requires --print-config")
    try:
        # Never pass engine status messages, paths or exceptions to the model.
        with contextlib.redirect_stdout(None), contextlib.redirect_stderr(None):
            result = dispatch(args)
        if result:
            print(json.dumps(result))
    except Exception:
        print("Token Optimizer: Kompaktierungs-Hook übersprungen.", file=sys.stderr)
    if args.event == "Stop":
        print("{}")  # No decision, no additional context, no continuation.


if __name__ == "__main__":
    main()
