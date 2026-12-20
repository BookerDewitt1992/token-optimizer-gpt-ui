// Passive display adapter for the v2 schema shipped in 26.1215.40051.
// Neither received messages nor imported measurements authorize an action.
import { initialPose, reducePose } from '../token-optimizer-desktop/src/pose.ts'

export const isId = id => typeof id === 'string' && /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(id)
const count = n => Number.isSafeInteger(n) && n >= 0 ? n : null
const text = s => typeof s === 'string' && /^[\p{L}\p{N}_.\/-]{1,96}$/u.test(s) ? s : null
const epoch = s => count(s) && s < 253402300800 ? s * 1000 : null
const epochMs = ms => count(ms) && ms < 253402300800000 ? ms : null
const percentUsed = n => Number.isFinite(n) && n >= 0 ? n : null
const usageFields = ['totalTokens', 'inputTokens', 'outputTokens', 'cachedInputTokens', 'reasoningOutputTokens']
const sampleFields = ['contextTokens', 'contextWindow', 'totalTokens']
const tools = new Set(['commandExecution', 'fileChange', 'mcpToolCall', 'dynamicToolCall',
  'collabAgentToolCall', 'webSearch', 'imageView', 'imageGeneration'])
const methods = new Set(['thread/started', 'thread/status/changed', 'thread/tokenUsage/updated',
  'turn/started', 'turn/completed', 'item/started', 'item/completed', 'thread/compacted'])

// Host replies sometimes omit requestMethod. Only recognize an individual
// v2 Thread in that case, never scan lists or read turn contents.
function threadReply(m, now) {
  const reply = m.message, t = reply?.result?.thread
  if (!isId(t?.id) || reply.error != null || reply.id == null) return null
  if (m.requestMethod == null) {
    if (!Array.isArray(t.turns) || !epoch(t.updatedAt) || !validStatus(t.status)) return null
  } else if (!['thread/start','thread/read','thread/resume'].includes(m.requestMethod)) return null
  const startedAtMs = epoch(t.createdAt)
  return startedAtMs && startedAtMs <= now ? { id:t.id, startedAtMs, branch:text(t.gitInfo?.branch) } : null
}

function validStatus(status) {
  return ['idle','notLoaded','systemError'].includes(status?.type) ||
    (status?.type === 'active' && Array.isArray(status.activeFlags) && status.activeFlags.length <= 2 &&
      status.activeFlags.every(flag => flag === 'waitingOnApproval' || flag === 'waitingOnUserInput'))
}

function motion(record, now, type, fields) {
  record.motion = reducePose(record.motion, {type,...fields}, now)
}

function working(record, now, active, flags = []) {
  const {live} = record
  live.working = active
  record.workingAt = now
  if (!active) {
    record.items.clear()
    if (record.motion.compacting) motion(record, now, 'compact-end')
  }
  motion(record, now, 'working-changed', {working:active})
  const approval = flags.includes('waitingOnApproval'), input = flags.includes('waitingOnUserInput')
  if (approval !== !!record.motion.permissions) motion(record, now, approval ? 'permission-open' : 'permission-closed')
  if (input !== !!record.motion.questions) motion(record, now, input ? 'question-open' : 'question-closed')
  live.waitingOn = approval ? 'approval' : input ? 'input' : null
}

function threadStatus(record, now, status) {
  const active = status.type === 'active'
  working(record, now, active, active ? status.activeFlags : [])
  if (status.type === 'systemError') motion(record, now, 'turn-complete', {reason:'error'})
}

// Only retain a bounded set of item IDs and fixed activity labels. No tool
// arguments, paths, prompts, output, or approval requests enter pose state.
function activityOf(item) {
  if (item.type === 'agentMessage' || item.type === 'plan') return 'text'
  if (item.type === 'reasoning') return 'thinking'
  if (item.type === 'collabAgentToolCall') return 'Agent'
  if (item.type === 'webSearch' || item.type === 'imageView') return 'Read'
  if (item.type === 'commandExecution') {
    const actions = item.commandActions
    if (Array.isArray(actions) && actions.length && actions.length <= 32 &&
        actions.every(a => ['read','listFiles','search'].includes(a?.type))) return 'Read'
  }
  return 'Tool'
}

