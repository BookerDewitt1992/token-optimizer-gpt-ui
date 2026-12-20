"""Lifecycle and official plugin discovery. Only temporary, owned lab directories."""
import json
import os
from pathlib import Path
import selectors
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import install as lab


def call(root, verb, success=True):
    done = subprocess.run([sys.executable, "-I", "-B", lab.HERE / "install.py", verb, "--root", root],
                          text=True, capture_output=True, timeout=100)
    if (done.returncode == 0) != success:
        raise AssertionError((verb, done.stdout, done.stderr))
    return done.stdout


def discover(root, binary):
    with subprocess.Popen([binary, "app-server", "--stdio"], cwd=root / "profile",
                          env=lab.profile_env(root), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, bufsize=0) as cli:
        try:
            for msg in ({"id":1, "method":"initialize", "params":{
                        "clientInfo":{"name":"gpt_ui_test", "version":"1.0"}}},
                        {"method":"initialized"},
                        {"method":"mcpServerStatus/list", "id":2,
                         "params":{"serverName":"token_optimizer_ui", "detail":"full"}}):
                cli.stdin.write((json.dumps(msg) + "\n").encode())
            with selectors.DefaultSelector() as selector:
                selector.register(cli.stdout, selectors.EVENT_READ)
                end = time.monotonic() + 15
                while selector.select(max(0, end-time.monotonic())):
                    msg = json.loads(cli.stdout.readline())
                    if msg.get("id") == 2:
                        return msg["result"]["data"][0]
            raise TimeoutError("mcpServerStatus/list")
        finally:
            cli.terminate()


class Installer(unittest.TestCase):
    def test_refuse_foreign_directory_or_link(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work) / "token-optimizer-lab"
            folder.mkdir(mode=0o700)
            keep = folder / "keep"
            keep.write_text("unchanged")
            call(folder, "install", False)
            self.assertEqual(list(folder.iterdir()), [keep])
            other = Path(work) / "other"
            folder.rename(other)
            folder.symlink_to(other, target_is_directory=True)
            call(folder, "install", False)
            self.assertEqual(keep.read_text(), "unchanged")

    def test_refuse_unknown_release(self):
        with patch.object(lab.subprocess, "check_output", return_value="chatgpt-desktop 99.0-1"):
            with self.assertRaisesRegex(ValueError, "Ungeprüftes Paket"):
                lab.check_package()

    def test_refuse_unknown_archive(self):
        with tempfile.TemporaryDirectory() as work, patch.object(lab, "SYSTEM", Path(work)), \
                patch.object(lab.subprocess, "check_output", return_value="chatgpt-desktop " + lab.RELEASE):
            lab.output(lab.SYSTEM / "resources/linux-package-metadata.json", {
                "version":lab.RELEASE.split("-")[0], "codexAppBrand":"chatgpt", "codexBuildFlavor":"prod"})
            (lab.SYSTEM / "ChatGPT").write_bytes(b"unknown")
            with self.assertRaisesRegex(ValueError, "Prüfsumme"):
                lab.check_package()

    @unittest.skipUnless(os.environ.get("GPT_UI_TEST_IMAGE") == "1", "Needs installed package and 5 GB temporary space")
    def test_real_lab_lifecycle(self):
        with tempfile.TemporaryDirectory(prefix="Optimizer Test ") as work:
            root = Path(work) / "token-optimizer-lab"
            call(root, "install")
            image = root / "image"
            original = lab.sha(image / "original-webview.asar")
            self.assertEqual(original, lab.PIN[lab.WEB])
            web = image / "app" / lab.WEB
            preview = lab.sha(web)
            self.assertNotEqual(original, preview)
            inode = web.stat().st_ino
            call(root, "install")
            self.assertEqual(web.stat().st_ino, inode)
            call(root, "diagnose")
            call(root, "report")
            report = root / "profile/dashboard.json"
            self.assertEqual(json.loads(report.read_bytes())["runtime"], "codex")
            self.assertEqual(report.stat().st_mode & 0o777, 0o600)
            call(root, "dashboard-on")
            for binary in {str(lab.SYSTEM / "resources/codex"), os.getenv("GPT_UI_TEST_APP_SERVER")} - {None}:
                status = discover(root, binary)
                self.assertEqual(status["pluginId"], lab.NAME + "@token-optimizer-lab")
                self.assertIsNone(status["toolsError"])
                meta = status["tools"]["optimizer_dashboard"]["_meta"]
                self.assertEqual(meta["ui"]["visibility"], ["app"])
                self.assertEqual(meta["openai/ui"]["entrypoints"], [{"type":"global"},{"type":"thread"}])
                self.assertEqual(meta["ui"]["resourceUri"], status["resources"][0]["uri"])
            call(root, "uninstall", False)
            call(root, "dashboard-off")
            call(root, "rollback")
            self.assertEqual(lab.sha(web), original)
            call(root, "rollback")
            # Deliberately corrupt one private copy, never the host.
            web.write_bytes(b"broken")
            call(root, "diagnose", False)
            call(root, "repair")
            self.assertEqual(lab.sha(web), preview)
            foreign = image / "unexpected.txt"
            foreign.write_text("preserve")
            call(root, "uninstall", False)
            self.assertTrue(foreign.exists())
            foreign.unlink()
            call(root, "uninstall")
            call(root, "uninstall")
            self.assertFalse(image.exists())
            self.assertTrue(report.exists())
            lab.check_package()


if __name__ == "__main__":
    unittest.main()
