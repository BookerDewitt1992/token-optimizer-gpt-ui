#!/usr/bin/env python3
"""Read-only, thread-bound snapshots for ChatGPT Desktop on Linux.

Run with python3 -I -B. The renderer never chooses a path or a command.
Only the values built in this module may leave the process.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import select
import sqlite3
import stat
import subprocess
import sys
import time
from collections import OrderedDict
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE / "scripts"
if not SCRIPTS.is_dir():
    SCRIPTS = HERE.parents[1] / "skills/token-optimizer/scripts"
sys.path.insert(0, str(SCRIPTS))
import codex_session as codex
import codex_state
from credential_patterns import PATTERNS_ONLY

UUID = re.compile(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")
ROLLOUT = re.compile(rf"(?:rollout-\d{{4}}-\d\d-\d\dT[0-9:.-]+-)?({UUID.pattern})\.jsonl")
# Keep measure._CHECKPOINT_NAME_RE's exact session boundary without importing
# the engine (and its profile configuration) just to list local metadata.
CHECKPOINT = re.compile(r"(.+)-[0-9]{8}-[0-9]{6}(?:-[^.]+)?\.md")
ASTRA = re.compile(r"gpt-6(?:\.[0-9]+)?-astra(?:-[a-z0-9]+)*", re.IGNORECASE | re.ASCII)
FIELDS = (
    "contextTokens contextWindow contextPercent totalTokens inputTokens outputTokens "
    "cachedInputTokens reasoningOutputTokens quality fiveHour week branch startedAtMs lastEventAtMs working "
    "toolCalls compactions checkpoints checkpointAtMs measuredSavings estimatedSavings "
    "recommendation cacheExpiresAtMs"
).split()
MAX_LINE = 16 * 1024 * 1024
MAX_SLOTS = 16
QUALITY_INTERVAL = 10
SELECTION_LIMIT = 4


def selected_ids(stream):
    # One explicit list per launch, never inferred from the state index,
    # persisted in profile settings, or included in process arguments.
    raw = stream.read(1025)
    try:
        ids = json.loads(raw) if len(raw) <= 1024 else None
    except (ValueError, RecursionError):
        ids = None
    if (not isinstance(ids, list) or not 1 <= len(ids) <= SELECTION_LIMIT
            or not all(isinstance(s, str) and UUID.fullmatch(s) for s in ids)
            or len(set(ids)) != len(ids)):
        raise ValueError("Eine bis vier verschiedene lokale Thread-IDs als JSON-Liste erwartet")
    return ids


def empty(sid, status):
    return {"sessionId": sid, "status": status, **dict.fromkeys(FIELDS)}


def obj(value):
    return value if isinstance(value, dict) else {}


def number(value, maximum=2**53 - 1):
    return type(value) in (int, float) and 0 <= value <= maximum


def count(value):
    return value if type(value) is int and number(value) else None


def timestamp(value):
    try:
        dt = codex._parse_ts(value)
        if dt and dt.tzinfo and 0 < dt.timestamp() < 253402300800:
            return int(dt.timestamp() * 1000)
    except (ValueError, OverflowError, OSError):
        pass
    return None


def branch_name(meta):
    name = obj(meta.get("git")).get("branch")
    if (isinstance(name, str) and re.fullmatch(r"[\w][\w./-]{0,95}", name)
            and not any(pattern.search(name) for pattern in PATTERNS_ONLY)):
        return name
    return None


def safe_home():
    # An invalid override must not silently select a different profile.
    base = Path.home().resolve()
    path = Path(os.environ.get("CODEX_HOME") or base / ".codex").expanduser()
    if not path.is_relative_to(base) or path == base or path != path.resolve():
        raise ValueError
    return path


def regular(path):
    if path != path.resolve():
        return False
    info = path.lstat()
    return stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == os.getuid()


def open_readonly(path):
    if not regular(path):
        raise ValueError
    stream = open(path, "rb", opener=lambda name, flags: os.open(name, flags | os.O_NOFOLLOW | os.O_NONBLOCK))
    info = os.fstat(stream.fileno())
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.getuid():
        stream.close()
        raise ValueError
    return stream


def indexed_path(home, sid, *, expected=None, sole=False):
    # A reverted thread can have a new rollout UUID. Only the exact DB
    # mapping plus matching session_meta.id can establish that binding.
    entries = home.iterdir() if expected is not None else home.glob("state_*.sqlite")
    versions = [(int(p.stem[6:]), p) for p in entries
                if re.fullmatch(r"state_[0-9]+\.sqlite", p.name)]
    for _, db in sorted(versions, reverse=True):
        with open_readonly(db) as f:
            wal = f.read(20)[18:20] == b"\x02\x02"
        # mode=ro can create missing WAL sidecars in a writable directory.
        for suffix in ("-wal", "-shm", "-journal"):
            side = Path(str(db) + suffix)
            if side.is_symlink() or (side.exists() and not regular(side)):
                raise ValueError
            if wal and suffix != "-journal" and not side.exists():
                raise ValueError
        with codex_state._ro_connect(db) as conn:
            conn.execute("PRAGMA trusted_schema = OFF")
            if "rollout_path" not in codex_state._table_columns(conn, "threads"):
                if expected is not None:
                    raise ValueError
                continue
            rows = conn.execute("SELECT rollout_path FROM threads WHERE id=? LIMIT 2", (sid,)).fetchall()
            if expected is not None:
                # Check every index without fetching any other IDs or paths.
                # The single-chat mode excludes *all* other threads. Explicit
                # selection permits other threads, but never a shared rollout.
                if len(rows) != 1 or rows[0][0] != str(expected):
                    raise ValueError
                conflict = ("SELECT 1 FROM threads WHERE id IS NOT ? LIMIT 1" if sole else
                            "SELECT 1 FROM threads WHERE id IS NOT ? AND rollout_path=? LIMIT 1")
                if conn.execute(conflict, (sid,) if sole else (sid, str(expected))).fetchone():
                    raise ValueError
                continue
        if rows:
            if len(rows) != 1 or not isinstance(rows[0][0], str):
                raise ValueError
            path = Path(rows[0][0])
            if not ROLLOUT.fullmatch(path.name) or not any(
                path.is_relative_to(home / root) for root in ("sessions", "archived_sessions")
            ) or path.resolve() != path:
                raise ValueError
            return path
    return expected if versions else None


def locate(home, sid):
    indexed = indexed_path(home, sid)
    if indexed is not None:
        return indexed, "ok"
    # No "latest" fallback, no reads of unrelated transcripts. Require a
    # unique exact filename and check the raw thread ID again in the header.
    match = None
    for folder in ("sessions", "archived_sessions"):
        root = home / folder
        if root.is_symlink():
            continue
        for path in root.rglob(f"*{sid}.jsonl"):
            name = ROLLOUT.fullmatch(path.name)
            if name and name[1] == sid and regular(path):
                if match is not None:
                    return None, "ambiguous"
                match = path
    return match, "ok" if match else "missing"


def read_object(path):
    try:
        with open_readonly(path) as f:
            data = f.read(1024 * 1024 + 1)
            if len(data) <= 1024 * 1024:
                return obj(json.loads(data)), int(os.fstat(f.fileno()).st_mtime * 1000)
    except (OSError, ValueError, RecursionError):
        pass
    return {}, None


def proxy_label(curve):
    if isinstance(curve, str) and curve.startswith("openai-") and "proxy" in curve:
        return "astra-proxy" if "for-astra" in curve else "proxy"


def checkpoint_stats(home, path, sid):
    """Count only this thread's retained checkpoints, never open their contents."""
    unknown = {"checkpoints": None, "checkpointAtMs": None}
    directory = home / "token-optimizer/checkpoints"
    rollout = ROLLOUT.fullmatch(path.name)
    if not isinstance(sid, str) or not UUID.fullmatch(sid) or not rollout:
        return unknown
    # A reverted rollout may have its own UUID. Never borrow that UUID's data.
    stems = (sid, path.stem) if rollout[1] == sid else (sid,)
    total, latest = 0, None
    try:
        if directory.resolve() != directory or directory.lstat().st_uid != os.getuid():
            return unknown
        with os.scandir(directory) as entries:
            for entry in entries:
                match = CHECKPOINT.fullmatch(entry.name)
                if not match or match[1] not in stems:
                    continue
                info = entry.stat(follow_symlinks=False)
                if (stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid()
                        and info.st_nlink == 1 and info.st_size):
                    total += 1
                    latest = max(latest or 0, info.st_mtime_ns // 1_000_000)
    except (OSError, RuntimeError):
        return unknown
    return {"checkpoints": total, "checkpointAtMs": latest or None}


def optimizer_data(home, path, result, now, *, use_saved_quality=True, model=None):
    sid = result["sessionId"]
    directory = home / "token-optimizer"
    # The Codex quality writer uses the rollout stem. Some hooks use the ID.
    for stem in dict.fromkeys((path.stem, sid)) if use_saved_quality else ():
        cache, mtime = read_object(directory / f"quality-cache-{stem}.json")
        degradation = obj(obj(cache.get("breakdown")).get("context_fill_degradation"))
        curve = degradation.get("quality_curve")
        cached_model = cache.get("model") or degradation.get("model")
        if (cache.get("session_file", path.name) != path.name
                or cache.get("session_id", sid) not in (sid, path.stem)
                or (result["compactions"] is not None and "compactions" in cache
                    and count(cache["compactions"]) != result["compactions"])
                or (model and cached_model and model != cached_model)
                or (curve is not None and not (isinstance(curve, str) and curve.startswith("openai-")))
                or cache.get("measured") is False or cache.get("base_source") == "assumed-empty"):
            continue
        health = number(cache.get("resource_health"), 100)
        score = cache.get("resource_health") if health else cache.get("score")
        if number(score, 100):
            grade = cache.get("resource_health_grade") if health else None
            grade = grade or cache.get("grade")
            result["quality"] = {
                "score": score, "grade": grade if grade in ("S", "A", "B", "C", "D", "F") else None,
                "observedAtMs": timestamp(cache.get("timestamp")) or mtime,
            }
            if label := proxy_label(curve):
                result["quality"]["curve"] = label
            break
    result.update(checkpoint_stats(home, path, sid))
    checkpoints = directory / "checkpoints"
    try:
        if use_saved_quality and result["checkpoints"] is not None:
            report, mtime = read_object(checkpoints / f"desktop-compact-{sid}.json")
            post = obj(report.get("after"))
            info = path.stat()
            score, grade = post.get("resource_health"), post.get("grade")
            latest = (result.get("quality") or {}).get("observedAtMs") or 0
            if (report.get("session_id") == sid and mtime and mtime > latest
                    and info.st_mtime_ns // 1_000_000 <= mtime
                    and report.get("identity") == [info.st_dev, info.st_ino]
                    and result["compactions"] and post.get("compactions") == result["compactions"]
                    and number(score, 100)):
                result["quality"] = {
                    "score": score, "grade": grade if grade in ("S", "A", "B", "C", "D", "F") else None,
                    "observedAtMs": mtime,
                }
    except OSError:
        pass
    # Never substitute global.json's session figure, or run the dashboard
    # refresher (which may write/migrate the SQLite database). Even a real
    # compression event may estimate its token delta from characters.
    savings = home / "_backups/token-optimizer/status-bar" / f"session-{sid}.session"
    cache, mtime = read_object(savings)
    if mtime is not None and 0 <= now - mtime <= 300_000:
        result["estimatedSavings"] = count(cache.get("session_tokens"))


def limits(payload, result, observed):
    block = codex._extract_rate_limits(payload)
    if not block or block.get("limit_id") not in (None, "codex"):
        return
    result.update(fiveHour=None, week=None)
    for position in ("primary", "secondary"):
        window = obj(block.get(position))
        minutes = count(window.get("window_minutes"))
        key = {300: "fiveHour", 10080: "week"}.get(minutes)
        used = window.get("used_percent")
        if key and number(used):
            result[key] = {"percentUsed": used, "observedAtMs": observed,
                           "resetsAtMs": timestamp(count(window.get("resets_at")))}


def usage(payload, result):
    info = obj(payload.get("info"))
    if not info:
        return  # Rate-limit-only event.
    # Upstream allows last <-> total fallback. For a live meter this could
    # mislabel a lifetime total as the size of one request or vice versa.
    raw = obj(info.get("total_token_usage"))
    if raw:
        total = codex._token_usage(payload)
        for key, name in (("inputTokens", "input_tokens"), ("outputTokens", "output_tokens"),
                          ("reasoningOutputTokens", "reasoning_output_tokens"),
                          ("cachedInputTokens", "cached_input_tokens"), ("totalTokens", "total_tokens")):
            result[key] = total[name] if count(raw.get(name)) is not None else None
    window = count(info.get("model_context_window"))
    if "model_context_window" in info:
        result["contextWindow"] = window or None
    latest = obj(info.get("last_token_usage"))
    context = None
    if all(count(latest.get(k)) is not None for k in ("input_tokens", "output_tokens")):
        turn = codex._token_usage(payload, cumulative=False)
        context = count(turn["input_tokens"] + turn["output_tokens"])
    result["contextTokens"] = context if context is not None else count(latest.get("total_tokens"))
    if context == 0 and count(latest.get("total_tokens")):
        # A compacted replacement can carry an estimated total with
        # explicit zero input and output. There is no fresh measurement.
        result["contextTokens"] = None
    # A total alone can drive the meter. The Codex quality parser specifically
    # needs input + output and can otherwise fall back to cumulative counters.
    return bool(context and window and context <= window and latest["input_tokens"]
                and count(latest.get("total_tokens", context)) == context)


def quality_worker():
    """Score only the regular file inherited on stdin, with an unusable HOME."""
    with redirect_stdout(None), redirect_stderr(None):
        data = codex.parse_jsonl_for_quality("/proc/self/fd/0")
        if (not data or data["model"] == codex._DEFAULT_MODEL
                or not any(role in ("user", "assistant") and length
                           for _, role, length, _ in data["messages"])):
            return
        import measure
        # Upstream explicitly handles gpt-6-astra. Its substring lookup misses
        # versioned names and also accepts malformed ones such as ...-astraX.
        astra = ASTRA.fullmatch(data["model"])
        if astra:
            data["model"] = "gpt-6-astra"
        elif "astra" in data["model"].lower():
            return
        curve = measure._quality_curve_for_model(data["model"])[0]
        if not curve.startswith("openai-"):
            return
        # No session_id means no trends DB lookup for compaction recovery.
        score = measure.compute_quality_score(data)
        if (not score["measured"] or score["base_source"] != "transcript-tokens"
                or score["fill_denominator"] != data["model_context_window"]):
            return
        sample = dict(score=score["resource_health"], grade=score["resource_health_grade"],
                      contextTokens=data["context_tokens"], contextWindow=data["model_context_window"],
                      compactions=data["compactions"])
        if label := proxy_label(curve):
            sample["curve"] = label
    emit(sample)


def score_rollout(stream, values, now):
    # measure resolves paths at import, reads live-fill.json if present and can
    # discover a different thread's window. Give it no usable home and pin the
    # window instead. /proc reopens the verified inode at offset zero on Linux.
    run = subprocess.run(
        [sys.executable, "-I", "-B", "-c",
         "import sys; sys.path.insert(0,sys.argv[1]); import metrics; metrics.quality_worker()", str(HERE)],
        stdin=stream, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd="/", timeout=5,
        env={"HOME": "/dev/null", "TOKEN_OPTIMIZER_RUNTIME": "codex",
             "TOKEN_OPTIMIZER_CONTEXT_SIZE": str(values["contextWindow"])})
    if run.returncode or not run.stdout:
        return None
    sample = obj(json.loads(run.stdout))
    if (number(sample.get("score"), 100) and sample.get("grade") in ("S", "A", "B", "C", "D", "F")
            and all(sample.get(k) == values[k] for k in ("contextTokens", "contextWindow", "compactions"))):
        result = {"score": sample["score"], "grade": sample["grade"], "observedAtMs": now}
        if sample.get("curve") in ("astra-proxy", "proxy"):
            result["curve"] = sample["curve"]
        return result


def signature(stream, offset):
    """Check both ends of a parsed prefix without retaining transcript bytes."""
    size = min(offset, 4096)
    return hashlib.blake2s(os.pread(stream.fileno(), size, 0)
                           + os.pread(stream.fileno(), size, offset - size)).digest()


class Cursor:
    def __init__(self, path, sid, info):
        self.path = path
        self.identity = (info.st_dev, info.st_ino)
        self.offset = 0
        self.previous_compacted = False
        self.before_compact = None
        self.model = None
        self.quality_usage = False
        self.quality_version = self.quality_value = None
        self.values = empty(sid, "ok")
        self.values.update(toolCalls=0, compactions=0)

    def valid(self, path, stream, info):
        return (path == self.path and (info.st_dev, info.st_ino) == self.identity
                and (info.st_size > self.size or (info.st_size, info.st_ctime_ns) == (self.size, self.ctime))
                and self.digest == signature(stream, self.offset))

    def gap(self):
        # Omitted events can include a reset or a turn boundary.
        self.values.update(status="partial", contextTokens=None, contextWindow=None, working=None,
                           fiveHour=None, week=None, inputTokens=None, outputTokens=None,
                           cachedInputTokens=None, reasoningOutputTokens=None, totalTokens=None)
        self.previous_compacted = False

    def event(self, row):
        r = self.values
        family = row.get("type")
        payload = codex._payload(row)
        kind = payload.get("type")
        ts = timestamp(row.get("timestamp"))
        model = codex._extract_model(payload)
        if model and model != self.model:
            # The quality parser uses the last model in the file. Do not
            # apply its curve to the previous model's token report.
            self.model = model if len(model) <= 128 else None
            self.quality_usage = False
        if family == "session_meta":
            if payload.get("id") != r["sessionId"]:
                raise ValueError
            r["startedAtMs"] = r["startedAtMs"] or timestamp(payload.get("timestamp")) or ts
            r["branch"] = r["branch"] or branch_name(payload)
            if any(payload.get(k) is not None for k in
                   ("history_base", "forked_from_id", "subagent_history_start_ordinal")):
                self.gap()
        if ts:
            r["lastEventAtMs"] = max(ts, r["lastEventAtMs"] or 0)
        if family == "compacted" or (family == "event_msg" and kind == "context_compacted"):
            if family == "compacted" or not self.previous_compacted:
                r["compactions"] += 1
            if r["contextTokens"] is not None:
                self.before_compact = (r["totalTokens"], r["contextTokens"])
            r["contextTokens"] = None
            self.quality_usage = False
        elif family == "response_item" and kind in ("function_call", "custom_tool_call"):
            r["toolCalls"] += 1
        elif family == "event_msg":
            if kind == "token_count":
                limits(payload, r, ts)
                eligible = usage(payload, r)
                if eligible is not None:
                    self.quality_usage = eligible
                # Codex may repeat the last usage when only limits changed.
                if self.before_compact == (r["totalTokens"], r["contextTokens"]):
                    r["contextTokens"] = None
                elif r["contextTokens"] is not None:
                    self.before_compact = None
            elif kind in ("task_started", "turn_started"):
                r["working"] = True
                if "model_context_window" in payload:
                    r["contextWindow"] = count(payload["model_context_window"]) or None
            elif kind in ("task_complete", "turn_complete", "turn_aborted"):
                r["working"] = False
            elif kind == "thread_rolled_back":
                self.gap()
        self.previous_compacted = family == "compacted"

    def read(self, stream, info, *, expected_start=None, require_start=False):
        stream.seek(self.offset)
        if not self.offset:
            line = stream.readline(MAX_LINE + 1)
            if not line.endswith(b"\n") or len(line) > MAX_LINE:
                raise ValueError
            header = obj(json.loads(line, object_pairs_hook=_unique_keys))
            if header.get("type") != "session_meta":
                raise ValueError
            self.event(header)
            if (require_start or expected_start is not None) and (
                    not self.values["startedAtMs"] or self.values["status"] != "ok" or
                    (expected_start is not None and self.values["startedAtMs"] != expected_start)):
                raise ValueError
            self.offset = stream.tell()
        if info.st_size - self.offset > codex.MAX_PARSE_FILE_BYTES:
            self.gap()
            stream.seek(info.st_size - codex.LARGE_FILE_TAIL_BYTES)
            while stream.tell() < info.st_size and not stream.readline(MAX_LINE).endswith(b"\n"):
                pass
            self.offset = stream.tell()
        while stream.tell() < info.st_size:
            line = stream.readline(MAX_LINE + 1)
            if not line.endswith(b"\n") and len(line) <= MAX_LINE:
                break  # Writer has not finished this record.
            if len(line) > MAX_LINE:
                while line and not line.endswith(b"\n"):
                    line = stream.readline(65536)
                self.gap()
            else:
                try:
                    row = obj(json.loads(line))
                except (ValueError, RecursionError):
                    row = {}
                if row:
                    self.event(row)
                else:
                    self.gap()
            self.offset = stream.tell()
        self.size, self.ctime = info.st_size, info.st_ctime_ns
        self.digest = signature(stream, self.offset)


class Reader:
    def __init__(self, home, *, quality=False):
        if quality and (home.parts[-2:] != ("profile", ".codex") or home.resolve(strict=True) != home
                        or not home.is_dir() or home.stat().st_uid != os.getuid()):
            raise ValueError
        self.home = home
        self.slots = OrderedDict()
        self.quality = quality
        self.next_score = 0

    def sample(self, cursor, stream, info, now):
        r = cursor.values
        if (r["status"] != "ok" or not r["contextTokens"] or not cursor.quality_usage
                or cursor.offset != info.st_size or info.st_size > codex.MAX_PARSE_FILE_BYTES
                or not cursor.path.name.endswith("-" + r["sessionId"] + ".jsonl")):
            return None
        version = (info.st_size, info.st_ctime_ns)
        if cursor.quality_version == version:
            return cursor.quality_value
        if time.monotonic() < self.next_score:
            return None
        self.next_score = time.monotonic() + QUALITY_INTERVAL
        try:
            value = score_rollout(stream, r, now)
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
            return None  # Transient failure. Retry after the normal interval.
        finally:
            # A rebind during scoring invalidates all counters, even on a
            # timeout. An append to the same file only invalidates the score.
            if locate(self.home, r["sessionId"])[0] != cursor.path:
                raise ValueError
        current = os.fstat(stream.fileno())
        if (current.st_size, current.st_ctime_ns) != version:
            return None
        cursor.quality_version, cursor.quality_value = version, value
        return value

    def snapshot(self, sid, now=None):
        if not isinstance(sid, str) or not UUID.fullmatch(sid):
            return empty(None, "invalid")
        now = int(time.time() * 1000) if now is None else now
        cursor = self.slots.pop(sid, None)
        try:
            path, status = locate(self.home, sid)
            if path is None:
                return empty(sid, status)
            with open_readonly(path) as stream:
                info = os.fstat(stream.fileno())
                if cursor is None or not cursor.valid(path, stream, info):
                    cursor = Cursor(path, sid, info)
                cursor.read(stream, info)
                result = cursor.values.copy()
                if self.quality:
                    result["quality"] = self.sample(cursor, stream, info, now)
                if not cursor.valid(path, stream, path.lstat()):
                    return empty(sid, "unavailable")
            self.slots[sid] = cursor
            if len(self.slots) > MAX_SLOTS:
                self.slots.popitem(last=False)
            if result["status"] == "partial":
                result.update(toolCalls=None, compactions=None)
            if result["contextTokens"] is not None and result["contextWindow"]:
                result["contextPercent"] = round(100 * result["contextTokens"] / result["contextWindow"], 1)
            for key, minutes in (("fiveHour", 300), ("week", 10080)):
                window = result[key]
                if window:
                    expires = window["resetsAtMs"]
                    if not expires and window["observedAtMs"]:
                        expires = window["observedAtMs"] + minutes * 60_000
                    if not expires or expires <= now:
                        result[key] = None
            optimizer_data(self.home, path, result, now, use_saved_quality=not self.quality, model=cursor.model)
            if (result["contextPercent"] or 0) >= 80:
                result["recommendation"] = "Kontext fast voll. Arbeitsstand sichern und Komprimierung prüfen."
            elif any((result[k] or {}).get("percentUsed", 0) >= 90 for k in ("fiveHour", "week")):
                result["recommendation"] = "Limit fast erreicht. Resetzeit vor größeren Aufgaben prüfen."
            elif result["quality"] and result["quality"]["score"] < 55:
                result["recommendation"] = "Niedrige Kontextqualität. Ursachen im Dashboard prüfen."
            return result
        except (OSError, ValueError, RuntimeError, sqlite3.Error):
            return empty(sid, "unavailable")


def _file_version(info):
    return info.st_dev, info.st_ino, info.st_ctime_ns, info.st_size


def _startup_rollout(home, sid, *, selected=False):
    """Inspect names and state indexes first, never open a second transcript."""
    def files(directory):
        # Unlike rglob, inspection failures must not hide other rollouts.
        for path in directory.iterdir():
            info = path.lstat()
            if stat.S_ISLNK(info.st_mode):
                raise ValueError
            if stat.S_ISDIR(info.st_mode):
                yield from files(path)
            elif path.suffix == ".jsonl":
                yield path, info

    match = None
    for folder in ("sessions", "archived_sessions"):
        root = home / folder
        try:
            info = root.lstat()
        except FileNotFoundError:
            continue
        if not stat.S_ISDIR(info.st_mode):
            raise ValueError
        for path, info in files(root):
            parsed = ROLLOUT.fullmatch(path.name)
            if selected and (not parsed or parsed[1] != sid):
                continue
            if (match or not parsed or parsed[1] != sid or not path.name.startswith("rollout-")
                    or not regular(path) or not 0 < info.st_size <= codex.MAX_PARSE_FILE_BYTES):
                raise ValueError
            match = path, _file_version(info)
    if not match:
        raise ValueError
    indexed = indexed_path(home, sid, expected=match[0], sole=not selected)
    if selected and indexed is None:
        raise ValueError
    return match


def _unique_keys(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError
    return result


def bound_quality(reader, sid, path, bound, *, expected_start=None, minimum_total=0, anchor=None):
    """Only score the verified file. Callers must recheck the binding afterwards."""
    with open_readonly(path) as stream:
        info = os.fstat(stream.fileno())
        if bound != _file_version(info) or (anchor and _file_version(anchor[0].lstat()) != anchor[1]):
            return None
        # Cursor checks the raw session_meta.id before processing messages.
        # Do not call snapshot(), which would also read optimizer caches.
        cursor = Cursor(path, sid, info)
        cursor.read(stream, info, expected_start=expected_start, require_start=True)
        values = cursor.values
        counters = ("contextTokens", "contextWindow", "totalTokens")
        if (not all(count(values[k]) for k in counters) or values["totalTokens"] < minimum_total
                or not cursor.valid(path, stream, path.lstat())):
            return None
        quality = reader.sample(cursor, stream, info, time.time_ns() // 1_000_000)
        if not quality or _file_version(path.lstat()) != bound:
            return None
        fields = (*counters, "startedAtMs", "toolCalls", "compactions")
        return {"sessionId": sid, **{k: count(values[k]) for k in fields}, "quality": quality,
                **checkpoint_stats(reader.home, path, sid)}


def startup_quality(home, *, expected_anchor=None):
    """Explicit, single-thread lab preview. The anchor chooses the ID, never the score."""
    try:
        home = Path(home)
        reader = Reader(home, quality=True)
        if (home.parent.parent.stat().st_mode & 0o077
                or any(p.stat().st_uid != os.getuid() for p in (home.parent, home.parent.parent))):
            return None
        anchor = home.parent / "Tokenstand.json"
        with open_readonly(anchor) as saved:
            info = os.fstat(saved.fileno())
            version = _file_version(info)
            if stat.S_IMODE(info.st_mode) != 0o600 or not 0 < info.st_size <= 16_384:
                return None
            raw = saved.read(info.st_size + 1)
            if (len(raw) != info.st_size or version != _file_version(anchor.lstat())
                    or (expected_anchor is not None and hashlib.sha256(raw).hexdigest() != expected_anchor)):
                return None
            data = obj(json.loads(raw, object_pairs_hook=_unique_keys))
        sid = data.get("sessionId")
        prior = obj(data.get("quality"))
        counters = ("contextTokens", "contextWindow", "totalTokens")
        if (not isinstance(sid, str) or not UUID.fullmatch(sid)
                or data.keys() != empty(sid, "ok").keys() or data["status"] != "ok"
                or not all(count(data[k]) for k in counters)
                or not count(data["startedAtMs"]) or not count(prior.get("observedAtMs"))
                or not number(prior.get("score"), 100) or prior.get("grade") not in ("S", "A", "B", "C", "D", "F")
                or prior.keys() - {"score", "grade", "observedAtMs", "curve"}
                or prior.get("curve") not in (None, "astra-proxy", "proxy")):
            return None
        path, bound = _startup_rollout(home, sid)
        sample = bound_quality(reader, sid, path, bound, expected_start=data["startedAtMs"],
                               minimum_total=data["totalTokens"], anchor=(anchor, version))
        if (sample and version == _file_version(anchor.lstat())
                and _startup_rollout(home, sid) == (path, bound)):
            return sample
    except (OSError, ValueError, TypeError, RuntimeError, OverflowError, sqlite3.Error, subprocess.SubprocessError):
        return None


def requests(stream):
    while line := stream.readline(1025):
        if len(line) > 1024:
            while line and not line.endswith(b"\n"):
                line = stream.readline(1025)
            yield None
            continue
        try:
            request = obj(json.loads(line))
        except (ValueError, RecursionError):
            request = {}
        yield request.get("sessionId") if request.keys() == {"sessionId"} else None


@contextmanager
def notifications(home, path):
    """Wait for appends and atomic replacements. A timer covers missing watches."""
    fd = -1
    try:
        import ctypes
        libc = ctypes.CDLL(None)
        fd = libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
        # IN_DONT_FOLLOW | IN_MODIFY | IN_ATTRIB | IN_MOVED_TO | IN_CREATE
        # | IN_DELETE | IN_DELETE_SELF | IN_MOVE_SELF.
        mask = 0x02000000 | 0x00000F86
        sources = [home / "token-optimizer", home / "token-optimizer/checkpoints",
                   home / "_backups/token-optimizer/status-bar"]
        if path:
            sources.insert(0, path)
        active = False
        if fd >= 0:
            for source in sources:
                if source == source.resolve():
                    if libc.inotify_add_watch(fd, os.fsencode(source), mask) >= 0 and source == path:
                        active = True
    except (ImportError, OSError, AttributeError, RuntimeError):
        active = False
    try:
        yield fd, active
    finally:
        if fd >= 0:
            os.close(fd)


def emit(snapshot):
    print(json.dumps(snapshot, allow_nan=False, separators=(",", ":")), flush=True)


def watch(reader, sid, *, monitor_stdout=False):
    if not reader or not UUID.fullmatch(sid):
        yield empty(None, "invalid" if reader else "unavailable")
        return
    previous = path = None
    while True:
        with notifications(reader.home, path) as (fd, active):
            # Install watches before sampling so an intervening append is seen.
            result = reader.snapshot(sid)
            if result != previous:
                yield result
                previous = result
            cursor = reader.slots.get(sid)
            current = cursor.path if cursor else None
            if current != path:
                path = current
                continue
            poll = select.poll()
            if monitor_stdout:
                poll.register(sys.stdout, select.POLLERR | select.POLLHUP)
            if fd >= 0:
                poll.register(fd, select.POLLIN)
            for changed, _ in poll.poll(5000 if active else 1500):
                if monitor_stdout and changed == sys.stdout.fileno():
                    return
                time.sleep(0.15)  # Coalesce streaming bursts.


def main():
    watching = len(sys.argv) == 3 and sys.argv[1] == "--watch"
    quality = len(sys.argv) == 3 and sys.argv[1] == "--quality"
    if not watching and not quality and len(sys.argv) != 2:
        sys.exit("metrics.py [--quality] UUID | --stdio | --watch UUID")
    try:
        reader = Reader(safe_home(), quality=quality)
    except (OSError, RuntimeError, ValueError):
        reader = None
    if watching:
        for result in watch(reader, sys.argv[2], monitor_stdout=True):
            emit(result)
        return
    inputs = requests(sys.stdin.buffer) if sys.argv[1] == "--stdio" else [sys.argv[-1]]
    for sid in inputs:
        result = reader.snapshot(sid) if reader else empty(None, "unavailable")
        emit(result)


if __name__ == "__main__":
    main()
