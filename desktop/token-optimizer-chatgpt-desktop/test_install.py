"""Lifecycle and official plugin discovery. Only temporary, owned lab directories."""
import fcntl
import io
import json
import os
from pathlib import Path
import selectors
import struct
import subprocess
import sys
import tempfile
import time
import tomllib
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import install as lab
import smoke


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
            sample = root / "profile/projects/Demo"
            sample.mkdir(parents=True)
            (sample / "main.py").write_text("print('preview-only')\n")
            sid = "00000000-0000-7000-8000-000000000001"
            exported = subprocess.check_output(
                [sys.executable, "-I", "-B", lab.HERE / "install.py", "workspace-config", "--root", root,
                 "--project", "Demo"], input=json.dumps([sid]), text=True, timeout=60)
            self.assertNotIn(sid, exported)
            setup = tomllib.loads(exported)["mcp_servers"]["optimizer_workspace"]
            query = {"jsonrpc":"2.0", "id":1, "method":"tools/call",
                     "params":{"name":"optimizer_read", "arguments":{"path":"main.py"}, "_meta":{"threadId":sid}}}
            response = subprocess.check_output([setup["command"],*setup["args"]], input=json.dumps(query)+"\n",
                                               env=lab.profile_env(root), text=True, timeout=10)
            self.assertIn("preview-only", json.loads(response)["result"]["content"][0]["text"])
            self.assertFalse((root / "profile/.codex/config.toml").exists())
            call(root, "report")
            report = root / "profile/dashboard.json"
            data = json.loads(report.read_bytes())
            self.assertEqual(data["runtime"], "codex")
            self.assertEqual(data["version"], json.loads((lab.REPO / lab.CODEX_MANIFEST).read_bytes())["version"])
            self.assertEqual(report.stat().st_mode & 0o777, 0o600)
            call(root, "dashboard-on")
            self.assertIn("bereits aktuell", call(root, "update-renderer"))
            self.assertEqual(web.stat().st_ino, inode)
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


