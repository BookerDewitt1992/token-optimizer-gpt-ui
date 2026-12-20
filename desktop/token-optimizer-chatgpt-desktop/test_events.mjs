import test from 'node:test'
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { isId, Sessions, visibleLimit } from './events.mjs'

const A = '12345678-1000-7000-8000-000000000001'
const B = '12345678-1000-7000-8000-000000000002'
const now = 1780000000000
const owner = { location: { origin: 'app://-' } }
const message = (method, params) => ({
  source: owner, origin: owner.location.origin, ports: [],
  data: { type:'mcp-notification', hostId:'local', method, params }
})
const tokens = (threadId, context=1250, total=10000) => message('thread/tokenUsage/updated', {
  threadId, turnId:'turn-1', tokenUsage:{
    modelContextWindow:5000, last:{ totalTokens:context, cachedInputTokens:100 },
    total:{ totalTokens:total, inputTokens:total - 1000, cachedInputTokens:1200,
      outputTokens:1000, reasoningOutputTokens:20 }
  }
})
const limit = (primary, secondary=null, limitId='codex') =>
  message('account/rateLimits/updated', {rateLimits:{limitId, primary, secondary}})
const five = { windowDurationMins:300, usedPercent:103.5, resetsAt:now / 1000 + 300 }
const week = { windowDurationMins:10080, usedPercent:18.25, resetsAt:now / 1000 + 10080 }

test('Only explicit canonical IDs, same window, origin, no ports, local notifications', () => {
  const sessions = new Sessions()
  const msg = tokens(A)
  for (const id of [null, 1, [], {}, '', '../' + A, A + '\n', 'chat-id']) {
    assert.equal(isId(id), false)
    assert.equal(sessions.receive(tokens(id), owner), false)
    assert.deepEqual(sessions.snapshot(id), {})
  }
  for (const patches of [{source:null}, {source:{location:owner.location}}, {origin:'https://remote.invalid'},
    {origin:''}, {ports:[{}]}, {ports:undefined}, {data:null}, {data:{...msg.data,hostId:'remote'}},
    {data:{...msg.data,type:'mcp-request'}}, {data:{...msg.data,method:'thread/compact/start'}}]) {
    assert.equal(sessions.receive({...msg, ...patches}, owner), false)
  }
  assert.equal(sessions.snapshot(A).totalTokens, undefined)
  assert.equal(sessions.receive(msg, owner), true)
})

test('Parallel threads separate usage, metadata, work state and user text', () => {
  const sessions = new Sessions()
  const secret = 'never included'
  sessions.receive(message('thread/started', {thread:{
    id:B, sessionId:A, createdAt:now / 1000, gitInfo:{branch:'feat/Ä', url:secret}, preview:secret
  }}), owner, now)
  sessions.receive(message('turn/started', {threadId:A}), owner, now)
  sessions.receive(tokens(A), owner, now)
  sessions.receive(tokens(B, 0, 100000), owner, now)
  sessions.receive(message('turn/completed', {threadId:B}), owner, now)
  assert.equal(sessions.snapshot(A).working, true)
  assert.equal(sessions.snapshot(A).contextPercent, 25)
  assert.equal(sessions.snapshot(A).totalTokens, 10000)
  assert.equal(sessions.snapshot(A).cachedInputTokens, 1200)
  assert.equal(sessions.snapshot(B).contextPercent, 0)
  assert.equal(sessions.snapshot(B).totalTokens, 100000)
  assert.equal(sessions.snapshot(B).startedAtMs, now)
  assert.equal(sessions.snapshot(B).branch, 'feat/Ä')
  assert.equal(sessions.snapshot(B).working, false)
  assert.ok(!JSON.stringify(sessions.snapshot(B)).includes(secret))
})