function activeItem(record, now) {
  // Restore the previous activity when two tools finish out of order.
  const active = [...record.items.values()].at(-1) ?? 'thinking'
  if (active === 'thinking' || active === 'text') motion(record, now, active)
  else motion(record, now, 'tool-call', {tool:active})
}

// Use only completion status and the coarse tool family. The renderer
// never needs a command, argument, path or response body to spot retries.
function observeResult(record, item, turn, now) {
  const prior = record.failure
  record.failure = null
  if (!turn || item.status !== 'failed' || !tools.has(item.type)) return
  const consecutive = prior && prior.turn === turn && prior.type === item.type &&
    now >= prior.at && now - prior.at < 120000
  record.failure = {turn, type:item.type, at:now, count:consecutive ? prior.count + 1 : 1}
}

function observeReuse(record, usage) {
  const input = count(usage.last.inputTokens), cached = count(usage.last.cachedInputTokens)
  const total = count(usage.total.totalTokens), window = count(usage.modelContextWindow)
  const prior = record.reuse
  if (!input || cached == null || cached > input || !total || !window) {
    record.reuse = null
    return
  }
  if (prior?.total === total && prior.input === input && prior.cached === cached && prior.window === window) return
  const rate = 100 * cached / input
  const comparable = prior && total > prior.total && prior.window === window &&
    input >= 1024 && prior.input >= 1024
  record.reuse = {input,cached,total,window,rate,previous:comparable ? prior.rate : null}
}

function baseline(live) {
  return live.contextTokens > 0 && live.contextTokens <= live.contextWindow && live.totalTokens > 0
    ? {tokens:live.contextTokens, window:live.contextWindow, total:live.totalTokens} : null
}

function rememberEvent(record, tag) {
  if (record.seen.size >= 2048) record.seen.delete(record.seen.values().next().value)
  record.seen.add(tag)
}

function itemSignal(method, p, turn, prior) {
  const compact = method === 'thread/compacted' || p.item?.type === 'contextCompaction'
  const tool = tools.has(p.item?.type)
  if (!compact && !tool && !['plan','agentMessage','reasoning'].includes(p.item?.type)) return null
  const key = compact ? turn : text(p.item.id)
  if (!key) return null
  // The legacy thread/compacted and the new item both refer to a turn.
  const tag = compact ? 'compact:' + turn : 'item:' + (turn ?? '') + ':' + key
  if (prior?.seen.has(tag)) return null
  if (method === 'item/started') {
    if (!turn || prior?.completed === turn || prior?.items.has(tag) || (compact && prior?.motion.compacting) ||
        (!compact && (!prior?.live.working || prior.items.size >= 64))) return null
  } else if (!compact && !tool && !prior?.items.has(tag)) return null
  return {compact,tool,tag}
}

function limit(bucket, minutes, now) {
  const part = [bucket?.primary, bucket?.secondary].find(v =>
    v?.windowDurationMins === minutes && percentUsed(v.usedPercent) !== null)
  return part ? { percentUsed: part.usedPercent, resetsAtMs: epoch(part.resetsAt), observedAtMs: now } : null
}

// On resume the app can deliver a read result before the first usage
// notification. Inspect only the two documented quota fields. Do not retain
// the response, its id, account metadata, credits, or any unrelated payload.
function quotaReply(m) {
  const method = 'account/rateLimits/read'
  if (m.requestMethod != null && m.requestMethod !== method) return null
  const reply = m.message
  if (!reply || reply.error != null || reply.id == null) return null
  const data = reply.result
  if (!data || !Object.hasOwn(data, 'rateLimits')) return null
  const buckets = data.rateLimitsByLimitId
  if (buckets != null && (Array.isArray(buckets) || typeof buckets !== 'object')) return null
  const selected = buckets && Object.hasOwn(buckets, 'codex') ? buckets.codex : data.rateLimits
  if (!selected || (selected.limitId != null && selected.limitId !== 'codex')) return null
  if (m.requestMethod == null && selected.limitId !== 'codex' && !buckets?.codex) return null
  return selected
}

