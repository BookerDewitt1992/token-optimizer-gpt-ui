"""Only synthetic local directories and in-process requests to the adapter."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import workspace_tools as w


A = "00000000-0000-7000-8000-000000000001"
B = "00000000-0000-7000-8000-000000000002"


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, HOME=str(self.home), CODEX_HOME=str(self.home / ".codex")))
        self.root = self.home / "Project – Test"
        self.root.mkdir(mode=0o700)
        self.ws = w.Workspace(self.root, A)

    def put(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode())
        path.chmod(0o600)
        return path

    def call(self, operation, **args):
        return json.loads(self.ws.handle("optimizer_" + operation, args))

    def contents(self, sample):
        start = 1
        full = []
        while start is not None:
            page = self.call("expand", ref=sample["ref"], start=start, limit=200)
            self.assertEqual(page["start"], start)
            self.assertLessEqual(len(page["text"]), w.MAX_PAGE)
            self.assertTrue(page["next"] is None or page["next"] > start)
            full.append(page["text"])
            start = page["next"]
        raw = "".join(full)
        self.assertEqual(len(raw.encode()), sample["bytes"])
        self.assertEqual(len(raw.splitlines()), sample["lines"])
        return raw

    def test_schemas_and_unknown_arguments(self):
        self.assertEqual({tool["name"] for tool in w.TOOLS}, {
            "optimizer_read", "optimizer_structure", "optimizer_search", "optimizer_compact", "optimizer_expand"})
        for tool in w.TOOLS:
            self.assertTrue(tool["annotations"]["readOnlyHint"])
            self.assertFalse(tool["inputSchema"]["additionalProperties"])
            with self.assertRaises(ValueError):
                self.ws.handle(tool["name"], {"session_id": B})
        with self.assertRaises(ValueError):
            self.call("run", command="echo untrusted")
        self.put("a.txt", "hello")
        for extra in ({"base": None}, {"base": [], "limit": 1}, {"start": False}, {"start": 2},
                      {"limit": 0}, {"limit": 201}, {"limit": "10"}, {"root": str(self.home)}):
            with self.assertRaises(ValueError):
                self.call("read", path="a.txt", **extra)
        for args in ({}, {"path": "a.txt", "text": "both"}, {"text": None}):
            with self.assertRaises(ValueError):
                self.call("compact", **args)

    def test_delta_explicit_old_version_and_atomic_save(self):
        old = "".join(f"name_{i:03} = {i}\n" for i in range(90))
        self.put("folder/a.py", old)
        first = self.call("read", path="folder/a.py")
        self.assertEqual(first["text"], old)
        self.assertEqual(first["mode"], "full")
        unchanged = self.call("read", path="folder/a.py", base=first["ref"])
        self.assertEqual(unchanged["mode"], "unchanged")
        self.assertNotIn("text", unchanged)
        new = old.replace("name_052 = 52", "name_052 = 120")
        self.put("new.py", new).replace(self.root/"folder/a.py")
        delta = self.call("read", path="folder/a.py", base=first["ref"])
        self.assertEqual(delta["mode"], "delta")
        self.assertIn("-name_052 = 52\n+name_052 = 120", delta["text"])
        self.assertEqual(self.contents(delta), new)
        self.assertEqual(self.contents(first), old)
        self.assertEqual(self.call("read", path="folder/a.py")["text"], new)

    def test_unreliable_or_large_delta_falls_back_to_new_text(self):
        for old, new in (("x\n", "y\n"), ("no newline", "new text"), ("abc\n"*2100, "q\n"*2100)):
            self.put("a.txt", old)
            before = self.call("read", path="a.txt")
            self.put("a.txt", new)
            after = self.call("read", path="a.txt", base=before["ref"])
            self.assertIn(after["mode"], {"page","full"})
            self.assertEqual(self.contents(after), new)

    def test_repeat_hint_on_consecutive_plain_full_reads_only(self):
        self.put("a.py", "sample = True\n")
        self.put("b.py", "sample = True\n")
        def read():
            return self.call("read", path="a.py")
        first = read()
        self.assertNotIn("hint", first)
        self.assertNotIn("hint", read())
        third = read()
        self.assertIn("base=" + first["ref"], third["hint"])
        self.assertEqual(first["text"], third["text"])
        for args in ({"path":"b.py"}, {"path":"a.py","base":first["ref"]}, {"path":"a.py","limit":1}):
            self.assertNotIn("hint", self.call("read", **args))
            self.assertNotIn("hint", read())
            self.assertNotIn("hint", read())
        self.put("a.py", "sample = False\n")
        self.assertNotIn("hint", read())
        self.assertNotIn("hint", read())
        with self.assertRaises(ValueError):
            self.call("read", path="missing.py")
        self.assertNotIn("hint", read())
        self.put("a.py", "x = 1\n" * 150)
        for _ in range(3):
            self.assertNotIn("hint", read())

    def test_pagination_mixed_utf8_crlf_missing_final_newline(self):
        sample = ("🐍" * 2048 + "\r\n" + "ö" * 4096 + "\n") * 7 + "letzte Zeile"
        self.put("Änderung.txt", sample)
        first = self.call("read", path="Änderung.txt")
        self.assertEqual(first["mode"], "page")
        self.assertEqual(self.contents(first), sample)
        self.assertEqual(self.call("read", path="Änderung.txt", start=15)["text"], "letzte Zeile")

    def test_references_are_per_thread_process_and_origin_and_expire(self):
        self.put("first.py", "alpha = 2\n")
        self.put("other.py", "alpha = 2\n")
        first = self.call("read", path="first.py")
        for sid in (A, B):
            other = w.Workspace(self.root, sid)
            with self.assertRaises(ValueError):
                other.handle("optimizer_expand", {"ref": first["ref"]})
        with self.assertRaises(ValueError):
            self.call("read", path="other.py", base=first["ref"])
        for i in range(w.MAX_REFS):
            self.call("compact", text=str(i))
        with self.assertRaises(ValueError):
            self.call("expand", ref=first["ref"])

    def test_structure_is_in_memory_only_and_never_executes_source(self):
        body = ("from pathlib import Path\n" + f"Path({str(self.root / 'side-effect')!r}).touch()\n"
                "class Fahrrad:\n    async def tour(self): return 3\n")
        self.put("fiction.py", body)
        result = self.call("structure", path="fiction.py")
        self.assertIn("3 class Fahrrad", result["text"])
        self.assertIn("4   async def Fahrrad.tour", result["text"])
        self.assertFalse(result["heuristic"])
        self.assertEqual(self.contents(result), body)
        self.assertFalse((self.root / "side-effect").exists())
        self.put("fiction.ts", "export interface Wheel { size: number }\nexport function move() { return 1 }\n")
        ts = self.call("structure", path="fiction.ts")
        self.assertTrue(ts["heuristic"])
        self.assertIn("Wheel", ts["text"])
        self.assertIn("move", ts["text"])
        for path in ("syntax.py", "raw.txt"):
            self.put(path, "def broken(:\n")
            with self.assertRaises(ValueError):
                self.call("structure", path=path)

    def test_search_benchmark_all_240_hits_recoverable(self):
        rows = [f"target observation for input number {i:03} in the current sequence" for i in range(1,121)]
        paths = ["red.txt", "blue.txt"]
        for path in paths:
            self.put(path, "\n".join(rows) + "\n")
        search = self.call("search", paths=paths, query="target")
        expected = "".join(f"{p}:{i}:{row}\n" for p in paths for i,row in enumerate(rows,1))
        self.assertEqual(len(expected.encode()), 18144)
        self.assertEqual(self.contents(search), expected)
        self.assertEqual(search["lines"], 240)
        self.assertEqual([(g["start"],g["count"]) for g in search["files"]], [(1,120),(121,120)])
        self.assertLess(len(json.dumps(search).encode()), len(expected.encode()))
        hidden = self.call("expand", ref=search["ref"], start=121 + 53, limit=1)
        self.assertEqual(hidden["text"], "blue.txt:54:" + rows[53] + "\n")
        self.put("blue.txt", "changed after search")
        subset = self.call("expand", ref=search["ref"], query="number 054", limit=1)
        self.assertEqual(subset["lines"], 2)
        self.assertEqual(subset["next"], 2)
        self.assertEqual(self.contents(subset), "".join(p + ":54:" + rows[53] + "\n" for p in paths))
        self.assertEqual(self.contents(search), expected)

    def test_search_is_literal_and_fails_as_a_unit(self):
        self.put("a.txt", "abc\n.*\nABC\n")
        self.assertEqual(self.call("search", paths=["a.txt"], query=".*")["lines"], 1)
        self.assertEqual(self.call("search", paths=["a.txt"], query="ABC")["lines"], 1)
        empty = self.call("search", paths=["a.txt"], query="missing")
        self.assertEqual(self.contents(empty), "")
        for paths in (["a.txt","absent.txt"], ["a.txt","a.txt"], [], ["a.txt",None], "a.txt"):
            with self.assertRaises(ValueError):
                self.call("search", paths=paths, query="abc")
        self.put("many.txt", "a\n" * 24000)
        with self.assertRaises(ValueError):
            self.call("search", paths=["many.txt"], query="a")

    def test_compact_keeps_diagnostic_and_exact_log(self):
        report = "scan item\n"*70 + "ERROR: missing part 843\n" + "scan item\n"*70 + "exit code 1\n"
        self.put("build.log", report)
        for request in ({"path": "build.log"}, {"text": report}):
            summary = self.call("compact", **request)
            self.assertEqual(summary["mode"], "summary")
            self.assertIn("ERROR: missing part 843", summary["text"])
            self.assertIn("exit code 1", summary["text"])
            self.assertEqual(self.contents(summary), report)
        with patch.object(w.build_output_compress, "compress", return_value="All fine"):
            rescue = self.call("compact", text=report)
            self.assertIn("missing part 843", rescue["text"])
            self.assertIn("exit code 1", rescue["text"])

    def test_unsafe_roots_and_replacement(self):
        link = self.home/"redirect"
        link.symlink_to(self.root, target_is_directory=True)
        for path,sid in ((self.home,A), (Path("/"),A), (link,A), (Path("."),A), (self.root,"*")):
            with self.assertRaises(ValueError):
                w.Workspace(path,sid)
        ref = self.call("compact", text="sample")["ref"]
        self.root.rename(self.home/"old")
        self.root.mkdir()
        with self.assertRaises(ValueError):
            self.call("expand", ref=ref)

    def test_files_are_validated_before_exposing_any_bytes(self):
        other = self.home/"outside.txt"
        other.write_text("outside")
        (self.root/"link.txt").symlink_to(other)
        (self.root/"redirect").symlink_to(self.home, target_is_directory=True)
        os.link(other, self.root/"alias.txt")
        os.mkfifo(self.root/"pipe.txt")
        self.put("oversize.txt", "abc\n" * 33000)
        self.put("long.txt", "a" * 4097)
        self.put("insecure.txt", "public").chmod(0o666)
        for name in (".git/settings.txt", "auth.json", "subfolder/credentials.txt", ".env.txt", "data.db"):
            self.put(name, "no")
        for name in ("", "pipe.txt", "link.txt", "redirect/outside.txt", "alias.txt", str(other),
                     "../outside.txt", "oversize.txt", "insecure.txt", "long.txt", ".git/settings.txt",
                     "auth.json", "subfolder/credentials.txt", ".env.txt", "data.db"):
            with self.assertRaises(ValueError) as error:
                self.call("read", path=name)
            self.assertNotIn("outside", str(error.exception))

    def test_untrusted_or_sensitive_content_is_rejected_before_sampling(self):
        for value in ("line\x00break", "line\x1b[34m", "api_key = 'fictional'",
                      "password: fictional", "Bearer " + "A1" * 16):
            self.put("example.py", "a = 1\n" * 300 + value)
            for op, args in (("read", {"path":"example.py","limit":1}), ("structure", {"path":"example.py"}),
                             ("compact", {"text":value}), ("search", {"paths":["example.py"],"query":"a"})):
                with self.assertRaises(ValueError) as error:
                    self.call(op, **args)
                self.assertNotIn(value, str(error.exception))
        self.assertFalse(self.ws._records)


if __name__ == "__main__":
    unittest.main()