test('Token updates never substitute cumulative totals for missing or invalid context', () => {
  const sessions = new Sessions()
  assert.equal(sessions.receive(message('thread/tokenUsage/updated', {threadId:A}), owner), false)
  for (const value of [-1, null, 2.5, NaN, Infinity, '100', 2 ** 54, {}, true]) {
    sessions.receive(tokens(A, value, value), owner)
    assert.equal(sessions.snapshot(A).contextTokens, null)
    assert.equal(sessions.snapshot(A).contextPercent, null)
    assert.equal(sessions.snapshot(A).totalTokens, null)
  }
  const msg = tokens(A)
  msg.data.params.tokenUsage.modelContextWindow = 0
  sessions.receive(msg, owner)
  assert.equal(sessions.snapshot(A).contextPercent, null)
})

test('Duplicate tool and compaction notifications, recovery on next token update', () => {
  const sessions = new Sessions()
  sessions.receive(tokens(A), owner, now)
  for (const type of ['commandExecution','fileChange','mcpToolCall','dynamicToolCall',
    'collabAgentToolCall','webSearch','imageView','imageGeneration']) {
    const event = message('item/completed', {threadId:A, turnId:'t1', item:{type, id:'id-' + type}})
    assert.equal(sessions.receive(event, owner, now), true)
    assert.equal(sessions.receive(event, owner, now), false)
  }
  for (const type of ['agentMessage', 'userMessage', 'functionCallOutput', 'reasoning']) {
    assert.equal(sessions.receive(message('item/completed', {threadId:A, item:{type,id:'other'}}), owner), false)
  }
  assert.equal(sessions.snapshot(A).toolCalls, 8)
  const item = {threadId:A, turnId:'t1', item:{type:'contextCompaction', id:'compact-1'}}
  assert.equal(sessions.receive(message('item/completed', item), owner, now), true)
  assert.equal(sessions.receive(message('thread/compacted', item), owner, now), false)
  assert.equal(sessions.snapshot(A).compactions, 1)
  assert.equal(sessions.snapshot(A).contextTokens, null)
  assert.equal(sessions.snapshot(A).contextPercent, null)
  assert.equal(sessions.snapshot(A).totalTokens, 10000)
  sessions.receive(tokens(A, 500), owner, now + 5)
  assert.equal(sessions.snapshot(A).contextPercent, 10)
})

test('Only Codex quota windows, explicit lengths, overage, expiry and account reset', () => {
  const sessions = new Sessions()
  sessions.receive(tokens(A), owner, now)
  sessions.receive(limit(week, five), owner, now)
  assert.equal(sessions.receive(limit(week, null, 'codex_other'), owner), false)
  assert.equal(sessions.snapshot(B).fiveHour.percentUsed, 103.5)
  assert.equal(sessions.snapshot(B).week.percentUsed, 18.25)
  const current = sessions.snapshot(A).fiveHour
  assert.equal(visibleLimit(current, now), current)
  assert.equal(visibleLimit(current, now + 300000), null)
  current.percentUsed = 0
  assert.equal(sessions.snapshot(A).fiveHour.percentUsed, 103.5)
  const old = {sessionId:A, status:'ok', fiveHour:sessions.snapshot(A).fiveHour}
  sessions.receive(limit({...five, windowDurationMins:15}), owner, now + 1)
  assert.equal(sessions.snapshot(A, old).fiveHour, null)
  sessions.receive(message('account/updated', {}), owner)
  assert.equal(sessions.snapshot(A).totalTokens, undefined)
  assert.equal(sessions.snapshot(A).week, undefined)
  assert.equal(sessions.snapshot(B).fiveHour, undefined)
})

