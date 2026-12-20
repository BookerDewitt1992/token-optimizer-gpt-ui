"""Opt-in test of the pinned host and the real hooks with local Responses fixtures."""
import contextlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import re
import selectors
import shlex
import socket
import subprocess
import sys
import threading
import time
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
BINARY = "/usr/lib/chatgpt/resources/codex"
INSIDE = Path("/fixture/desktop/token-optimizer-chatgpt-desktop")
PROFILE = Path("/home/lab/profile")
HOME = PROFILE / ".codex"


@unittest.skipUnless(os.environ.get("GPT_UI_TEST_HOST_CYCLE") == "1", "Optional isolated host cycle")
class CycleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import install
        install.check_package()

    def cycle(self, mode):
        # The provider and client share only the loopback of this new network namespace.
        subprocess.run(["/usr/bin/bwrap", "--unshare-all", "--die-with-parent", "--new-session",
                        "--clearenv", "--setenv", "HOME", str(PROFILE), "--setenv", "CODEX_HOME", str(HOME),
                        "--setenv", "PATH", "/usr/bin:/bin", "--setenv", "LANG", "C.UTF-8",
                        "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin",
                        "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib", "/lib64",
                        "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--tmpfs", "/home",
                        "--ro-bind", str(HERE), str(INSIDE),
                        "--ro-bind", str(HERE.parent / "token-optimizer-desktop/src/pose.ts"),
                        "/fixture/desktop/token-optimizer-desktop/src/pose.ts",
                        "--ro-bind", str(HERE.parents[1] / "skills/token-optimizer/scripts"),
                        "/fixture/skills/token-optimizer/scripts",
                        "--chdir", "/tmp", "/usr/bin/python3", "-I", "-B",
                        str(INSIDE / "test_host_cycle.py"), "--fixture", mode],
                       check=True, stdin=subprocess.DEVNULL, timeout=70)

    def test_manual(self):
        self.cycle("manual")

    def test_control_without_restore(self):
        self.cycle("control")

    def test_automatic(self):
        self.cycle("auto")


