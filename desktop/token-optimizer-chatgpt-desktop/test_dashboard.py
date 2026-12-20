"""Read-only dashboard tests use a fresh Codex home and synthetic reports."""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import dashboard as app

SYNTHETIC = "Private Testmessung – Ä"
REPORT = {"runtime": "codex", "snapshot": {"components": {}, "totals": {"estimated_total": 124}},
          "plan": SYNTHETIC}


def generated(report=REPORT):
    data = json.dumps(report).replace("</", "<\\/")
    return f"<script>\nwindow.__TOKEN_DATA__ = {data};\n</script>\n<script>neverExecute()</script>"


class DashboardTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = Path(temp.name)
        root = home / "test codex home"
        self.path = root / "_backups/token-optimizer/dashboard.html"
        self.path.parent.mkdir(parents=True)
        self.env = {"HOME": str(home), "CODEX_HOME": str(root), "PATH": os.defpath}
        changes = patch.dict(os.environ, self.env, clear=True)
        changes.start()
        self.addCleanup(changes.stop)

    def test_extract_only_known_codex_json(self):
        report = dict(REPORT, plan="</script><script>doNotExecute()</script>")
        self.assertEqual(app.extract_report(generated(report)), report)
        invalid = [
            generated() * 2, generated(dict(REPORT, runtime="claude")), generated({}),
            generated(None), generated().replace("};", "};other();"),
            generated(dict(REPORT, n=float("inf"))), generated(dict(REPORT, snapshot=None)),
            generated().replace('"runtime":', '"runtime": "claude", "runtime":'),
            generated(dict(REPORT, nested={"__proto__": {"override": True}})),
            generated(dict(REPORT, extra={"api_key": "do-not-read"})),
            generated(dict(REPORT, extra="sk-" + "x" * 27)),
        ]
        for n, value in enumerate(invalid):
            with self.subTest(case=n), self.assertRaises(ValueError):
                app.extract_report(value)

    def test_read_only_file_and_bad_files(self):
        def read():
            return app.dispatch("tools/call", {"name": app.DATA})
        self.assertTrue(read()["isError"])
        self.path.write_text(generated(), encoding="utf-8")
        self.assertEqual(read(), {"content": [], "_meta": {"dashboard": REPORT}})
        self.path.chmod(0o666)
        self.assertTrue(read()["isError"])
        self.path.chmod(0o600)
        with patch.object(app, "MAX_REPORT", 8):
            self.assertTrue(read()["isError"])
        other = self.path.with_name("elsewhere")
        self.path.rename(other)
        self.path.symlink_to(other)
        self.assertTrue(read()["isError"])
        self.path.unlink()
        self.path.hardlink_to(other)
        self.assertTrue(read()["isError"])
        self.path.unlink()
        os.mkfifo(self.path)
        self.assertTrue(read()["isError"])

    def test_upstream_dashboard_from_empty_profile(self):
        home = self.env["HOME"]
        subprocess.run(
            [sys.executable, "-B", app.SKILL / "scripts/measure.py", "--runtime", "codex",
             "dashboard", "--quiet", "--force", "--user"],
            env={**self.env, "TMPDIR": home, "TOKEN_OPTIMIZER_RUNTIME": "codex"},
            cwd=home, timeout=60, stdin=subprocess.DEVNULL, capture_output=True, check=True,
        )
        report = app.read_report()
        self.assertEqual(report["runtime"], "codex")
        self.assertTrue(report["standalone"])
        self.assertIn("estimated_total", report["snapshot"]["totals"])

    def test_no_data_in_open_or_preload(self):
        with patch.object(app, "read_report", side_effect=AssertionError):
            tools = app.dispatch("tools/list", {})["tools"]
            self.assertEqual([x["name"] for x in tools], [app.OPEN, app.DATA])
            for tool in tools:
                self.assertEqual(tool["_meta"]["ui"]["visibility"], ["app"])
                self.assertTrue(tool["annotations"]["readOnlyHint"])
            meta = tools[0]["_meta"]
            self.assertEqual(meta["openai/ui"]["entrypoints"], [{"type": "global"}, {"type": "thread"}])
            self.assertEqual(meta["ui"]["resourceUri"], app.URI)
            self.assertEqual(app.dispatch("tools/call", {"name": app.OPEN, "arguments": {}}), {"content": []})
            contents = app.dispatch("resources/read", {"uri": app.URI})["contents"][0]
            self.assertEqual(contents["mimeType"], "text/html;profile=mcp-app")
            self.assertFalse(any(contents["_meta"]["ui"]["csp"].values()))
            self.assertNotIn(SYNTHETIC, contents["text"])

    def test_template_and_csp(self):
        for html in (app.resource_html(), app.offline_html()):
            self.assertEqual(html.count(app.MARKER), 1)
            self.assertEqual(set(re.findall(r'class="nav-item[^"]*" data-view="(\w+)"', html)),
                             set("savings overview quick medium deep habits trends health coach hooks manage".split()))
            self.assertNotRegex(html, r"/\*@include|https?://|\bfetch\(|__TOKEN_API_|\son\w+=|getSampleData|setup-daemon")
            self.assertIn("connect-src 'none'", html)
            self.assertNotIn("script-src 'unsafe-inline'", html)
            blocks = re.findall(r"<script>(.*?)</script>", html, re.S)
            self.assertEqual(len(blocks), 3)
            for block in blocks:
                digest = base64.b64encode(hashlib.sha256(block.encode()).digest()).decode()
                self.assertIn(f"'sha256-{digest}'", html)
            subprocess.run(["node", "--check"], input="\n".join(blocks), text=True, timeout=10, check=True)
        self.assertNotIn("postMessage", app.offline_html())
        self.assertNotIn("ui/update-model-context", app.resource_html())

    def test_missing_asset_is_not_silently_ignored(self):
        with patch.object(app.dashboard_assets, "inline", return_value=app.MARKER + "/*@include missing.js*/"):
            with self.assertRaises(ValueError):
                app.resource_html()

    def test_stdio_protocol_and_error_isolation(self):
        self.path.write_text(generated(), encoding="utf-8")
        commands = [("initialize", {"protocolVersion": "2025-11-25"}), ("ping", {}),
                    ("tools/call", {"name": app.DATA, "arguments": {"path": "untrusted"}}),
                    ("tools/call", {"name": app.DATA, "arguments": {}}),
                    ("resources/read", {"uri": "file:///untrusted"}), ("unknown", {})]
        lines = ['{"jsonrpc":"2.0","method":"notifications/initialized"}', "not json", "x" * (app.MAX_LINE + 5)]
        lines.extend(json.dumps({"jsonrpc": "2.0", "id": index, "method": method, "params": params})
                     for index, (method, params) in enumerate(commands))
        result = subprocess.run([sys.executable, "-I", "-B", str(HERE / "dashboard.py")],
                                text=True, input="\n".join(lines) + "\n", capture_output=True,
                                env=self.env, cwd=self.path.parent, check=True, timeout=10)
        self.assertEqual(result.stderr, "")
        self.assertNotIn("neverExecute", result.stdout)
        self.assertNotIn("untrusted", result.stdout)
        errors, oversized, init, ping, denied, data, denied_uri, absent = map(json.loads, result.stdout.splitlines())
        self.assertEqual(errors["error"]["code"], -32700)
        self.assertEqual(oversized["error"]["code"], -32600)
        self.assertEqual(init["result"]["protocolVersion"], "2025-11-25")
        self.assertEqual(ping["result"], {})
        self.assertEqual(data["result"], {"content": [], "_meta": {"dashboard": REPORT}})
        self.assertEqual(denied["error"]["code"], -32602)
        self.assertEqual(denied_uri["error"]["code"], -32602)
        self.assertEqual(absent["error"]["code"], -32601)

    def test_bridge_waits_for_user_action_and_bound_parent(self):
        script = re.findall(r"<script>(.*?)</script>", app.resource_html(), re.S)[-1]
        # Run the actual init handler with only the DOM facilities required for
        # the initial consent panel. Full layout belongs to browser integration.
        runner = r"""
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const code = fs.readFileSync(0, "utf8");
const calls = [];
const parent = {postMessage: (msg, target) => calls.push({msg, target})};
const window = new EventTarget();
let onLoad, click, removed = false;
const elements = {
  "to-start": {remove() {removed = true}},
  "to-dashboard-note": {},
  "to-open-dashboard": {disabled:true, addEventListener(type, cb) {click = cb}}
};
const document = {
  addEventListener(type, cb) { if (type === "DOMContentLoaded") onLoad = cb },
  getElementById(id) { return elements[id] }
};
function send(index, result, source=parent, origin="app://host") {
  const event = Object.assign(new Event("message"), {source, origin,
    data: {jsonrpc:"2.0", id:calls[index].msg.id, result}});
  window.dispatchEvent(event);
}
const context = {window, parent, document, setTimeout, clearTimeout};
vm.runInNewContext(code, context);
context.DB.init = report => assert.equal(report.runtime, "codex");
(async () => {
  onLoad();
  assert.equal(calls.length, 1);
  assert.equal(calls[0].msg.method, "ui/initialize");
  send(0, {}, {});
  await Promise.resolve();
  assert.equal(elements["to-open-dashboard"].disabled, true);
  send(0, {});
  await Promise.resolve();
  assert.equal(calls[1].msg.method, "ui/notifications/initialized");
  assert.equal(calls.length, 2);
  assert.equal(elements["to-open-dashboard"].disabled, false);
  const loaded = click();
  assert.equal(calls[2].msg.method, "tools/call");
  assert.equal(calls[2].target, "app://host");
  const result = {_meta: {dashboard: {runtime:"codex",snapshot: {components:{}}}}};
  send(2, result, parent, "app://other");
  await Promise.resolve();
  assert.equal(removed, false);
  send(2, result);
  await loaded;
  assert.equal(removed, true);
  assert.equal(calls.length, 3);
})().catch(err => {console.error(err); process.exit(1)});
"""
        subprocess.run(["node", "-e", runner], text=True, input=script, check=True, timeout=10)


if __name__ == "__main__":
    unittest.main()
