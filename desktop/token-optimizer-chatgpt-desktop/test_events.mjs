import test from 'node:test'
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { breakdown, isId, Sessions, visibleLimit } from './events.mjs'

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

test('Read and resume replies fill in only thread age and branch, preserving existing live data', () => {
  const sessions = new Sessions()
  const thread = {id:A,createdAt:now / 1000 - 20,updatedAt:now / 1000,status:{type:'idle'},
    gitInfo:{branch:'feature/session',url:'private'},preview:'private',turns:[{text:'private'}]}
  const reply = (method, t, patches) => ({...message(),data:{type:'mcp-response',hostId:'local',
    requestMethod:method,message:{id:5,result:{thread:t},...patches}}})
  sessions.receive(tokens(A),owner,now-30)
  for (const bad of [reply('thread/list',thread),reply('thread/read',thread,{error:{}}),
    reply('thread/read',{...thread,id:'invalid'}),reply('thread/resume',{...thread,createdAt:now / 1000 + 1}),
    reply(undefined,{...thread,turns:undefined}),reply(undefined,{...thread,status:null})]) {
    assert.equal(sessions.receive(bad,owner,now),false)
  }
  assert.ok(sessions.receive(reply(undefined,thread),owner,now))
  assert.ok(sessions.receive(reply('thread/resume',{...thread,gitInfo:{branch:'wrong'}}),owner,now))
  const snap = sessions.snapshot(A)
  assert.equal(snap.startedAtMs,now - 20_000)
  assert.equal(snap.branch,'feature/session')
  assert.equal(snap.lastEventAtMs,now-30)
  assert.equal(snap.totalTokens,10000)
  assert.equal(sessions.snapshot(B).branch,undefined)
  assert.ok(!JSON.stringify(snap).includes('private'))
})

test('Desktop pose reducer follows concurrent activities, not message content, preserving dwell times', () => {
  const sessions = new Sessions()
  const send = (method,params,t) => sessions.receive(message(method,{threadId:A,...params}),owner,now+t)
  const pose = t => sessions.pose(A,now+t)
  const start = (type,id,t,data={}) => send('item/started',{turnId:'one',item:{type,id,...data}},t)
  const end = (type,id,t) => send('item/completed',{turnId:'one',item:{type,id}},t)
  send('thread/started',{thread:{id:A,status:{type:'idle'}}},0)
  assert.equal(pose(100),'wake')
  assert.equal(pose(2100),'idle')
  send('turn/started',{turn:{id:'one',status:'inProgress'}},2500)
  assert.equal(pose(2500),'think')
  assert.ok(start('commandExecution','a',2550,{commandActions:[{type:'search',query:'private'}]}))
  assert.equal(pose(3000),'think')
  assert.equal(pose(4200),'read')
  assert.ok(start('collabAgentToolCall','b',4300))
  assert.equal(pose(6000),'lift')
  assert.ok(end('collabAgentToolCall','b',6100))
  assert.equal(pose(7800),'read')
  assert.ok(start('fileChange','c',8000))
  assert.equal(pose(10000),'type')
  assert.ok(end('commandExecution','a',10100))
  assert.equal(pose(12000),'type')
  assert.ok(end('fileChange','c',12050))
  assert.ok(start('agentMessage','d',12200,{text:'private'}))
  assert.equal(pose(14000),'write')
  assert.ok(end('agentMessage','d',14100))
  assert.equal(pose(15800),'think')
  assert.equal(start('userMessage','x',15801),false)
  assert.equal(start('agentMessage','d',15802),false)
  assert.equal(sessions.pose(B,now+15802),'idle')
  const snap = sessions.snapshot(A,null,null,now+15802)
  assert.equal(snap.toolCalls,3)
  assert.ok(!JSON.stringify(snap).includes('private'))
  assert.ok(start('contextCompaction','compaction',16000))
  assert.equal(pose(16000),'compact')
  assert.ok(send('thread/compacted',{turnId:'one'},16100))
  assert.equal(end('contextCompaction','compaction',16110),false)
  assert.equal(pose(16110),'think')
  assert.ok(send('turn/completed',{turn:{id:'one',status:'completed'}},17500))
  assert.equal(pose(17600),'done')
  assert.equal(pose(20000),'idle')
  assert.equal(pose(617500),'sleep')
})

