"""Private, synthetic per-launch data. No app, profile or network."""
import json
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import time
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import quality_feed as feed


class QualityFeedTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.archive = self.home / "webview.asar"
        now = time.time_ns() // 1_000_000
        self.sample = {"sessionId":"10000000-0000-7000-8000-000000000001",
                       "status":"ok", "contextTokens":1200, "contextWindow":10000, "totalTokens":5500,
                       "quality":{"score":83.0,"grade":"A","curve":"astra-proxy",
                                  "observedAtMs":now,"checkedAtMs":now},
                       "notes":"private-placeholder"}
        self.feed = feed.QualityFeed(self.sample)
        self.initial = self.feed.initialize(self.archive)

    def test_scoped_record_and_withdrawal(self):
        self.assertIsNone(json.loads(self.initial)[1])
        data = self.feed.publish(self.sample)
        self.assertEqual(len(data), 512)
        self.assertNotIn(b'private-placeholder', data)
        self.assertNotIn(self.sample["sessionId"].encode(), data)
        self.assertEqual(self.feed.path.read_bytes(), data)
        self.assertEqual(stat.S_IMODE(self.feed.path.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.feed.path.parent.stat().st_mode), 0o700)
        self.feed.publish({**self.sample, "status":"partial"})
        self.assertEqual(self.feed.path.read_bytes(), self.initial)

    def test_mismatch_and_wrong_time_do_not_publish(self):
        other = {**self.sample,"sessionId":"10000000-0000-7000-8000-000000000002"}
        with self.assertRaises(ValueError):
            self.feed.meta(other)
        with self.assertRaises(ValueError):
            self.feed.publish(other)
        with self.assertRaises(ValueError):
            self.feed.publish({**self.sample, "quality":{**self.sample["quality"],"checkedAtMs":1}})
        self.assertEqual(self.feed.path.read_bytes(), self.initial)

    def test_real_js_reader_rejects_other_threads_and_runs(self):
        raw = self.feed.publish(self.sample).decode()
        meta = self.feed.meta(self.sample).decode().split('content="')[1].split('"')[0]
        other = feed.QualityFeed(self.sample).meta(self.sample).decode().split('content="')[1].split('"')[0]
        script = """
        import assert from 'node:assert/strict'
        import {readFileSync} from 'node:fs'
        import {parseFeedMeta,connectScore} from './quality-feed.mjs'
        import {Sessions} from './events.mjs'
        const [id,meta,other,raw,empty] = JSON.parse(readFileSync(0,'utf-8'))
        assert.equal(parseFeedMeta(meta+'.'),null)
        const feed = parseFeedMeta(meta)
        assert.equal(await connectScore(feed,id+'0'),null)
        let active = raw
        globalThis.fetch = async (url, opts) => {
          assert.equal(url, '/token-optimizer-quality.json')
          assert.equal(opts.mode, 'same-origin')
          assert.equal(opts.redirect, 'error')
          assert.equal(opts.credentials, 'omit')
          return new Response(active)
        }
        const read = await connectScore(feed,id)
        const s = new Sessions()
        const file = await read()
        assert.equal(s.snapshot(id,file).quality.score,83)
        assert.equal(s.snapshot(id,file).totalTokens,undefined)
        const otherRead = await connectScore(parseFeedMeta(other),id)
        await assert.rejects(otherRead())
        active = empty
        assert.equal(await read(),null)
        active = raw.slice(0,200)
        await assert.rejects(read())
        """
        subprocess.run(["node","--input-type=module","-e",script],timeout=5,check=True,
                       cwd=HERE, input=json.dumps([self.sample["sessionId"],meta,other,raw,self.initial.decode()]),
                       text=True, env={"PATH":"/usr/bin:/bin","HOME":str(self.home),"CODEX_HOME":str(self.home/".codex")})

    def test_option_needs_existing_consent(self):
        result = subprocess.run([sys.executable,"-I","-B",str(HERE/"smoke.py"),"--root",str(self.home),
                                 "--wayland","--watch-quality"],capture_output=True,timeout=5)
        self.assertEqual(result.returncode, 2)
        self.assertIn(b"--read-quality", result.stderr)


if __name__ == '__main__':
    unittest.main()