class PreviewStatus(unittest.TestCase):
    def test_quality_reads_closed_lab_before_quota_process_touches_its_index(self):
        order = []
        with patch.object(lab, "check_package"), patch.object(lab, "check_engine"), \
                patch.object(lab, "verify_lab", return_value={"mode":"preview"}), \
                patch.object(lab, "PIN", {}), patch.object(lab.renderer, "assets", return_value={}), \
                patch.object(lab.renderer, "verify"), patch.object(sys, "stdout", io.StringIO()), \
                patch.object(smoke, "startup_quality", side_effect=lambda root: order.append("quality")), \
                patch.object(smoke, "read_startup_limits", side_effect=lambda root, **kw: order.append("limits")), \
                patch.object(smoke, "sandbox", side_effect=RuntimeError("stop before launch")):
            for enabled in (False, True):
                order.clear()
                with self.assertRaisesRegex(RuntimeError, "stop before launch"):
                    smoke.run(Path("/unused"), True, True, startup_dir="/unused",
                              read_quality=enabled, read_limits=True)
                self.assertEqual(order, ["quality","limits"] if enabled else ["limits"])

    def test_quality_retry_only_during_an_already_authorized_quota_read(self):
        order = []
        root = Path('/unused')
        with patch.object(smoke, 'read_startup_limits', return_value=None) as read, \
                patch.object(smoke, 'startup_quality', return_value={'verified':True}) as score:
            self.assertEqual(smoke.startup_values(root, True, True), ({'verified':True}, None))
            read.assert_called_once_with(root)
            score.assert_called_once_with(root)

        def quota(root, *, while_ready):
            order.append('open')
            while_ready()
            order.append('close')
            return {'week':{}}

        for outcome in (None, {'verified':True}):
            order.clear()
            def sample(root):
                order.append('quality')
                return outcome if len(order) > 1 else None
            with patch.object(smoke, 'read_startup_limits', side_effect=quota) as read, \
                    patch.object(smoke, 'startup_quality', side_effect=sample):
                self.assertEqual(smoke.startup_values(Path('/unused'), True, False), (None, None))
                read.assert_not_called()
                order.clear()
                self.assertEqual(smoke.startup_values(Path('/unused'), True, True), (outcome, {'week':{}}))
                self.assertEqual(order, ['quality','open','quality','close'])
                read.assert_called_once()

    def test_quality_meta_is_bounded_and_excludes_ids_and_file_details(self):
        sample = {"sessionId":"12345678-1000-7000-8000-000000000001",
                  "contextTokens":1200,"contextWindow":5000,"totalTokens":10000,
                  "quality":{"score":83,"grade":"A","curve":"astra-proxy","observedAtMs":12345},
                  "notes":"private"}
        html = lab.renderer.quality_meta(sample)
        self.assertNotIn(sample["sessionId"].encode(), html)
        self.assertNotIn(b"private", html)
        self.assertEqual(lab.renderer.quality_meta(None),b"")
        for field, value in (("grade","'"), ("curve", "<script>"), ("score", True), ("score", float("inf"))):
            with self.assertRaises(ValueError):
                lab.renderer.quality_meta({**sample,"quality":{**sample["quality"],field:value}})

    def test_startup_pin_requires_explicit_binding_and_is_never_replaced(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "profile/.codex").mkdir(parents=True)
            anchor = root / "profile/Tokenstand.json"
            anchor.write_bytes(b"synthetic fixture\n")
            anchor.chmod(0o600)
            pin = root / ".quality-anchor"
            with patch("metrics.startup_quality",return_value={"verified":True}) as read, \
                    patch.object(lab.renderer,"quality_meta"):
                self.assertIsNone(smoke.startup_quality(root))
                read.assert_not_called()
                self.assertTrue(smoke.startup_quality(root,bind=True))
                self.assertEqual(pin.stat().st_mode & 0o777, 0o600)
                expected = lab.sha(anchor)
                self.assertEqual(json.loads(pin.read_bytes()),expected)
                anchor.write_bytes(b"other")
                read.reset_mock()
                self.assertIsNone(smoke.startup_quality(root,bind=True))
                read.assert_not_called()
                self.assertEqual(json.loads(pin.read_bytes()),expected)
                smoke.startup_quality(root)
                read.assert_called_with(root / "profile/.codex",expected_anchor=expected)

    def test_quota_markup_contains_only_fixed_numeric_fields(self):
        quota = {"week":{"percentUsed":25,"observedAtMs":1234,"resetsAtMs":None,
                         "detail":"private"},"accountId":"private"}
        self.assertEqual(lab.renderer.quota_meta(quota),
                         b'<meta name="token-optimizer-limits" content="[null,[25,null,1234]]">')
        self.assertEqual(lab.renderer.quota_meta(None),b"")
        for bad in (True, -1, float("nan"), float("inf"), '<script>'):
            quota["week"]["percentUsed"] = bad
            with self.assertRaises(ValueError):
                lab.renderer.quota_meta(quota)

    def test_network_opt_in_is_required_for_quota(self):
        self.assertNotIn("--share-net", smoke.sandbox("/example",False))
        with patch.object(smoke, "read_startup_limits") as read:
            for args in (["--read-limits"], ["--read-limits","--components"], ["--read-limits","--wayland"],
                         ["--bind-quality","--wayland"], ["--read-quality"], ["--read-quality","--wayland","--probe"]):
                with patch.object(sys, "argv", ["smoke.py","--root","/unused",*args]), \
                        patch.object(sys, "stderr", io.StringIO()), self.assertRaises(SystemExit) as exc:
                    import runpy
                    runpy.run_path(str(lab.HERE / "smoke.py"), run_name="__main__")
                self.assertEqual(exc.exception.code, 2)
            read.assert_not_called()

    def test_only_fixed_labels_are_printed(self):
        source = b'private example\nrendererWindowVisible=true\nrendererWindowVisible=true\n' \
                 b'prefix "token-optimizer: home in viewport" example\n' \
                 b'"token-optimizer: unknown sample"\n"token-optimizer: thread in viewport"\n'
        with patch.object(smoke.subprocess, "Popen") as run, patch.object(sys, "stdout", io.StringIO()) as out:
            process = run.return_value.__enter__.return_value
            process.stdout = io.BytesIO(source)
            process.wait.return_value = 0
            smoke.interactive(["example"], {})
            self.assertEqual(out.getvalue().splitlines(), ["window visible", "home in viewport", "thread in viewport"])

    def test_integrity_warning_stops_preview(self):
        with patch.object(smoke.subprocess, "Popen") as run, patch.object(sys, "stdout", io.StringIO()) as out:
            process = run.return_value.__enter__.return_value
            process.stdout = io.BytesIO(b"example ASAR integrity error\n")
            with self.assertRaisesRegex(ValueError, "Integrit"):
                smoke.interactive(["example"], {})
            process.terminate.assert_called_once()
            self.assertEqual(out.getvalue(), "integrity warning\n")