export function visibleLimit(v, now, minutes) {
  if (percentUsed(v?.percentUsed) === null) return null
  if (v.resetsAtMs != null) return epochMs(v.resetsAtMs) > now ? v : null
  // An absent reset must not keep an old observation alive indefinitely.
  return epochMs(v.observedAtMs) && v.observedAtMs <= now &&
    now < v.observedAtMs + minutes * 60_000 ? v : null
}

export function breakdown(s) {
  const input = count(s.inputTokens), cached = count(s.cachedInputTokens)
  const reuse = input != null && cached != null && input >= cached
  const fill = s.contextPercent
  // Same thresholds as _measure/audit.py::_degradation_band. This is
  // context pressure, not the resource health score of the full engine.
  return {
    fresh: reuse ? input - cached : null,
    hitRate: reuse && input > 0 ? 100 * cached / input : null,
    pressure: !Number.isFinite(fill) ? null : fill < 50 ? 'Gering' : fill < 70 ? 'Mittel'
      : fill < 80 ? 'Hoch' : 'Sehr hoch'
  }
}

// JSON files are untrusted even after the user picks a matching filename.
// Accept only known scalar fields. Use counts to derive fill, never an
// unverified percentage, reminder text, action or cache TTL from the file.
function fromMeasurement(file, id) {
  if (file?.sessionId !== id || !['ok', 'partial'].includes(file.status)) return null
  const saved = { status: file.status, branch: text(file.branch),
    working: typeof file.working === 'boolean' ? file.working : null,
    contextWindow: count(file.contextWindow) || null, contextTokens: count(file.contextTokens) }
  for (const k of [...usageFields, 'compactions', 'toolCalls', 'checkpoints', 'measuredSavings', 'estimatedSavings']) {
    saved[k] = count(file[k])
  }
  for (const k of ['lastEventAtMs', 'startedAtMs', 'checkpointAtMs']) saved[k] = epochMs(file[k])
  const q = file.quality
  saved.quality = Number.isFinite(q?.score) && q.score >= 0 && q.score <= 100
    ? { score:q.score, grade:['S','A','B','C','D','F'].includes(q.grade) ? q.grade : null,
        curve:['astra-proxy','proxy'].includes(q.curve) ? q.curve : null,
        observedAtMs:epochMs(q.observedAtMs) } : null
  for (const k of ['fiveHour', 'week']) {
    const v = file[k]
    saved[k] = percentUsed(v?.percentUsed) !== null && (v.resetsAtMs == null || epochMs(v.resetsAtMs))
      ? { percentUsed:v.percentUsed, resetsAtMs:epochMs(v.resetsAtMs), observedAtMs:epochMs(v.observedAtMs) } : null
  }
  return saved
}

// In the watched export token counts only identify a sample. The file
// cannot replace live counters or extend the age of an old measurement.
function watchedQuality(saved, checked, values, record, now) {
  const at = epochMs(checked)
  const q = saved.quality
  if (saved.status !== 'ok' || !q || !at || at > now || now - at >= 30_000 ||
      !q.observedAtMs || q.observedAtMs > at ||
      q.observedAtMs <= (record?.compactedAt ?? 0)) return null
  if (sampleFields.some(k => !(saved[k] > 0) || (values[k] != null && saved[k] !== values[k]))) return null
  if (values.usageAtMs && values.contextTokens == null) return null
  return { ...q, checkedAtMs:at }
}

export class Sessions {
  #threads = new Map()
  #limits = null
  #launch = null

