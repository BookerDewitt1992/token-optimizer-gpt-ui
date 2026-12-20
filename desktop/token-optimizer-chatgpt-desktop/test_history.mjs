import test from 'node:test'
import assert from 'node:assert/strict'
import { UsageHistory } from './history.mjs'
import { Sessions } from './events.mjs'

const now = 1780000000000
const day = 86400000
const id = n => '12345678-1000-7000-8000-' + String(n).padStart(12, '0')
const A = id(1), B = id(2)
const sample = { contextTokens:1500, contextWindow:5000, totalTokens:10000, inputTokens:9000,
  cachedInputTokens:2300, outputTokens:1000, reasoningOutputTokens:120 }

class Storage {
  data = new Map()
  get length() { return this.data.size }
  key(i) { return [...this.data.keys()][i] ?? null }
  getItem(key) { return this.data.get(key) ?? null }
  setItem(key, value) { this.data.set(key, String(value)) }
  removeItem(key) { this.data.delete(key) }
}

test('Explicit opt-in, single-thread numeric schema, no other metadata or imported measurements', () => {
  const storage = new Storage()
  const history = new UsageHistory(storage)
  assert.equal(history.enabled(), false)
  assert.equal(history.enable('true'), false)
  assert.equal(history.save(A, sample, now), false)
  assert.equal(history.read(A, now), null)
  assert.equal(storage.length, 0)
  assert.equal(history.enable(true), true)
  const source = { ...sample, sessionId:A, branch:'private', working:true, fiveHour:{percentUsed:5},
    lastEventAtMs:now, toolCalls:3, story:'private', url:'private', toJSON() { throw Error() } }
  assert.equal(history.save(A, source, now + 5), true)
  const expected = { ...sample, observedAtMs:now }
  const key = [...storage.data.keys()].find(k => k.endsWith(A))
  assert.deepEqual(JSON.parse(storage.getItem(key)), expected)
  assert.equal(history.save(B, source, now + 5), false)
  assert.equal(history.save(A, { ...source, fromFile:true }, now + 5), false)
  assert.equal(history.read(B, now + 5), null)
  assert.deepEqual(new UsageHistory(storage).read(A, now + 5), expected)
  assert.equal(storage.length, 2)
  for (const k of storage.data.keys()) assert.equal(history.ownsKey(k), true)
  for (const k of [null, {}, 'token-optimizer.gpt-ui.v1', A]) assert.equal(history.ownsKey(k), false)
})

test('Two windows share opt-in and delete only their history, with independent thread keys', () => {
  const storage = new Storage()
  storage.setItem('token-optimizer.gpt-ui.v1', 'prefs')
  const first = new UsageHistory(storage), second = new UsageHistory(storage)
  assert.equal(first.enable(true), true)
  assert.equal(second.enabled(), true)
  first.save(A, sample, now)
  second.save(B, { totalTokens:42 }, now + 1)
  first.save(A, { totalTokens:0 }, now + 2)
  assert.equal(second.read(A, now + 2).totalTokens, 0)
  assert.equal(first.read(B, now + 2).totalTokens, 42)
  assert.equal(storage.length, 4)
  assert.equal(second.clear(), true)
  assert.equal(first.read(A, now + 2), null)
  assert.equal(first.read(B, now + 2), null)
  assert.equal(first.enabled(), true)
  first.save(A, sample, now + 3)
  assert.equal(second.enable(false), true)
  assert.equal(first.enabled(), false)
  assert.equal(first.save(B, sample, now + 4), false)
  assert.deepEqual([...storage.data], [['token-optimizer.gpt-ui.v1', 'prefs']])
  assert.equal(first.enable(true), true)
  assert.equal(second.read(A, now + 4), null)
})