test('Waiting flags are idempotent and clear on status changes, completion and account switch', () => {
  const sessions = new Sessions()
  const set = (status,t) => sessions.receive(message('thread/status/changed',{threadId:A,status}),owner,now+t)
  const snap = t => sessions.snapshot(A,null,null,now+t)
  for (const type of ['waitingOnApproval','waitingOnUserInput']) {
    assert.ok(set({type:'active',activeFlags:[type]},1))
    assert.ok(set({type:'active',activeFlags:[type]},2))
    assert.equal(snap(3).pose,'ask')
    assert.ok(set({type:'active',activeFlags:[]},4))
    assert.equal(snap(5).pose,'think')
  }
  const flags = ['waitingOnApproval','waitingOnUserInput']
  assert.ok(set({type:'active',activeFlags:flags},6))
  assert.equal(snap(6).waitingOn,'approval')
  assert.ok(set({type:'active',activeFlags:[flags[1]]},7))
  assert.equal(snap(7).waitingOn,'input')
  for (const bad of [null,{type:'active'},{type:'active',activeFlags:['fake']},{type:'untrusted'}]) {
    assert.equal(set(bad,8),false)
    assert.equal(snap(9).waitingOn,'input')
  }
  assert.equal(sessions.snapshot(B).waitingOn,undefined)
  assert.ok(set({type:'idle'},10))
  assert.equal(snap(10).waitingOn,null)
  assert.equal(snap(10).pose,'idle')
  assert.ok(set({type:'active',activeFlags:flags},11))
  sessions.receive(message('turn/completed',{threadId:A,turn:{id:'t',status:'failed'}}),owner,now+12)
  assert.equal(snap(12).waitingOn,null)
  assert.equal(snap(12).pose,'error')
  assert.equal(snap(4012).pose,'idle')
  assert.ok(set({type:'active',activeFlags:flags},4020))
  sessions.receive(message('account/updated',{}),owner,now+4021)
  assert.equal(snap(4021).pose,'idle')
  assert.equal(snap(4021).waitingOn,undefined)
})