  initializeQuality(data, now = Date.now()) {
    if (this.#launch || !Array.isArray(data) || data.length !== 8) return false
    const [key, contextTokens, contextWindow, totalTokens, observedAtMs, score, grade, curve] = data
    if (typeof key !== 'string' || !/^[a-f0-9]{64}$/.test(key) ||
        ![contextTokens,contextWindow,totalTokens].every(n => count(n) > 0) || contextTokens > contextWindow ||
        !epochMs(observedAtMs) || observedAtMs > now || now - observedAtMs > 120000 ||
        !Number.isFinite(score) || score < 0 || score > 100 || !['S','A','B','C','D','F'].includes(grade) ||
        ![null,'proxy','astra-proxy'].includes(curve)) return false
    this.#launch = { key, contextTokens, contextWindow, totalTokens,
      quality:{score, grade, curve, observedAtMs, startup:true} }
    return true
  }

  async matchQuality(id) {
    const pending = this.#launch
    if (!pending || !isId(id) || pending.id) return false
    try {
      const bytes = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(id))
      const key = Array.from(new Uint8Array(bytes), n => n.toString(16).padStart(2,'0')).join('')
      if (this.#launch !== pending || pending.key !== key) return false
      if (pending.replaced?.has(id)) {
        this.#launch = null
        return false
      }
      pending.id = id
      return true
    } catch { return false }
  }

