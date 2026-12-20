"""Private, synthetic per-launch data. No app, profile or network."""
import io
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

    def test_select_requires_separate_explicit_unique_list(self):
        sid = self.sample["sessionId"]
        self.assertEqual(feed.selected_ids(io.BytesIO(json.dumps([sid]).encode())), [sid])
        for value in (None, sid, [], [sid, sid], [sid, "*"], [sid, None], [sid + " "],
                      [sid[:-1] + str(i) for i in range(5)]):
            with self.assertRaises(ValueError):
                feed.selected_ids(io.BytesIO(json.dumps(value).encode()))
        for opts in ([], ["--wayland","--read-quality"], ["--wayland","--probe"], ["--components"]):
            result = subprocess.run([sys.executable,"-I","-B",str(HERE/"smoke.py"),"--root",str(self.home),
                                     "--watch-selected",*opts],input=b"[]",capture_output=True,timeout=5)
            self.assertEqual(result.returncode, 2)
            self.assertIn(b"--watch-selected", result.stderr)

    def test_selected_slots_are_independent_and_authenticated(self):
        a = {**self.sample, "toolCalls":17,"checkpoints":3}
        b = {**self.sample, "sessionId":a["sessionId"][:-1] + "2", "toolCalls":2,
             "quality":{**a["quality"],"score":77}}
        ids = [sample["sessionId"] for sample in (a,b)]
        live = feed.QualityFeed.selected(io.BytesIO(json.dumps(ids).encode()))
        self.assertEqual(live.size, 1024)
        live.initialize(self.home/"selected.asar")
        live.publish(a, 0)
        both = live.publish(b, 1)
        only_b = live.publish(None, 0)
        self.assertEqual(only_b[512:], both[512:])
        self.assertNotIn(b'private-placeholder',both)
        for sid in ids:
            self.assertNotIn(sid.encode(), both + live.meta(None))
        with self.assertRaises(ValueError):
            live.publish(a, 1)
        with self.assertRaises(ValueError):
            live.publish({**b,"toolCalls":True}, 1)
        self.assertEqual(live.path.read_bytes(), only_b)
        meta = live.meta(None).decode().split('content="')[1].split('"')[0]
        script = """
        import assert from 'node:assert/strict'
        import {readFileSync} from 'node:fs'
        import {parseFeedMeta,connectScore} from './quality-feed.mjs'
        const [[a,b], meta, both, onlyB] = JSON.parse(readFileSync(0,'utf-8'))
        const feed = parseFeedMeta(meta)
        assert.equal(parseFeedMeta(feed.ids[0] + '.' + meta), null)
        const readA = await connectScore(feed, a), readB = await connectScore(feed, b)
        assert.equal(await connectScore(feed, b.slice(0,-1)+'3'),null)
        let body = both
        globalThis.fetch = async () => new Response(body)
        const [left,right] = await Promise.all([readA(),readB()])
        assert.equal(left.quality.score,83)
        assert.equal(left.toolCalls,17)
        assert.equal(left.checkpoints,3)
        assert.equal(right.quality.score,77)
        assert.equal(right.toolCalls,2)
        body = onlyB
        assert.equal(await readA(),null)
        assert.deepEqual(await readB(),right)
        body = both.slice(512) + both.slice(0,512)
        await assert.rejects(readA())
        await assert.rejects(readB())
        """
        subprocess.run(["node","--input-type=module","-e",script],timeout=5,check=True,
                       cwd=HERE, input=json.dumps([ids,meta,both.decode(),only_b.decode()]),text=True,
                       env={"PATH":"/usr/bin:/bin","HOME":str(self.home),"CODEX_HOME":str(self.home/".codex")})


if __name__ == '__main__':
    unittest.main()