class RendererUpdate(unittest.TestCase):
    """Small valid synthetic archives, no installed assets or desktop processes."""

    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name) / "token-optimizer-lab"
        self.root.mkdir(mode=0o700)
        self.image = self.root / "image"
        self.marker = self.root / ".token-optimizer"
        lab.output(self.marker, {"format": lab.MARK})
        self.report = self.root / "profile/dashboard.json"
        lab.output(self.report, {"test":True})
        (self.root / "profile/.codex").mkdir()
        self.enterContext(patch.dict(os.environ, lab.profile_env(self.root)))
        lab.output(lab.registration(self.root), {"test":"keep"})
        self.backend = self.image / "marketplace/backend.py"
        self.backend.parent.mkdir(parents=True)
        self.backend.write_text("# synthetic")
        lab.output(self.image / lab.PLUGIN / lab.CODEX_MANIFEST, {"name":lab.NAME,"version":lab.engine_version()})
        (self.image / lab.ADAPTER).mkdir(parents=True)
        for name in ("metrics.py","publish.py","compact_hooks.py","handoff.py","dashboard.py"):
            (self.image / lab.ADAPTER / name).write_text("# previous")
        self.web = self.image / "app" / lab.WEB
        self.web.parent.mkdir(parents=True)
        self.host = self.image / "app/ChatGPT"
        self.host.write_bytes(b"synthetic host")
        self.backup = self.image / "original-webview.asar"
        index = b"<html><head></head><body></body></html>"
        info = {"offset":"0", "size":len(index), "integrity":lab.renderer.integrity(index)}
        header = json.dumps({"files":{"webview":{"files":{
            "index.html":info, "assets":{"files":{}}
        }}}}).encode()
        padding = bytes(-len(header) % 4)
        size = len(header) + len(padding) + 8
        self.backup.write_bytes(struct.pack("<4I", 4, size, size - 4, len(header)) + header + padding + index)
        lab.renderer.build(self.backup, self.web, {lab.renderer.BAND:b"old"})
        self.web.chmod(0o600)
        self.manifest = self.image / "manifest.json"
        lab.output(self.manifest, {"format":lab.MARK, "root":str(self.root), "mode":"preview",
                                  "release":lab.RELEASE, "files":lab.inventory(self.image)})
        self.enterContext(patch.object(lab, "PIN", {lab.WEB:lab.sha(self.backup), "ChatGPT":lab.sha(self.host)}))
        self.package = self.enterContext(patch.object(lab, "check_package"))
        self.assets = {lab.renderer.BAND:b"new"}
        self.enterContext(patch.object(lab.renderer, "assets", return_value=self.assets))

    def update(self):
        return lab.change(self.root, "update-renderer")

    def test_only_renderer_and_manifest_change_then_noop(self):
        keep = (self.host, self.backup, self.backend, self.report, lab.registration(self.root))
        before = [(p.stat().st_ino, p.read_bytes()) for p in keep]
        self.update()
        self.package.assert_called_once()
        self.assertEqual([(p.stat().st_ino, p.read_bytes()) for p in keep], before)
        self.assertEqual(self.web.stat().st_mode & 0o777, 0o600)
        self.assertTrue(all(p.stat().st_nlink == 1 for p in keep))
        self.assertEqual(lab.verify_lab(self.root)["mode"], "preview")
        lab.renderer.verify(self.web, self.assets)
        inode = self.web.stat().st_ino
        with patch.object(lab.renderer, "build", side_effect=AssertionError):
            self.assertIn("bereits aktuell", self.update())
        self.assertEqual(self.web.stat().st_ino, inode)

    def test_refresh_measurements_only_by_specific_action(self):
        self.update()
        adapter = self.image / lab.ADAPTER
        self.assertEqual((adapter / "metrics.py").read_text(), "# previous")
        before = lab.inventory(self.root)
        renderer_inode = self.web.stat().st_ino
        lab.change(self.root, "update-adapter")
        self.assertEqual(self.web.stat().st_ino, renderer_inode)
        for name in lab.ADAPTER_FILES:
            self.assertEqual((adapter / name).read_bytes(), (lab.HERE / name).read_bytes())
        after = lab.inventory(self.root)
        self.assertEqual({name for name in after if after[name] != before.get(name)},
                         {"image/manifest.json", *(str(Path("image") / lab.ADAPTER / name)
                           for name in lab.ADAPTER_FILES)})
        self.assertIn("bereits aktuell", lab.change(self.root, "update-adapter"))

    def test_stale_engine_rejects_partial_updates_and_diagnosis(self):
        before = lab.inventory(self.root)
        with patch.object(lab, "engine_version", return_value="9.99.99"):
            for action in ("diagnose", "update-adapter", "update-renderer", "install"):
                with self.assertRaisesRegex(ValueError, "repair"):
                    lab.change(self.root, action)
            with self.assertRaisesRegex(ValueError, "repair"):
                lab.report(self.root)
        self.assertEqual(lab.inventory(self.root), before)

    def test_running_preview_holds_shared_lock(self):
        with self.marker.open("rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
            with patch.object(sys, "argv", ["install.py", "update-renderer", "--root", str(self.root)]):
                old = os.umask(0o077)
                try:
                    with self.assertRaises(BlockingIOError):
                        lab.main()
                finally:
                    os.umask(old)
        self.package.assert_not_called()

    def test_wrong_version_original_or_missing_image(self):
        data = json.loads(self.manifest.read_bytes())
        for field, value in (("release", "unknown"), ("mode", "original")):
            self.manifest.write_text(json.dumps({**data, field:value}))
            with self.assertRaises(ValueError):
                self.update()
        self.image.rename(self.root / "unused")
        with self.assertRaises(ValueError):
            self.update()
        self.package.assert_not_called()

    def test_corruption_external_links_and_false_manifest(self):
        external = self.root / "outside"
        for path in (self.manifest, self.web, self.backup, self.backend):
            external.hardlink_to(path)
            with self.assertRaisesRegex(ValueError, "Hardlink"):
                self.update()
            external.unlink()
        self.backup.write_bytes(b"incorrect backup")
        with self.assertRaisesRegex(ValueError, "Abweichende Dateien"):
            self.update()
        data = json.loads(self.manifest.read_bytes())
        data["files"][self.backup.name][0] = lab.sha(self.backup)
        self.manifest.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "Originalbackup"):
            self.update()

    def test_failed_build_restores_original_files(self):
        before = lab.inventory(self.root)

        def partial(source, target, assets):
            target.write_bytes(b"partial")
            raise OSError("no space")

        with patch.object(lab.renderer, "build", side_effect=partial), self.assertRaises(OSError):
            self.update()
        self.assertEqual(lab.inventory(self.root), before)
        self.assertEqual(self.web.stat().st_nlink, 1)

    def test_failed_second_rename_restores_old_image(self):
        before = lab.inventory(self.root)
        rename = Path.rename

        def fail_second(path, target):
            if path.name == "next" and target == self.image:
                raise OSError("rename failed")
            return rename(path, target)

        with patch.object(Path, "rename", fail_second), self.assertRaisesRegex(OSError, "rename failed"):
            self.update()
        self.assertEqual(lab.inventory(self.root), before)
        self.assertEqual(self.web.stat().st_nlink, 1)


if __name__ == "__main__":
    unittest.main()