test('An imported file cannot inject commands, malformed objects or private values', () => {
  const sessions = new Sessions()
  const attack = {toString:'not callable'}
  const file = {sessionId:A, status:'partial', cacheExpiresAtMs:now + 2000, contextPercent:85,
    quality:{score:74.4, grade:'<i>', topic:'private'}, branch:'<img>', token:'private',
    fiveHour:{percentUsed:10, resetsAtMs:attack}, lastEventAtMs:attack, working:'false',
    startedAtMs:attack, contextWindow:5000, contextTokens:500, totalTokens:attack,
    recommendation:'private', action:'private', checkpoints:1}
  const snap = sessions.snapshot(A, file)
  assert.equal(snap.fromFile, true)
  assert.equal(snap.quality.score, 74.4)
  assert.equal(snap.quality.grade, null)
  assert.equal(snap.checkpoints, 1)
  assert.equal(snap.contextPercent, 10)
  assert.equal(snap.cacheExpiresAtMs, undefined)
  for (const key of ['fiveHour', 'lastEventAtMs', 'working', 'startedAtMs', 'branch', 'totalTokens']) {
    assert.equal(snap[key], null)
  }
  assert.ok(!JSON.stringify(snap).includes('private'))
  assert.equal(sessions.snapshot(B, file).fromFile, false)
  for (const status of ['missing','ambiguous','unavailable','invalid',null]) {
    assert.equal(sessions.snapshot(A, {...file, status}).fromFile, false)
  }
})

test('File and live measurements merge by group without summing overlapping tool counts', () => {
  const sessions = new Sessions()
  const file = {sessionId:A, status:'ok', lastEventAtMs: now + 2, totalTokens:15000,
    working:false, contextTokens:1500, contextWindow:5000, toolCalls:15, compactions:3}
  sessions.receive(tokens(A), owner, now)
  sessions.receive(message('turn/started', {threadId:A}), owner, now + 3)
  sessions.receive(message('item/completed', {threadId:A,
    item:{type:'mcpToolCall',id:'id-1'}}), owner, now + 4)
  assert.equal(sessions.snapshot(A, file).working, true)
  assert.equal(sessions.snapshot(A, file).totalTokens, 15000)
  assert.equal(sessions.snapshot(A, file).toolCalls, 15)
  assert.equal(sessions.snapshot(A, file).contextPercent, 30)
  sessions.receive(message('thread/compacted', {threadId:A, turnId:'t2'}), owner, now + 5)
  assert.equal(sessions.snapshot(A, file).totalTokens, 15000)
  assert.equal(sessions.snapshot(A, file).contextPercent, null)
  sessions.receive(tokens(A, 500, 22000), owner, now + 6)
  assert.equal(sessions.snapshot(A, file).contextPercent, 10)
  assert.equal(sessions.snapshot(A, file).totalTokens, 22000)
  assert.equal(sessions.snapshot(A, file).lastEventAtMs, now + 6)
})

test('Real metrics.py CLI snapshot fits the renderer with a synthetic profile', () => {
  const home = mkdtempSync(join(tmpdir(), 'gpt-ui-event-'))
  try {
    const profile = join(home, '.codex')
    const temp = join(profile, 'sessions')
    mkdirSync(temp, {recursive:true})
    const data = [
      {type:'session_meta', payload:{id:A, git:{branch:'feature/test'}}},
      {type:'event_msg', timestamp:now / 1000, payload:{type:'token_count',
        info:{model_context_window:5000, total_token_usage:{total_tokens:18000},
          last_token_usage:{input_tokens:400, cached_input_tokens:200, output_tokens:100}}}},
      {type:'response_item', payload:{type:'function_call', arguments:'private'}}
    ]
    writeFileSync(join(temp, A + '.jsonl'), data.map(row => JSON.stringify(row)).join('\n') + '\n')
    const script = fileURLToPath(new URL('./metrics.py', import.meta.url))
    const result = execFileSync('python3', ['-I', '-B', script, A],
      {env:{HOME:home, CODEX_HOME:profile, PATH:'/usr/bin:/bin'}, timeout:5000, stdio:['ignore','pipe','pipe']})
    const snapshot = new Sessions().snapshot(A, JSON.parse(result))
    assert.equal(snapshot.fromFile, true)
    assert.equal(snapshot.branch, 'feature/test')
    assert.equal(snapshot.contextPercent, 10)
    assert.equal(snapshot.totalTokens, 18000)
    assert.equal(snapshot.toolCalls, 1)
    assert.equal(snapshot.lastEventAtMs, now)
    assert.ok(!result.includes('private'))
  } finally {
    rmSync(home, {recursive:true, force:true})
  }
})
