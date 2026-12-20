"""One bounded quota read through a caller-isolated Codex app-server."""
import json
import math
import os
import selectors
import signal
import subprocess
import time
from contextlib import suppress


def _limits(result):
    buckets = result.get("rateLimitsByLimitId")
    if buckets is not None and not isinstance(buckets, dict):
        return None
    bucket = (buckets or {}).get("codex", result.get("rateLimits"))
    if not isinstance(bucket, dict) or bucket.get("limitId") not in (None, "codex"):
        return None
    now = time.time_ns() // 1_000_000
    limits = {"fiveHour": None, "week": None}
    for key in ("primary", "secondary"):
        part = bucket.get(key)
        if not isinstance(part, dict):
            continue
        minutes = part.get("windowDurationMins")
        if type(minutes) is not int or minutes not in (300, 10080):
            continue
        used = part.get("usedPercent")
        if type(used) not in (int, float) or not 0 <= used < 2**53:
            continue
        reset = part.get("resetsAt")
        window = "fiveHour" if minutes == 300 else "week"
        if limits[window] is None:
            limits[window] = {
                "percentUsed": float(used),
                "resetsAtMs": reset * 1000 if type(reset) is int and 0 < reset < 253402300800 else None,
                "observedAtMs": now,
            }
    return limits if any(limits.values()) else None


def _exchange(proc, deadline):
    def send(message):
        proc.stdin.write(json.dumps(message).encode() + b"\n")

    send({"id": 1, "method": "initialize",
          "params": {"clientInfo": {"name": "token_optimizer_ui", "version": "0.1.0"}}})
    wanted = 1
    pending = b""
    remaining = 2 * 1024 * 1024
    with selectors.DefaultSelector() as selector:
        selector.register(proc.stdout, selectors.EVENT_READ)
        while remaining and (wait := deadline - time.monotonic()) > 0 and selector.select(wait):
            chunk = os.read(proc.stdout.fileno(), min(16 * 1024, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            *lines, pending = (pending + chunk).split(b"\n")
            if len(pending) > 256 * 1024:
                break
            for line in lines:
                if len(line) > 256 * 1024 or time.monotonic() >= deadline:
                    return None
                if not line.strip():
                    continue
                reply = json.loads(line)
                if (not isinstance(reply, dict) or "method" in reply
                        or type(reply.get("id")) is not int or reply["id"] != wanted):
                    continue
                if reply.get("error") is not None or not isinstance(reply.get("result"), dict):
                    return None
                if wanted == 2:
                    return _limits(reply["result"])
                send({"method": "initialized"})
                send({"id": 2, "method": "account/rateLimits/read", "params": {}})
                wanted = 2
    return None


def _stop(proc):
    # EOF lets the server finish normally. Bound cleanup even for a stuck
    # launcher or children that still own the stdio pipes. Keep the leader
    # unreaped until after the last group signal so its PID cannot be reused.
    def finished():
        end = time.monotonic() + 0.15
        while time.monotonic() < end:
            if os.waitid(os.P_PID, proc.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT):
                return True
            time.sleep(0.01)
        return False

    proc.stdin.close()
    if not finished():
        with suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGTERM)
        finished()
    with suppress(ProcessLookupError):
        os.killpg(proc.pid, signal.SIGKILL)
    proc.wait()


def read_limits(cmd, env, timeout=8, *, while_ready=None):
    """Return only Codex quota windows, or None. Never inherit a default profile."""
    if not isinstance(cmd, (list, tuple)) or not cmd or env is None:
        return None
    try:
        if not math.isfinite(timeout) or timeout <= 0:
            return None
        deadline = time.monotonic() + timeout
        with subprocess.Popen(cmd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, bufsize=0, start_new_session=True) as proc:
            try:
                result = _exchange(proc, deadline)
                # Optional local check while the profile owner still holds
                # its index open. Never pass the reply or process to it.
                if result and while_ready is not None:
                    while_ready()
                return result
            finally:
                _stop(proc)
    except (OSError, ValueError, TypeError, RecursionError, OverflowError, subprocess.SubprocessError):
        return None