test('Only canonical IDs, nonnegative safe counts and nonempty snapshots', () => {
  const history = new UsageHistory(new Storage())
  history.enable(true)
  for (const bad of [null, 1, {}, A + '\n', '../' + A, 'not-a-thread']) {
    assert.equal(history.save(bad, sample, now), false)
    assert.equal(history.read(bad, now), null)
  }
  for (const bad of [null, [], {}, {contextWindow:5000}, {branch:'private'}, {contextTokens:null},
    {contextTokens:1, contextWindow:0}, ...[-1, 0.5, 2 ** 54, NaN, Infinity, '0', true, {}].map(
      n => ({...sample, totalTokens:n}))]) assert.equal(history.save(A, bad, now), false)
  assert.equal(history.read(A, now), null)
  assert.equal(history.save(A, {contextTokens:0}, now), true)
  assert.deepEqual(history.read(A, now), {contextTokens:0, contextWindow:null, totalTokens:null,
    inputTokens:null, cachedInputTokens:null, outputTokens:null, reasoningOutputTokens:null, observedAtMs:now})
})

test('Compaction explicitly invalidates context even when a window has no other counters', () => {
  const history = new UsageHistory(new Storage())
  history.enable(true)
  history.save(A, sample, now)
  assert.equal(history.save(A, {...sample, contextTokens:null}, now + 1), true)
  assert.deepEqual(history.read(A, now + 1), {...sample, contextTokens:null, observedAtMs:now + 1})
  assert.equal(history.save(A, sample, now), false)
  history.save(B, sample, now)
  assert.equal(history.read(B, now).totalTokens, sample.totalTokens)
  assert.deepEqual(history.read(A, now + 1), {...sample, contextTokens:null, observedAtMs:now + 1})
  history.save(B, {contextTokens:null}, now + 2)
  assert.equal(history.read(B, now + 2), null)
})

test('Compacting in a second window invalidates stale live context across remounts', () => {
  const storage = new Storage()
  const first = new UsageHistory(storage), second = new UsageHistory(storage)
  const live = new Sessions(), remote = new Sessions()
  const owner = {location:{origin:'app://-'}}
  function notify(sessions, method, params, at) {
    const data = {type:'mcp-notification',hostId:'local',method,params:{threadId:A,...params}}
    assert.ok(sessions.receive({source:owner,origin:owner.location.origin,ports:[],data}, owner, at))
  }
  function usage(n, at) {
    notify(live, 'thread/tokenUsage/updated', {tokenUsage:{
      modelContextWindow:5000, last:{totalTokens:n}, total:{totalTokens:10000}
    }}, at)
  }
  first.enable(true)
  usage(1500, now)
  first.save(A, live.snapshot(A), now)
  first.save(B, sample, now)
  notify(remote, 'thread/compacted', {turnId:'one'}, now + 1)
  second.save(A, remote.snapshot(A), now + 1)
  const after = live.snapshot(A, null, first.read(A, now + 2))
  assert.equal(after.contextPercent, null)
  assert.equal(first.save(A, live.snapshot(A), now + 2), false)
  assert.equal(first.read(B, now + 2).contextTokens, 1500)
  usage(300, now + 3)
  assert.equal(first.save(A, live.snapshot(A), now + 3), true)
  assert.equal(remote.snapshot(A, null, second.read(A, now + 3)).contextPercent, 6)
})

test('An overlapping save must not overwrite a newer observation from another window', () => {
  const storage = new Storage()
  const first = new UsageHistory(storage), second = new UsageHistory(storage)
  first.enable(true)
  first.save(A, sample, now)
  const get = storage.getItem.bind(storage)
  storage.getItem = key => {
    const raw = get(key)
    if (key.endsWith(A)) {
      storage.getItem = get
      second.save(A, {totalTokens:500}, now + 2)
    }
    return raw
  }
  assert.equal(first.save(A, {totalTokens:100}, now + 1), false)
  assert.equal(second.read(A, now + 2).totalTokens, 500)
})

test('Discard observations cleared by opt-out or account change during a read', () => {
  const storage = new Storage()
  const first = new UsageHistory(storage), second = new UsageHistory(storage)
  const get = storage.getItem.bind(storage)
  for (const optOut of [false, true]) {
    first.enable(true)
    first.save(A, sample, now)
    let reads = 0
    storage.getItem = key => {
      const raw = get(key)
      if (key.endsWith(A) && ++reads === 2) {
        storage.getItem = get
        if (optOut) second.enable(false)
        else second.clear()
      }
      return raw
    }
    assert.equal(first.read(A, now + 1), null)
    assert.equal(first.enabled(), !optOut)
    assert.equal(storage.length, optOut ? 0 : 1)
  }
})

