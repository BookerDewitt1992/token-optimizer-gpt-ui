"""Only synthetic local stdio peers, no Codex binary, account or network."""
import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import quota

FIVE = {"windowDurationMins": 300, "usedPercent": 103.5, "resetsAt": 2000001000}
WEEK = {"windowDurationMins": 10080, "usedPercent": 0, "resetsAt": None}

PEER = r"""
import json, os, signal, sys, time
from pathlib import Path
def send(value):
    print(json.dumps(value), flush=True)
mode = os.environ["MODE"]
folder = Path(os.environ["HOME"])
(folder / "pid").write_text(str(os.getpid()))
def read():
    value = json.loads(sys.stdin.readline())
    with (folder / "calls").open("a") as f:
        f.write(json.dumps(value)+"\n")
    return value
assert read()["method"] == "initialize"
if mode == "init-error":
    send({"id":1, "error":{"message":"private"}})
    sys.exit(0)
send({"id":1, "result":{"unrelated":"private"}})
assert read() == {"method":"initialized"}
assert read() == {"id":2,"method":"account/rateLimits/read","params":{}}
print("private", file=sys.stderr, flush=True)
send({"method":"account/rateLimits/updated","params":{"private":"private"}})
send({"id":8, "result":{"private":"private"}})
if mode == "partial":
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    sys.stdout.write('{"id":2,"result":')
    sys.stdout.flush()
    time.sleep(10)
elif mode == "large":
    sys.stdout.write("x" * 400000)
    sys.stdout.flush()
elif mode == "error":
    send({"id":2,"error":{"message":"private"}})
elif mode == "invalid":
    print("{broken",flush=True)
elif mode == "wrong":
    send({"id":"2","result":json.loads(os.environ["RESULT"])})
else:
    raw = json.dumps({"id":2, "result":json.loads(os.environ["RESULT"])})
    sys.stdout.write(raw[:6])
    sys.stdout.flush()
    time.sleep(.005)
    print(raw[6:], flush=True)
    if not sys.stdin.read():
        (folder / "eof").touch()
"""


class QuotaTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        (self.root / ".codex").mkdir()

    def invoke(self, mode="normal", timeout=2, *, while_ready=None):
        env = {"HOME": str(self.root), "CODEX_HOME": str(self.root / ".codex"), "MODE": mode,
               "RESULT": json.dumps({"rateLimits": {"limitId": "codex", "primary": WEEK},
                                     "rateLimitsByLimitId": {"codex": {"primary": FIVE,
                                         "credits": {"private": "private"}}}, "accountId": "private"})}
        captured = io.StringIO()
        with contextlib.redirect_stderr(captured), contextlib.redirect_stdout(captured):
            result = quota.read_limits([sys.executable, "-I", "-B", "-c", PEER], env, timeout,
                                       while_ready=while_ready)
        self.assertEqual(captured.getvalue(), "")
        self.assertNotIn("private", json.dumps(result))
        pid = int((self.root / "pid").read_text())
        with self.assertRaises(ProcessLookupError):
            os.kill(pid, 0)
        return result

    def test_exact_protocol_and_allowlisted_output(self):
        start = time.time_ns() // 1_000_000
        result = self.invoke()
        observed = result["fiveHour"]["observedAtMs"]
        self.assertTrue(start <= observed <= time.time_ns() // 1_000_000)
        self.assertEqual(result, {"fiveHour": {"percentUsed": 103.5, "resetsAtMs": 2000001000000,
                                               "observedAtMs": observed}, "week": None})
        requests = [json.loads(row) for row in (self.root / "calls").read_text().splitlines()]
        self.assertEqual([r["method"] for r in requests], ["initialize", "initialized", "account/rateLimits/read"])
        self.assertTrue((self.root / "eof").exists())

    def test_error_invalid_extra_large_and_mismatched_response(self):
        for mode in ("error", "invalid", "large", "wrong"):
            with self.subTest(mode=mode):
                self.assertIsNone(self.invoke(mode))

    def test_initialization_failure_no_further_requests(self):
        self.assertIsNone(self.invoke("init-error"))
        self.assertEqual(len((self.root / "calls").read_text().splitlines()), 1)

    def test_retry_hook_has_no_payload_and_precedes_eof(self):
        observations = []
        def check():
            observations.append((self.root / "eof").exists())
        self.assertIsNotNone(self.invoke(while_ready=check))
        self.assertEqual(observations, [False])
        self.assertTrue((self.root / "eof").exists())
        self.assertIsNone(self.invoke('error', while_ready=check))
        self.assertEqual(observations, [False])

    def test_partial_line_timeout_and_stubborn_process(self):
        start = time.monotonic()
        self.assertIsNone(self.invoke("partial", timeout=0.5))
        self.assertLess(time.monotonic() - start, 2)

    def test_missing_command_or_invalid_timeout(self):
        for timeout in (0, -1, float("nan"), 1):
            self.assertIsNone(quota.read_limits([self.root / "absent"], {}, timeout))

    def test_windows_by_duration_and_legacy_fallback(self):
        for bucket in ("codex", None):
            data = {"rateLimits": {"limitId": bucket, "primary": WEEK, "secondary": FIVE},
                    "rateLimitsByLimitId": {"other": {"primary": FIVE}}}
            result = quota._limits(data)
            self.assertEqual(result["fiveHour"]["percentUsed"], 103.5)
            self.assertEqual(result["week"]["percentUsed"], 0)
            self.assertIsInstance(result["week"]["percentUsed"], float)
            self.assertIsNone(result["week"]["resetsAtMs"])
        self.assertIsNone(quota._limits({"rateLimits": {"primary": FIVE, "limitId": "other"}}))
        for bad in (None, [], {"primary": FIVE, "limitId": "other"}):
            self.assertIsNone(quota._limits({"rateLimits": {"primary": FIVE},
                                             "rateLimitsByLimitId": {"codex": bad}}))

    def test_invalid_values_and_no_recognized_window(self):
        for bad in (-1, True, float("nan"), float("inf"), 2**53, "25", [], None):
            self.assertIsNone(quota._limits({"rateLimits": {"primary": {**FIVE, "usedPercent": bad}}}))
        for invalid in ("300", 15, False, None, {}):
            self.assertIsNone(quota._limits({"rateLimits": {"secondary": {**WEEK, "windowDurationMins": invalid}}}))
        for invalid in (-3, 0, True, [], 2**53):
            result = quota._limits({"rateLimits": {"primary": {**FIVE, "resetsAt": invalid}}})
            self.assertIsNone(result["fiveHour"]["resetsAtMs"])


if __name__ == "__main__":
    unittest.main()