  #replaceLaunch(id) {
    const start = this.#launch
    if (!start) return
    if (start.id === id) this.#launch = null
    else if (!start.id) {
      // The digest may still be pending when a file is selected or
      // detached. Do not revive the initial grade when it resolves.
      start.replaced ??= new Set()
      start.replaced.add(id)
      if (start.replaced.size > 32) this.#launch = null
    }
  }

  #checkLaunch(id, live, values = live) {
    const start = this.#launch
    if (!start || (start.id && start.id !== id)) return false
    const differs = sample => sampleFields.some(k => sample[k] != null && sample[k] !== start[k])
    // Check live data separately, even if a stored row masks its counters
    // or the thread digest is still pending.
    if (live.compactions || differs(live)) {
      this.#replaceLaunch(id)
      return false
    }
    // A persisted row predating startup can be stale on resume. Hide the
    // grade alongside conflicting data, but allow a matching live replay.
    if (values.rememberedAtMs && (values.contextTokens == null || differs(values))) {
      if (values.rememberedAtMs >= start.quality.observedAtMs) this.#replaceLaunch(id)
      return false
    }
    return start.id === id
  }

  initializeLimits(values, now = Date.now()) {
    if (this.#limits || !Array.isArray(values) || values.length !== 2) return false
    const [fiveHour, week] = values.map((entry,i) => {
      if (!Array.isArray(entry) || entry.length !== 3) return null
      const [percentUsed, resetsAtMs, observedAtMs] = entry
      if (!epochMs(observedAtMs) || observedAtMs > now || now - observedAtMs > 120000) return null
      return visibleLimit({percentUsed,resetsAtMs,observedAtMs},now,i ? 10080 : 300)
    })
    if (!fiveHour && !week) return false
    this.#limits = { at:Math.max(fiveHour?.observedAtMs ?? 0, week?.observedAtMs ?? 0), fiveHour, week }
    return true
  }
  accountLimits() {
    const active = this.#limits
    if (!active) return {}
    return {fiveHour:active.fiveHour && {...active.fiveHour},week:active.week && {...active.week}}
  }
  #record(id, now) {
    const record = this.#threads.get(id) ?? { live:{}, seen:new Set(), items:new Map(), motion:initialPose(now) }
    this.#threads.delete(id)
    if (this.#threads.size >= 32) this.#threads.delete(this.#threads.keys().next().value)
    this.#threads.set(id, record)
    return record
  }

  pose(id, now = Date.now()) {
    const record = this.#threads.get(id)
    if (!record) return 'idle'
    motion(record, now, 'tick', {now})
    return record.motion.pose
  }

  // Reject other frames, MessagePorts, remote hosts and unrelated message types.
  receive(event, owner, now = Date.now()) {
    if (event.source !== owner || event.origin !== owner.location.origin || event.ports?.length !== 0) return false
    const m = event.data
    if (m?.hostId !== 'local') return false
    if (m.type === 'mcp-response') {
      const thread = threadReply(m, now)
      if (thread) {
        const {live} = this.#record(thread.id, now)
        // A resume is not a new activity or a change of branch.
        live.startedAtMs ??= thread.startedAtMs
        live.branch ??= thread.branch
        return true
      }
      const bucket = quotaReply(m)
      if (!bucket) return false
      const fiveHour = limit(bucket,300,now), week = limit(bucket,10080,now)
      if (!fiveHour && !week) return false
      this.#limits = { at:now, fiveHour, week }
      return true
    }
    if (m.type !== 'mcp-notification') return false
    const { method, params: p } = m
    if (method === 'account/updated' || method === 'account/login/completed') {
      this.#threads.clear()
      this.#launch = null
      this.#limits = null
      return true
    }
    if (method === 'account/rateLimits/updated') {
      const bucket = p?.rateLimits
      if (!bucket || typeof bucket !== 'object' || Array.isArray(bucket) ||
          (bucket.limitId != null && bucket.limitId !== 'codex')) return false
      this.#limits = { at:now, fiveHour:limit(bucket, 300, now), week:limit(bucket, 10080, now) }
      return true
    }
    if (!methods.has(method)) return false
    const id = method === 'thread/started' ? p?.thread?.id : p?.threadId
    if (!isId(id)) return false
    const prior = this.#threads.get(id)
    const turnEvent = method === 'turn/started' || method === 'turn/completed'
    const turn = text(turnEvent ? p.turn?.id : p.turnId)
    if (!turn && (turnEvent ? p.turn : p.turnId) != null) return false
    if (turnEvent && p.turn?.status != null) {
      const expected = method === 'turn/started' ? ['inProgress'] : ['completed','interrupted','failed']
      if (!expected.includes(p.turn.status)) return false
    }
    if (turn && prior?.seen.has('turn:' + turn)) return false
    if (method === 'turn/started') {
      if (turn && prior?.completed === turn) return false
      if (prior?.turn && (!turn || prior.turn === turn)) return false
      const at = epoch(p.turn?.startedAt)
      if (at && (at > now || at < prior?.turnAt)) return false
    } else if (method !== 'thread/status/changed' && method !== 'thread/started' &&
               prior?.turn && prior.turn !== turn) return false
    if (method === 'thread/status/changed' && !validStatus(p.status)) return false
    let signal
    if (method === 'item/started' || method === 'item/completed' || method === 'thread/compacted') {
      signal = itemSignal(method, p, turn, prior)
      if (!signal) return false
    }
    if (method === 'thread/tokenUsage/updated' && (!p.tokenUsage?.last || !p.tokenUsage.total)) return false
    const record = this.#record(id, now)
    const { live } = record
    switch (method) {
      case 'thread/started': {
        const startedAtMs = epoch(p.thread.createdAt)
        live.branch ??= text(p.thread.gitInfo?.branch)
        if (startedAtMs && startedAtMs <= now) live.startedAtMs ??= startedAtMs
        if (record.workingAt == null) {
          motion(record, now, 'session-start')
          if (validStatus(p.thread.status)) threadStatus(record, now, p.thread.status)
        }
        break
      }
      case 'thread/status/changed':
        threadStatus(record, now, p.status)
        break
      case 'thread/tokenUsage/updated': {
        const u = p.tokenUsage
        const input = count(u.last.inputTokens), output = count(u.last.outputTokens)
        // After compaction Codex may send a replacement-size estimate
        // alongside zero input and output. It is not a new invocation.
        const replacement = input === 0 && output === 0 && count(u.last.totalTokens) > 0
        if (replacement) {
          this.#replaceLaunch(id)
          live.contextTokens = null
          record.contextAt = now
          record.reuse = null
          break
        }
        observeReuse(record, u)
        const context = input != null && output != null
          ? count(input + output) : count(u.last.totalTokens)
        live.contextWindow = count(u.modelContextWindow) || null
        const before = record.beforeCompact
        // A replay can match an independent fresh assessment. It does
        // not establish a second, distinct observation for comparison.
        const replay = before && before.window === live.contextWindow && before.total === u.total.totalTokens &&
          before.tokens === context
        if (before && !replay) {
          record.beforeCompact = null
          if (before.window === live.contextWindow && context > 0 && context <= before.window &&
              count(u.total.totalTokens) > before.total && now >= record.compactedAt) {
            record.comparison = { before:before.tokens, after:context, window:before.window, at:record.compactedAt }
          }
        }
        if (record.comparison?.window !== live.contextWindow) record.comparison = null
        live.contextTokens = context
        for (const k of usageFields) live[k] = count(u.total[k])
        record.contextAt = record.totalAt = now
        break
      }
      case 'turn/started':
        record.failure = null
        record.compacting = null
        if (record.turn) rememberEvent(record, 'turn:' + record.turn)
        if (record.completed) rememberEvent(record, 'turn:' + record.completed)
        record.completed = null
        record.turn = turn
        record.turnAt = epoch(p.turn?.startedAt)
        record.items.clear()
        record.motion = initialPose(now)
        motion(record, now, 'turn-start')
        working(record, now, true)
        break
      case 'turn/completed': {
        if (record.completed === turn && turn) return false
        record.turn = null
        record.completed = turn
        working(record, now, false)
        const status = p.turn?.status
        if (['completed','interrupted','failed'].includes(status)) {
          const reason = status === 'failed' ? 'error' : status === 'interrupted' ? 'aborted' : 'answer'
          motion(record, now, 'turn-complete', {reason})
        }
        break
      }
      case 'item/started':
        if (signal.compact) {
          // Codex can report the summary request and a replacement estimate
          // before item/completed. Capture the user's last call now.
          record.compacting = {turn, before:baseline(live)}
          record.comparison = record.beforeCompact = null
          motion(record, now, 'compact-start')
        }
        else {
          record.items.set(signal.tag, activityOf(p.item))
          activeItem(record, now)
        }
        break
      case 'item/completed':
      case 'thread/compacted': {
        rememberEvent(record, signal.tag)
        if (signal.compact) {
          record.failure = record.reuse = null
          motion(record, now, 'compact-end')
          live.compactions = (live.compactions ?? 0) + 1
          // Compare only two actual host observations in this window. This
          // difference can include new input and never measures avoided usage.
          record.comparison = null
          record.beforeCompact = record.compacting?.turn === turn ? record.compacting.before : baseline(live)
          record.compacting = null
          live.contextTokens = null
          record.contextAt = record.compactedAt = now
        } else {
          if (record.items.delete(signal.tag)) activeItem(record, now)
          if (signal.tool) {
            live.toolCalls = (live.toolCalls ?? 0) + 1
            observeResult(record, p.item, turn, now)
          }
        }
        break
      }
    }
    live.lastEventAtMs = now
    this.#checkLaunch(id, live)
    return true
  }

  snapshot(id, file = null, remembered = null, now = Date.now()) {
    if (!isId(id)) return {}
    const record = this.#threads.get(id)
    const live = record?.live || {}
    const imported = fromMeasurement(file, id)
    if (imported) this.#replaceLaunch(id)
    const watching = imported && file.quality?.checkedAtMs != null
    const saved = watching ? null : imported
    const values = { ...saved, ...live }
    for (const key of ['fiveHour', 'week']) {
      // A newer account snapshot may explicitly remove a previous window.
      if (this.#limits && this.#limits.at >= (saved?.[key]?.observedAtMs ?? 0)) {
        const v = this.#limits[key]
        values[key] = v && { ...v }
      }
    }
    if (saved) {
      // Never add a partial live count to an overlapping rollout.
      for (const key of ['compactions', 'toolCalls']) {
        if (saved[key] !== null) values[key] = saved[key]
      }
      // A recent tool or turn event must not make old token data look fresh.
      const at = saved.lastEventAtMs ?? 0
      if (at > (record?.contextAt ?? 0)) {
        values.contextTokens = saved.contextTokens
        values.contextWindow = saved.contextWindow
      }
      if (at > (record?.totalAt ?? 0)) for (const k of usageFields) values[k] = saved[k]
      if (at > (record?.workingAt ?? 0)) values.working = saved.working
      if (at > (live.lastEventAtMs ?? 0)) values.lastEventAtMs = at
      values.branch ??= saved.branch
      values.startedAtMs ??= saved.startedAtMs
    }
    // A snapshot from a previous window is only ever a fallback for
    // usage. A later compaction invalidates the fill independently.
    const fileAt = saved?.lastEventAtMs ?? 0
    const rememberedAt = remembered?.sessionId != null && remembered.sessionId !== id
      ? null : epochMs(remembered?.observedAtMs)
    const contextAt = Math.max(record?.contextAt ?? 0, fileAt)
    const totalAt = Math.max(record?.totalAt ?? 0, fileAt)
    if (rememberedAt && rememberedAt > contextAt) {
      values.contextTokens = count(remembered.contextTokens)
      values.contextWindow = count(remembered.contextWindow) || null
    }
    if (rememberedAt && rememberedAt > totalAt) {
      for (const k of usageFields) values[k] = count(remembered[k])
    }
    if (rememberedAt && (rememberedAt > contextAt || rememberedAt > totalAt)) {
      values.rememberedAtMs = rememberedAt
    }
    values.usageAtMs = Math.max(contextAt, totalAt, rememberedAt ?? 0) || null
    const failure = record?.failure
    if (failure?.count >= 3 && now >= failure.at && now - failure.at < 120000) {
      values.failedAttempts = failure.count
    }
    const reuse = record?.reuse
    if (reuse && !values.rememberedAtMs && values.contextTokens != null && reuse.total === values.totalTokens &&
        reuse.window === values.contextWindow && fileAt <= record.contextAt) {
      values.lastReuse = reuse.rate
      values.previousReuse = reuse.previous
    }
    if (record?.comparison && !values.rememberedAtMs && fileAt <= (record.contextAt ?? 0)) {
      values.contextComparison = {...record.comparison}
    }
    if (watching) {
      values.quality = watchedQuality(imported, file.quality.checkedAtMs, values, record, now)
      // These totals cover the complete matching rollout. Never add counts
      // already seen in the window or carry them across a stale heartbeat.
      if (values.quality) {
        const checked = values.quality.checkedAtMs
        if (imported.startedAtMs && imported.startedAtMs <= checked) values.startedAtMs ??= imported.startedAtMs
        for (const key of ['toolCalls', 'compactions']) {
          if (imported[key] != null) values[key] = Math.max(imported[key], live[key] ?? 0)
        }
        if (imported.checkpoints != null) values.checkpoints = imported.checkpoints
        if (imported.checkpoints > 0 && imported.checkpointAtMs && imported.checkpointAtMs <= checked) {
          values.checkpointAtMs = imported.checkpointAtMs
        }
      }
    } else if (!saved && this.#checkLaunch(id, live, values)) {
      values.quality = { ...this.#launch.quality }
    }
    // Never present a score from a previous context as current after another
    // request or compaction. Ignore unrelated file timestamps for this check.
    const sameSample = saved?.contextTokens != null && saved.totalTokens != null &&
      saved.contextTokens === values.contextTokens && saved.contextWindow === values.contextWindow &&
      saved.totalTokens === values.totalTokens
    if (saved && values.quality && values.quality.observedAtMs && !sameSample &&
        values.quality.observedAtMs < Math.max(record?.contextAt ?? 0, rememberedAt ?? 0)) values.quality = null
    values.contextPercent = values.contextTokens != null && values.contextWindow
      ? values.contextTokens / values.contextWindow * 100 : null
    return { ...values, sessionId:id, pose:this.pose(id, now), fromFile:!!imported }
  }
}