class Provider(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_POST(self):
        if self.path != "/v1/responses" or "Authorization" in self.headers:
            self.send_error(400)
            return
        n = int(self.headers["Content-Length"])
        assert 0 < n <= 2_000_000
        request = json.loads(self.rfile.read(n))
        self.server.samples.append(request["input"])
        index = len(self.server.samples)
        assert index <= 3
        # The second response intentionally loses the decision and the next step.
        answer = ("We decided to use green wheels. Next, check the pedals.", "Short summary.", "Ready.")[index - 1]
        rid = f"synthetic-{index}"
        total = 40000 if index == 1 else 12000
        events = [
            {"type": "response.created", "response": {"id": rid}},
            {"type": "response.output_item.done", "item": {
                "type": "message", "id": f"message-{index}", "role": "assistant",
                "content": [{"type": "output_text", "text": answer}]}},
            {"type": "response.completed", "response": {"id": rid, "usage": {
                "input_tokens": total - 20, "input_tokens_details": None, "output_tokens": 20,
                "output_tokens_details": None, "total_tokens": total}}},
        ]
        data = "".join("data: " + json.dumps(event) + "\n\n" for event in events).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class Host:
    def __init__(self, process):
        self.p = process
        self.serial = 0
        self.events = []
        self.context = []
        self.notifications = []

    def send(self, obj):
        self.p.stdin.write((json.dumps(obj) + "\n").encode())
        self.p.stdin.flush()

    def wait(self, cond):
        until = time.monotonic() + 22
        with selectors.DefaultSelector() as sel:
            sel.register(self.p.stdout, selectors.EVENT_READ)
            while sel.select(max(0, until - time.monotonic())):
                raw = self.p.stdout.readline()
                if not raw:
                    raise RuntimeError("Host exited")
                msg = json.loads(raw)
                method = msg.get("method")
                if method in ("thread/tokenUsage/updated", "thread/compacted", "turn/started",
                              "turn/completed", "item/started", "item/completed"):
                    self.notifications.append({"method":method, "params":msg["params"]})
                if method == "error" or "error" in msg:
                    raise RuntimeError("Host reported a protocol or fixture error")
                if method == "hook/completed":
                    run = msg["params"]["run"]
                    assert run["status"] == "completed" and run["executionMode"] == "sync"
                    self.events.append(run["eventName"])
                    self.context.extend(e["text"] for e in run["entries"] if e["kind"] == "context")
                if method in ("item/started", "item/completed"):
                    if msg["params"]["item"]["type"] == "contextCompaction":
                        self.events.append(method)
                if cond(msg):
                    return msg
        raise TimeoutError("No matching host event")

    def call(self, method, params):
        self.serial += 1
        self.send({"method": method, "id": self.serial, "params": params})
        return self.wait(lambda m: m.get("id") == self.serial and "method" not in m)["result"]

    def hooks(self):
        rows = self.call("hooks/list", {"cwds": []})["data"]
        assert len(rows) == 1 and not rows[0]["errors"]
        return rows[0]["hooks"]

    def turn(self, sid, prompt=None):
        if prompt:
            self.call("turn/start", {"threadId": sid, "input": [{"type": "text", "text": prompt}]})
        else:
            self.call("thread/compact/start", {"threadId": sid})
        result = self.wait(lambda m: m.get("method") == "turn/completed")["params"]
        assert result["threadId"] == sid and result["turn"]["status"] == "completed"


@contextlib.contextmanager
def host():
    with subprocess.Popen([BINARY, "app-server", "--stdio"], cwd=PROFILE, bufsize=0,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
        try:
            api = Host(proc)
            api.call("initialize", {"clientInfo": {"name": "optimizer_fixture", "version": "1"}})
            api.send({"method": "initialized"})
            yield api
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                proc.kill()


def setup(port, trigger, restore):
    import compact_hooks
    config = HOME / "config.toml"
    config.write_text(f'''model = "gpt-5.4"
model_provider = "fixture"
model_context_window = 64000
model_auto_compact_token_limit = {32000 if trigger == "auto" else 63000}
[analytics]
enabled = false
[model_providers.fixture]
name = "Fixture"
base_url = "http://127.0.0.1:{port}/v1"
wire_api = "responses"
request_max_retries = 0
stream_max_retries = 0
''')
    source = HOME / "hooks.json"
    script = INSIDE / "compact_hooks.py"
    source.write_text(json.dumps(compact_hooks.configuration(HOME, script, restore, True)))
    with host() as api:
        rows = api.hooks()
    # Follow the Codex integration fixture's per-definition hash review
    # (codex-rs/core/tests/common/hooks.rs) only for the exact commands in this mode.
    expected = {"preCompact": "PreCompact", "postCompact": "PostCompact",
                "sessionStart": "SessionStart", "stop": "Stop"}
    if not restore:
        del expected["sessionStart"]
    if len(rows) != len(expected) or {e["eventName"] for e in rows} != set(expected):
        raise ValueError("Unexpected hooks")
    reviewed = {}
    for row in rows:
        event = expected[row["eventName"]]
        matcher = {"Stop": None, "SessionStart": "^compact$"}.get(event, "^(auto|manual)$")
        command = shlex.join([sys.executable, "-I", "-B", str(script), "--home", str(HOME), "--event", event])
        if (row["source"] != "user" or row["sourcePath"] != str(source) or row["isManaged"]
                or not row["enabled"] or row["trustStatus"] != "untrusted" or row["async"]
                or row["handlerType"] != "command" or row["command"] != command or row["matcher"] != matcher
                or row["timeoutSec"] != 20 or row["key"] in reviewed
                or not row["key"].startswith(str(source) + ":")
                or not re.fullmatch("sha256:[0-9a-f]{64}", row["currentHash"])):
            raise ValueError("Unreviewed fixture command")
        reviewed[row["key"]] = row["currentHash"]
    with config.open("a") as out:
        for key, digest in reviewed.items():
            out.write(f'[hooks.state.{json.dumps(key)}]\ntrusted_hash = {json.dumps(digest)}\n')
    return reviewed


def check_renderer_input(notifications, sid):
    # Pass the host's actual notifications through the same reducer as the
    # band, preserving ordering, duplicate events and zero-input estimates.
    script = """
        import {readFileSync} from 'node:fs'
        import assert from 'node:assert/strict'
        import {Sessions} from './events.mjs'
        const [id, messages] = JSON.parse(readFileSync(0,'utf-8'))
        const owner = {location:{origin:'app://-'}}
        const sessions = new Sessions()
        for (const msg of messages) {
          sessions.receive({source:owner,origin:owner.location.origin,ports:[],
            data:{type:'mcp-notification',hostId:'local',...msg}},owner)
          const last = msg.params.tokenUsage?.last
          if (last?.inputTokens === 0 && last.outputTokens === 0 && last.totalTokens > 0) {
            assert.equal(sessions.snapshot(id).contextTokens,null)
          }
        }
        const s = sessions.snapshot(id)
        assert.equal(s.compactions,1)
        assert.equal(s.contextTokens,12000)
        assert.equal(s.contextComparison?.before,40000)
        assert.equal(s.contextComparison?.after,12000)
        assert.equal(s.measuredSavings,undefined)
    """
    subprocess.run(["/usr/bin/node", "--input-type=module", "-e", script],
                   cwd=INSIDE, input=json.dumps([sid,notifications]),text=True,check=True,timeout=8)


def run(provider, mode):
    trigger = "auto" if mode == "auto" else "manual"
    restore = mode != "control"
    reviewed = setup(provider.server_port, trigger, restore)
    with host() as api:
        listed = api.hooks()
        if (len(listed) != len(reviewed) or not all(e["trustStatus"] == "trusted" for e in listed)
                or {e["key"]: e["currentHash"] for e in listed} != reviewed):
            raise ValueError("Fixture review did not match the loaded hooks")
        thread = api.call("thread/start", {"modelProvider": "fixture", "cwd": str(PROFILE),
                                          "sandbox": "read-only", "approvalPolicy": "never"})
        assert thread["modelProvider"] == "fixture"
        sid = thread["thread"]["id"]
        out = HOME / "token-optimizer/checkpoints"
        api.turn(sid, "Repair the red bicycle.")
        assert api.events == ["stop"] and len(provider.samples) == 1
        progress = json.loads((out / f"desktop-progress-{sid}.json").read_bytes())
        assert progress["band"] == 65 and progress["compactions"] == 0
        assert (out / progress["checkpoint"]).is_file()
        # Verify the first progressive checkpoint before allowing another turn.
        subprocess.run([sys.executable, "-I", "-B", INSIDE / "handoff.py", "--home", HOME,
                        "--from-checkpoint", sid], check=True, stdout=subprocess.DEVNULL, timeout=8)
        handoff = json.loads((PROFILE / f"handoff-{sid}.json").read_bytes())
        assert handoff["sessionId"] == sid and handoff["source"] == "checkpoint"
        assert "red bicycle" in handoff["text"] and "green wheels" in handoff["text"]
        pair = out / f"desktop-compact-{sid}.json"
        assert not pair.exists()
        if trigger == "manual":
            api.turn(sid)
            assert len(provider.samples) == 2 and not api.context
            assert not json.loads(pair.read_bytes()).get("restored")
        api.turn(sid, "Check the plan.")
        expected = ["stop", "preCompact", "item/started", "item/completed", "postCompact"]
        if restore:
            expected.append("sessionStart")
        assert api.events == expected + ["stop"]
        check_renderer_input(api.notifications, sid)
        state = json.loads(pair.read_bytes())
        assert state["trigger"] == trigger and state.get("restored", False) is restore
        assert state["before"]["context_tokens"] == 40000 and state["before"]["compactions"] == 0
        assert state["after"]["compactions"] == 1
        assert state["checkpoint"] != progress["checkpoint"] and (out / state["checkpoint"]).is_file()
        # Verify both delivery boundaries. A hook's success status alone is not evidence of recovery.
        assert len(provider.samples) == 3
        final = json.dumps(provider.samples[-1])
        facts = ("red bicycle", "green wheels", "check the pedals")
        retained = [value for value in facts if value in final]
        if restore:
            context, = api.context
            assert context.count("[RECOVERED DATA") == final.count("[RECOVERED DATA") == 1
            assert all(value in context for value in facts) and retained == list(facts)
        else:
            assert not api.context and "[RECOVERED DATA" not in final and retained == [facts[0]]
        print(f"{mode}: verified progressive handoff and compaction, retained {len(retained)}/{len(facts)} fixture facts")


def fixture(mode):
    if (HERE != INSIDE or PROFILE.exists() or [n for _, n in socket.if_nameindex()] != ["lo"]
            or Path.home() != PROFILE or os.environ.get("CODEX_HOME") != str(HOME)
            or mode not in ("manual", "auto", "control")):
        raise RuntimeError("Requires an empty, isolated test namespace")
    os.umask(0o077)
    HOME.mkdir(parents=True)
    with HTTPServer(("127.0.0.1", 0), Provider) as provider:
        provider.samples = []
        worker = threading.Thread(target=provider.serve_forever, daemon=True)
        worker.start()
        try:
            run(provider, mode)
        finally:
            provider.shutdown()
            worker.join()


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--fixture":
        fixture(sys.argv[2])
    else:
        unittest.main()