test('Switched turns reject late completions, compactions, starts and old token reports', () => {
  const sessions = new Sessions()
  const send = (method,params,t) => sessions.receive(message(method,{threadId:A,...params}),owner,now+t)
  const turn = {id:'turn-1',startedAt:now/1000}
  assert.ok(send('turn/started',{turn},0))
  sessions.receive(tokens(A),owner,now+1)
  assert.ok(send('turn/completed',{turn:{...turn,status:'interrupted'}},100))
  assert.equal(sessions.pose(A,now+100),'stop')
  assert.ok(send('turn/started',{turn:{id:'next',startedAt:now/1000+1}},1000))
  assert.equal(sessions.pose(A,now+1000),'think')
  assert.equal(send('turn/completed',{turn},1001),false)
  assert.equal(send('turn/completed',{},1002),false)
  assert.equal(send('turn/started',{turn},1003),false)
  assert.equal(send('turn/started',{turn:{...turn,id:'earlier'}},1004),false)
  assert.equal(send('turn/started',{turn:{id:'future',startedAt:now/1000+3600}},1004),false)
  assert.equal(send('turn/completed',{turn:{id:'next',status:'inProgress'}},1004),false)
  assert.equal(send('thread/compacted',{turnId:turn.id},1005),false)
  assert.equal(send('item/completed',{turnId:turn.id,item:{id:'old',type:'fileChange'}},1006),false)
  assert.equal(sessions.receive(tokens(A,9999),owner,now+1007),false)
  const snap = sessions.snapshot(A,null,null,now+1008)
  assert.equal(snap.working,true)
  assert.equal(snap.contextTokens,1250)
  assert.equal(snap.toolCalls,undefined)
  assert.equal(snap.pose,'think')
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

test('A compaction compares the next new host observation only, never counts it as saved usage', () => {
  const sessions = new Sessions()
  const read = () => sessions.snapshot(A)
  const compact = (id,turnId) => sessions.receive(message('thread/compacted',{threadId:id,turnId}),owner,now+1)
  sessions.receive(tokens(A,4500),owner,now)
  assert.ok(compact(A,'compact-one'))
  sessions.receive(tokens(A,4500),owner,now+2)
  assert.equal(read().contextComparison,undefined)
  sessions.receive(tokens(B,1100,22000),owner,now+3)
  assert.equal(read().contextComparison,undefined)
  sessions.receive(tokens(A,1200,11000),owner,now+4)
  const change = {before:4500,after:1200,window:5000,at:now+1}
  assert.deepEqual(read().contextComparison,change)
  assert.equal(read().measuredSavings,undefined)
  assert.equal(sessions.snapshot(B).contextComparison,undefined)
  sessions.receive(tokens(A,2300,14000),owner,now+5)
  assert.deepEqual(read().contextComparison,change)
  assert.equal(sessions.snapshot(A,null,{observedAtMs:now+6,contextTokens:null}).contextComparison,undefined)
  sessions.receive(message('thread/compacted',{threadId:A,turnId:'compact-two'}),owner,now+7)
  assert.equal(read().contextComparison,undefined)
  sessions.receive(tokens(A,2400,16000),owner,now+8)
  assert.equal(read().contextComparison.after,2400)
  sessions.receive(message('account/updated',{}),owner,now+9)
  assert.equal(read().contextComparison,undefined)
})

test('Real host order keeps the last pre-compact call across the intermediate summary and size estimate', () => {
  const sessions = new Sessions()
  const emit = e => sessions.receive(e,owner,now)
  const read = () => sessions.snapshot(A)
  const item = {threadId:A,turnId:'turn-1',item:{type:'contextCompaction',id:'boundary'}}
  const sample = (n,total) => {
    const msg = tokens(A,n,total)
    msg.data.params.tokenUsage.modelContextWindow = 64000
    return msg
  }
  const estimate = sample(5673,52000)
  Object.assign(estimate.data.params.tokenUsage.last,{inputTokens:0,outputTokens:0})
  emit(sample(40000,40000))
  assert.ok(emit(message('item/started',item)))
  emit(sample(40000,40000))
  emit(sample(12000,52000))
  emit(estimate)
  assert.equal(read().contextTokens,null)
  emit(message('item/completed',item))
  emit(estimate)
  assert.equal(read().contextComparison,undefined)
  emit(sample(12000,64000))
  assert.deepEqual(read().contextComparison,{before:40000,after:12000,window:64000,at:now})
})

test('Failed tool streaks are local, bounded by turn and time, and ignore duplicate delivery', () => {
  const sessions = new Sessions()
  const read = (at=now) => sessions.snapshot(A,null,null,at)
  const end = (id,status='failed',turnId='attempt') => sessions.receive(message('item/completed',
    {threadId:A,turnId,item:{type:'commandExecution',id,status,command:'private',aggregatedOutput:'private'}}),owner,now)
  end('a')
  end('b')
  assert.equal(end('b'),false)
  assert.equal(read().failedAttempts,undefined)
  end('c')
  assert.equal(read().failedAttempts,3)
  assert.equal(sessions.snapshot(B,null,null,now).failedAttempts,undefined)
  assert.ok(!JSON.stringify(read()).includes('private'))
  assert.equal(read(now+120000).failedAttempts,undefined)
  end('d','completed')
  assert.equal(read().failedAttempts,undefined)
  end('e')
  end('f')
  end('g','failed','other')
  assert.equal(read().failedAttempts,undefined)
})

test('Reuse compares matched large inputs only and resets at a compaction', () => {
  const sessions = new Sessions()
  function read(input,cached,total) {
    const e = tokens(A,input+5,total)
    Object.assign(e.data.params.tokenUsage.last,{inputTokens:input,outputTokens:5,cachedInputTokens:cached})
    sessions.receive(e,owner,now)
    return sessions.snapshot(A)
  }
  assert.equal(read(2000,1600,5000).lastReuse,80)
  assert.equal(read(3000,300,8000).previousReuse,80)
  assert.equal(read(3000,300,8000).previousReuse,80)
  assert.equal(read(500,350,8600).previousReuse,null)
  assert.equal(read(500,550,9200).lastReuse,undefined)
  read(2500,1000,12000)
  sessions.receive(message('thread/compacted',{threadId:A,turnId:'one'}),owner,now)
  assert.equal(read(3200,0,18000).previousReuse,null)
})

test('An unknown baseline, a changed window or a counter reset cannot produce a comparison', () => {
  for (const fault of ['missing','window','reset','invalid']) {
    const sessions = new Sessions()
    if (fault !== 'missing') sessions.receive(tokens(A),owner,now)
    sessions.receive(message('thread/compacted',{threadId:A,turnId:'compact'}),owner,now+1)
    const next = tokens(A,600,fault === 'reset' ? 1000 : 11000)
    if (fault === 'window') next.data.params.tokenUsage.modelContextWindow = 9000
    if (fault === 'invalid') next.data.params.tokenUsage.last.totalTokens = null
    sessions.receive(next,owner,now+2)
    sessions.receive(tokens(A,800,12500),owner,now+3)
    assert.equal(sessions.snapshot(A).contextComparison,undefined)
  }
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

test('Launch quota requires a fresh read, never overrides host data and expires on reset', () => {
  const sessions = new Sessions()
  const weekOnly = [null,[25,now+60000,now]]
  for (const bad of [null, [], [null, {}], [null, [25,now-1,now]], [null,['25',null,now]],
      [null,[25,null,now+1]], [null,[25,null,now-120001]]]) {
    assert.equal(sessions.initializeLimits(bad,now),false)
  }
  assert.ok(sessions.initializeLimits(weekOnly,now))
  assert.equal(sessions.accountLimits().week.percentUsed,25)
  assert.equal(sessions.snapshot(A).fiveHour,null)
  assert.equal(visibleLimit(sessions.snapshot(A).week,now+60000,10080),null)
  sessions.receive(limit(week),owner,now+1)
  assert.equal(sessions.initializeLimits(weekOnly,now+2),false)
  assert.equal(sessions.snapshot(B).week.percentUsed,week.usedPercent)
  sessions.receive(message('account/updated',{}),owner,now+3)
  assert.deepEqual(sessions.accountLimits(),{})
})

test('Read reply on startup, Codex bucket priority, same account on Home, clear on account change', () => {
  const sessions = new Sessions()
  const result = {rateLimits:{limitId:'codex',primary:five},
    rateLimitsByLimitId:{codex:{primary:week},other:{limitId:'other',primary:five}}}
  const data = {type:'mcp-response',hostId:'local',message:{id:4,result}}
  const reply = patches => ({...message(),data:{...data,...patches}})
  assert.ok(sessions.receive(reply(),owner,now))
  assert.equal(sessions.accountLimits().week.percentUsed,week.usedPercent)
  assert.equal(sessions.snapshot(A).week.percentUsed,week.usedPercent)
  assert.equal(sessions.snapshot(B).fiveHour,null)
  assert.deepEqual(sessions.snapshot(null),{})
  for (const patches of [{requestMethod:'thread/read'},{hostId:'foreign'},
      {message:{id:4,result,error:{}}},{message:{result}},{message:{id:1,result:{rateLimits:{primary:five}}}},
      {message:{id:2,result:{rateLimits:{limitId:'other',primary:five}}}},
      {message:{id:3,result:{...result,rateLimitsByLimitId:{codex:{limitId:'other',primary:five}}}}}]) {
    assert.equal(sessions.receive(reply(patches),owner,now+1),false)
    assert.equal(sessions.snapshot(A).week.percentUsed,week.usedPercent)
  }
  const old = reply({requestMethod:'account/rateLimits/read',message:{id:'q',result:{rateLimits:{primary:five}}}})
  assert.ok(sessions.receive(old,owner,now+2))
  assert.equal(sessions.snapshot(A).fiveHour.percentUsed,five.usedPercent)
  sessions.receive(message('account/updated',{}),owner,now+3)
  assert.deepEqual(sessions.accountLimits(),{})
})

test('Weekly-only usage suppresses a prior 5h window and ends even without a reset date', () => {
  const sessions = new Sessions()
  sessions.receive(limit(five,week), owner, now)
  sessions.receive(limit({...week,resetsAt:null}), owner, now+1)
  const state = sessions.snapshot(A)
  assert.equal(state.fiveHour,null)
  assert.equal(visibleLimit(state.week,now+2,10080).percentUsed,18.25)
  assert.equal(visibleLimit(state.week,now+1+604800000,10080),null)
  assert.equal(visibleLimit({percentUsed:2},now,300),null)
})

test('Cache and reasoning are subcounts. Pressure follows the unrounded engine thresholds', () => {
  const sessions = new Sessions()
  const message = tokens(A)
  Object.assign(message.data.params.tokenUsage.last,{inputTokens:2100,outputTokens:399})
  sessions.receive(message, owner, now)
  const snap = sessions.snapshot(A)
  assert.equal(snap.contextTokens,2499)
  assert.equal(snap.reasoningOutputTokens,20)
  assert.equal(snap.totalTokens,10000)
  assert.deepEqual(breakdown(snap),{fresh:7800,hitRate:100*1200/9000,pressure:'Gering'})
  for (const [fill, expected] of [[50,'Mittel'],[70,'Hoch'],[80,'Sehr hoch'],[null,null]]) {
    assert.equal(breakdown({contextPercent:fill}).pressure,expected)
  }
  assert.equal(breakdown({inputTokens:0,cachedInputTokens:0}).hitRate,null)
  assert.equal(breakdown({inputTokens:50,cachedInputTokens:51}).fresh,null)
})

test('Stored numbers never restore limits, tools or stale fill after a compaction', () => {
  const sessions = new Sessions()
  const saved = {contextTokens:3000,contextWindow:5000,totalTokens:12345,observedAtMs:now,week,toolCalls:11}
  const snapshot = () => sessions.snapshot(A,null,saved)
  assert.equal(snapshot().contextPercent,60)
  assert.equal(snapshot().rememberedAtMs,now)
  assert.equal(snapshot().week,undefined)
  assert.equal(snapshot().toolCalls,undefined)
  assert.equal(sessions.snapshot(A,null,{...saved,sessionId:B}).contextPercent,null)
  sessions.receive(message('thread/compacted',{threadId:A,turnId:'one'}),owner,now+1)
  assert.equal(snapshot().contextPercent,null)
  assert.equal(snapshot().totalTokens,12345)
  sessions.receive(tokens(A,500),owner,now+2)
  assert.equal(snapshot().contextPercent,10)
  assert.equal(snapshot().rememberedAtMs,undefined)
})

const launch = [createHash('sha256').update(A).digest('hex'),1250,5000,10000,now,84,'A','astra-proxy']
const watched = {sessionId:A,status:'ok',contextTokens:1250,contextWindow:5000,totalTokens:10000,
  quality:{score:78,grade:'B',observedAtMs:now,checkedAtMs:now+5}}

test('Bound session facts follow only the current score and never add overlapping tool counts', () => {
  const sessions = new Sessions()
  const sample = {...watched, startedAtMs:now-60000, toolCalls:16, compactions:0, checkpoints:2,
    checkpointAtMs:now-10, measuredSavings:8000, estimatedSavings:6000}
  const read = (file=sample, time=now+5) => sessions.snapshot(A,file,null,time)
  sessions.receive(tokens(A),owner,now)
  sessions.receive(message('item/completed',{threadId:A,turnId:'turn-1',
    item:{type:'commandExecution',id:'cmd-99'}}),owner,now+1)
  const facts = read()
  for (const k of ['startedAtMs','toolCalls','compactions','checkpoints','checkpointAtMs']) assert.equal(facts[k],sample[k])
  assert.equal(facts.measuredSavings,undefined)
  assert.equal(facts.estimatedSavings,undefined)
  assert.equal(sessions.snapshot(B,sample,null,now+5).toolCalls,undefined)
  assert.equal(read({...sample, checkpoints:0}).checkpointAtMs,undefined)
  assert.equal(read({...sample, startedAtMs:now+6}).startedAtMs,undefined)
  assert.equal(read({...sample, toolCalls:'99'}).toolCalls,1)
  assert.equal(read(sample,now+30005).checkpoints,undefined)
  sessions.receive(tokens(A,1251),owner,now+6)
  assert.equal(read().toolCalls,1)
  assert.equal(read().checkpointAtMs,undefined)
})

test('A watched score never replaces token data and requires a fresh check and matching sample', () => {
  const sessions = new Sessions()
  const read = (file=watched, time=now+5) => sessions.snapshot(A,file,null,time)
  const snap = read({...watched,branch:'should-never-be-shown',inputTokens:12345,
    lastEventAtMs:now+5,week:{percentUsed:20}})
  assert.equal(snap.quality.score,78)
  for (const key of ['week','totalTokens','contextTokens','contextWindow','inputTokens','branch','lastEventAtMs']) {
    assert.equal(snap[key],undefined)
  }
  assert.equal(read(watched,now+4).quality,null)
  assert.equal(read(watched,now+30004).quality.checkedAtMs,now+5)
  assert.equal(read(watched,now+30005).quality,null)
  assert.equal(read({...watched,status:'partial'}).quality,null)
  assert.equal(read({...watched,status:'partial',quality:null}).quality,null)
  sessions.receive(tokens(A),owner,now+1)
  for (const key of ['contextTokens','contextWindow','totalTokens']) {
    const mismatch = read({...watched,[key]:watched[key]+1,lastEventAtMs:now+5})
    assert.equal(mismatch.quality,null)
    assert.equal(mismatch[key],watched[key])
  }
  assert.equal(read().quality.score,78)
  assert.equal(sessions.snapshot(A,watched,{sessionId:A,observedAtMs:now+2,contextTokens:null},now+5).quality,null)
  sessions.receive(message('thread/compacted',{threadId:A,turnId:'one'}),owner,now+2)
  assert.equal(read().quality,null)
  sessions.receive(tokens(A),owner,now+3)
  assert.equal(read().quality,null)
  assert.equal(read({...watched,quality:{...watched.quality,observedAtMs:now+4}}).quality.score,78)
})

test('Detaching a valid import cannot bring back launch quality, even mid-digest', async () => {
  for (const midDigest of [false,true]) {
    const sessions = new Sessions()
    sessions.initializeQuality(launch, now)
    const pending = sessions.matchQuality(A)
    if (!midDigest) assert.ok(await pending)
    assert.equal(sessions.snapshot(A,watched,null,now+5).quality.score,78)
    await pending
    assert.equal(sessions.snapshot(A).quality,undefined)
    assert.equal(await sessions.matchQuality(A),false)
  }
  const sessions = new Sessions()
  sessions.initializeQuality(launch, now)
  sessions.snapshot(B,{...watched,sessionId:B})
  sessions.snapshot(A,{...watched,status:'missing'})
  assert.ok(await sessions.matchQuality(A))
  assert.equal(sessions.snapshot(A).quality.score,84)
  sessions.snapshot(A,{sessionId:A,status:'partial',quality:null})
  assert.equal(sessions.snapshot(A).quality,undefined)
})

test('Launch quality matches only the approved active thread, never the home view or another chat', async () => {
  const sessions = new Sessions()
  assert.ok(sessions.initializeQuality(launch, now))
  assert.equal(await sessions.matchQuality(null),false)
  assert.equal(await sessions.matchQuality(B),false)
  assert.equal(sessions.snapshot(A).quality,undefined)
  assert.ok(await sessions.matchQuality(A))
  assert.equal(sessions.snapshot(A).quality.score,84)
  assert.equal(sessions.snapshot(A).quality.startup,true)
  assert.equal(sessions.snapshot(B).quality,undefined)
  assert.equal(sessions.snapshot(null).quality,undefined)
  assert.equal(sessions.snapshot(A).totalTokens,undefined)
  sessions.receive(tokens(A),owner,now+1)
  assert.equal(sessions.snapshot(A).quality.curve,'astra-proxy')
  sessions.receive(tokens(A,1400,13000),owner,now+2)
  sessions.receive(tokens(A),owner,now+3)
  assert.equal(sessions.snapshot(A).quality,undefined)
})

test('Older contradictory history hides launch quality only until matching live counters arrive', async () => {
  const baseline = {sessionId:A,contextTokens:1250,contextWindow:5000,totalTokens:10000}
  for (const change of [{contextTokens:1200},{contextWindow:4500},{totalTokens:9000},{contextTokens:null}]) {
    for (const offset of [-60000,0,1]) {
      const sessions = new Sessions()
      sessions.initializeQuality(launch, now)
      assert.ok(await sessions.matchQuality(A))
      const history = {...baseline,...change,observedAtMs:now+offset}
      const render = () => sessions.snapshot(A,null,history)
      assert.equal(render().quality,undefined)
      assert.equal(render().quality,undefined)
      sessions.receive(tokens(A),owner,now+2)
      assert.equal(render().quality?.score,offset < 0 ? 84 : undefined)
    }
  }
})

test('Live changes and compaction permanently invalidate a hidden or pending launch score', async () => {
  const history = {sessionId:A,contextTokens:1000,contextWindow:5000,totalTokens:9000,observedAtMs:now-60000}
  for (const event of [tokens(A,1200,10100),message('thread/compacted',{threadId:A,turnId:'one'})]) {
    for (const pending of [true,false]) {
      const sessions = new Sessions()
      sessions.initializeQuality(launch,now)
      const ready = sessions.matchQuality(A)
      sessions.receive(tokens(B,1400),owner,now)
      if (!pending) assert.ok(await ready)
      assert.equal(sessions.snapshot(A,null,history).quality,undefined)
      sessions.receive(event,owner,now+1)
      sessions.receive(tokens(A),owner,now+2)
      await ready
      assert.equal(sessions.snapshot(A,null,history).quality,undefined)
    }
  }
})

test('A pending digest cannot restore launch quality after logout, compaction or newer saved counters', async () => {
  for (const kind of ['account/updated','thread/compacted','stored']) {
    const sessions = new Sessions()
    sessions.initializeQuality(launch,now)
    const ready = sessions.matchQuality(A)
    if (kind !== 'stored') sessions.receive(message(kind,{threadId:A,turnId:'one'}),owner,now+1)
    await ready
    const stored = kind === 'stored' ? {contextTokens:null,observedAtMs:now+2} : null
    assert.equal(sessions.snapshot(A,null,stored).quality,undefined)
    assert.equal(await sessions.matchQuality(A),false)
  }
})

test('Invalid, stale and unsolicited startup fields fail closed', () => {
  for (const [i,value] of [[0,A],[1,6000],[2,0],[3,false],[4,now+1],[4,now-120001],[5,NaN],[5,101],
      [6,'<script>'],[7,'invalid'],[8,'extra']]) {
    const bad = launch.slice()
    bad[i] = value
    assert.equal(new Sessions().initializeQuality(bad,now),false)
  }
})

test('A proxy score is identified as such and expires on a later context', () => {
  const sessions = new Sessions()
  const file = {sessionId:A,status:'ok',quality:{score:88,observedAtMs:now,curve:'astra-proxy'}}
  assert.equal(sessions.snapshot(A,file).quality.curve,'astra-proxy')
  sessions.receive(tokens(A),owner,now+1)
  assert.equal(sessions.snapshot(A,file).quality,null)
  const resumed = {...file,contextTokens:1250,totalTokens:10000,contextWindow:5000}
  assert.equal(sessions.snapshot(A,resumed).quality.curve,'astra-proxy')
  assert.equal(sessions.snapshot(A,{...resumed,totalTokens:9950}).quality,null)
  file.quality = {score:54,curve:'untrusted',observedAtMs:now+2}
  assert.equal(sessions.snapshot(A,file).quality.curve,null)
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