test('Expired observations free quota before saving a different thread', () => {
  const storage = new Storage()
  const history = new UsageHistory(storage)
  history.enable(true)
  history.save(A, sample, now)
  const set = storage.setItem.bind(storage)
  storage.setItem = (key, value) => {
    if (storage.length >= 2 && !storage.data.has(key)) throw Error('quota')
    set(key, value)
  }
  assert.equal(history.save(B, sample, now + day), true)
  assert.equal(history.read(A, now + day), null)
  assert.equal(history.read(B, now + day).totalTokens, 10000)
})

test('Keep the 32 latest observations and expire on access after exactly 24 hours', () => {
  const storage = new Storage()
  const history = new UsageHistory(storage)
  history.enable(true)
  for (let i = 1; i <= 32; i++) history.save(id(i), sample, now + i)
  history.save(A, sample, now + 33)
  history.save(id(33), sample, now + 34)
  assert.equal(storage.length, 33)
  assert.equal(history.read(B, now + 34), null)
  assert.equal(history.read(A, now + 34).observedAtMs, now + 33)
  assert.equal(history.read(A, now + 32 + day).observedAtMs, now + 33)
  assert.equal(storage.length, 3)
  assert.equal(history.read(A, now + 33 + day), null)
  assert.equal(history.read(id(33), now + 34 + day), null)
  assert.equal(storage.length, 1)
})

test('Reject out-of-order observations and invalid timestamps, never refresh the age on read', () => {
  const history = new UsageHistory(new Storage())
  history.enable(true)
  history.save(A, {...sample, usageAtMs:now, lastEventAtMs:now + 1}, now + 1)
  for (const observedAtMs of [0, -1, now - day, now - 1, now + 2, NaN, 0.1, '100']) {
    assert.equal(history.save(A, {totalTokens:1, observedAtMs}, now + 1), false)
  }
  assert.equal(history.read(A, now + day - 1).observedAtMs, now)
  assert.equal(history.read(A, now + day), null)
})

test('Tampered records are discarded without returning private fields or touching other keys', () => {
  const storage = new Storage()
  const history = new UsageHistory(storage)
  history.enable(true)
  history.save(A, sample, now)
  history.save(B, sample, now)
  const key = [...storage.data.keys()].find(k => k.endsWith(A))
  const row = {...sample, observedAtMs:now}
  for (const raw of ['{', 'null', '[]', '{}', 'x'.repeat(10000), JSON.stringify({...row, branch:'private'}),
    JSON.stringify({...row, observedAtMs:now + 1}), JSON.stringify({...row, observedAtMs:now - day}),
    JSON.stringify({...row, inputTokens:'7'}), JSON.stringify({...row, contextTokens:{}}),
    JSON.stringify({...row, cachedInputTokens:-1}), JSON.stringify({...row, ['__proto__']:{}})]) {
    storage.setItem(key, raw)
    assert.equal(history.read(A, now), null)
    assert.equal(storage.getItem(key), null)
    assert.deepEqual(history.read(B, now), row)
  }
})

test('Missing storage, denied access, quota and deletion errors do not break rendering', () => {
  const fail = () => { throw Error('unavailable') }
  for (const storage of [null, undefined, {getItem:fail, removeItem:fail, get length() { fail() }}]) {
    const history = new UsageHistory(storage)
    assert.equal(history.enabled(), false)
    assert.equal(history.enable(true), false)
    assert.equal(history.enable(false), false)
    assert.equal(history.clear(), false)
    assert.equal(history.read(A, now), null)
    assert.equal(history.save(A, sample, now), false)
  }
  const storage = new Storage()
  const history = new UsageHistory(storage)
  history.enable(true)
  history.save(A, sample, now)
  storage.setItem = fail
  assert.equal(history.save(B, sample, now), false)
  assert.deepEqual(history.read(A, now), {...sample, observedAtMs:now})
  storage.removeItem = fail
  assert.equal(history.clear(), false)
  assert.equal(history.enable(false), false)
})
