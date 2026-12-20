"""Private, synthetic Codex project and stdio tests. No turn or model request."""
import json
import os
from pathlib import Path
import selectors
import subprocess
import sys
import tempfile
import time
import tomllib
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import workspace_mcp as server

A = "12345678-1000-7000-8000-000000000001"
B = "12345678-1000-7000-8000-000000000002"
C = "12345678-1000-7000-8000-000000000003"


class ProjectMcp(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.home = base / "profile"
        self.root = self.home / "projects" / "Bücher 3"
        self.root.mkdir(parents=True)
        self.file = self.root / "sample.py"
        self.file.write_text("def example():\n    return 'local example'\n")
        self.codex = self.home / ".codex"
        self.codex.mkdir()
        self.env = dict(HOME=str(self.home), CODEX_HOME=str(self.codex), LANG="C.UTF-8", PATH="/usr/bin:/bin")

    def config(self, ids):
        return server.configuration(HERE / "workspace_mcp.py", self.home, self.root.name, ids)

    def start(self, args):
        self.p = self.enterContext(subprocess.Popen(args, cwd=self.home, env=self.env, bufsize=0,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL))
        self.addCleanup(self.stop)
        self.n = 0

    def stop(self):
        self.p.stdin.close()
        try:
            self.p.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self.p.terminate()
            try:
                self.p.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.p.kill()
                self.p.wait(timeout=3)

    def ask(self, method, **params):
        self.n += 1
        req = dict(method=method,params=params,jsonrpc="2.0")
        notify = method in ("initialized","notifications/initialized")
        if not notify:
            req["id"] = self.n
        self.p.stdin.write((json.dumps(req) + "\n").encode())
        if notify:
            return
        with selectors.DefaultSelector() as selector:
            selector.register(self.p.stdout, selectors.EVENT_READ)
            deadline = time.monotonic() + 10
            while selector.select(max(0, deadline - time.monotonic())):
                raw = self.p.stdout.readline()
                self.assertTrue(raw, method)
                msg = json.loads(raw)
                if msg.get("id") == self.n:
                    self.assertNotIn("error", msg, method)
                    return msg["result"]
        self.fail(method)

    def launch(self):
        cfg = self.config([A, B])
        for sid in (A, B):
            self.assertNotIn(sid,cfg)
        opts = tomllib.loads(cfg)["mcp_servers"]["optimizer_workspace"]
        self.start([opts["command"],*opts["args"]])
        info = self.ask("initialize",protocolVersion="2025-11-25")
        self.assertEqual(info["capabilities"], {"tools":{}})
        self.ask("notifications/initialized")
        self.assertEqual({t["name"] for t in self.ask("tools/list")["tools"]},
                         {"optimizer_read","optimizer_structure","optimizer_search","optimizer_compact","optimizer_expand"})

    def read(self,sid,**args):
        return self.ask("tools/call",name="optimizer_read",_meta={"threadId":sid},arguments={"path":"sample.py",**args})

    def test_scoped_read_and_thread_local_references(self):
        self.launch()
        for sid in (None, C, [A], A + "."):
            self.assertTrue(self.read(sid)["isError"])
        self.assertTrue(self.read(C,threadId=A)["isError"])
        self.assertTrue(self.read(A,threadId=B)["isError"])
        result = json.loads(self.read(A)["content"][0]["text"])
        self.assertEqual(result["text"],self.file.read_text())
        self.assertEqual(json.loads(self.read(A,base=result["ref"])["content"][0]["text"])["mode"],"unchanged")
        for sid in (B,C):
            other = self.ask("tools/call",name="optimizer_expand",_meta={"threadId":sid},arguments={"ref":result["ref"]})
            self.assertTrue(other["isError"])
            self.assertNotIn("local example",json.dumps(other))

    def test_project_replacement_and_symlinks(self):
        source = self.root
        self.launch()
        source.rename(source.with_name("old"))
        source.mkdir()
        self.file.write_text("replacement")
        self.assertTrue(self.read(A)["isError"])
        (source.parent / "link").symlink_to(source)
        for name in (".codex", "../projects", "link", "/"):
            with self.assertRaises((ValueError,OSError)):
                server.configuration(HERE/"workspace_mcp.py",self.home,name,[A])
        for selected in ([],[A,A],["*"]):
            with self.assertRaises(ValueError):
                self.config(selected)

    @unittest.skipUnless(os.getenv("GPT_UI_TEST_APP_SERVER"),"Optional local app-server")
    def test_real_thread_metadata_without_model(self):
        self.start([os.environ["GPT_UI_TEST_APP_SERVER"],"app-server","--stdio"])
        self.ask("initialize", clientInfo={"name":"project_tools_test","version":"1.0"})
        self.ask("initialized")
        sid = self.ask("thread/start",cwd=str(self.root),ephemeral=True)["thread"]["id"]
        (self.codex/"config.toml").write_text(self.config([sid]))
        self.ask("config/mcpServer/reload")
        result = self.ask("mcpServer/tool/call",threadId=sid,server="optimizer_workspace",
                          tool="optimizer_read",arguments={"path":"sample.py"})
        self.assertEqual(json.loads(result["content"][0]["text"])["text"],self.file.read_text())
        other = self.ask("thread/start",cwd=str(self.root),ephemeral=True)["thread"]["id"]
        result = self.ask("mcpServer/tool/call",threadId=other,server="optimizer_workspace",
                          tool="optimizer_read",arguments={"path":"sample.py"})
        self.assertTrue(result["isError"])
        self.assertNotIn("local example",json.dumps(result))


if __name__ == "__main__":
    unittest.main()
