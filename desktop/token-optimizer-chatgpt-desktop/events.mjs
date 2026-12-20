// Passive display adapter for the v2 schema shipped in 26.1215.40051.
// Neither received messages nor imported measurements authorize an action.
export const isId = id => typeof id === 'string' && /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(id)
const count = n => Number.isSafeInteger(n) && n >= 0 ? n : null
const text = s => typeof s === 'string' && /^[\p{L}\p{N}_.\/-]{1,96}$/u.test(s) ? s : null
const epoch = s => count(s) && s < 253402300800 ? s * 1000 : null
const epochMs = ms => count(ms) && ms < 253402300800000 ? ms : null
const percentUsed = n => Number.isFinite(n) && n >= 0 ? n : null
const usageFields = ['totalTokens', 'inputTokens', 'outputTokens', 'cachedInputTokens', 'reasoningOutputTokens']
const tools = new Set(['commandExecution', 'fileChange', 'mcpToolCall', 'dynamicToolCall',
  'collabAgentToolCall', 'webSearch', 'imageView', 'imageGeneration'])
const methods = new Set(['thread/started', 'thread/tokenUsage/updated', 'turn/started',
  'turn/completed', 'item/completed', 'thread/compacted'])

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
      pending.id = id
      return true
    } catch { return false }
  }

  #checkLaunch(id, values) {
    const start = this.#launch
    if (start?.id !== id) return
    // A replay of exactly the same token usage on resume is common.
    // Any different context, a compaction, or a later invalidation wins.
    if (values.compactions || (values.rememberedAtMs > start.quality.observedAtMs && values.contextTokens == null) ||
        ['contextTokens','contextWindow','totalTokens'].some(k => values[k] != null && values[k] !== start[k])) {
      this.#launch = null
    }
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
  #record(id) {
    const record = this.#threads.get(id) ?? { live: {}, seen: new Set() }
    this.#threads.delete(id)
    if (this.#threads.size >= 32) this.#threads.delete(this.#threads.keys().next().value)
    this.#threads.set(id, record)
    return record
  }

  // Reject other frames, MessagePorts, remote hosts and unrelated message types.
  receive(event, owner, now = Date.now()) {
    if (event.source !== owner || event.origin !== owner.location.origin || event.ports?.length !== 0) return false
    const m = event.data
    if (m?.hostId !== 'local') return false
    if (m.type === 'mcp-response') {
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
    let tag, compact
    if (method === 'item/completed' || method === 'thread/compacted') {
      compact = method === 'thread/compacted' || p.item?.type === 'contextCompaction'
      if (!compact && !tools.has(p.item?.type)) return false
      // New and deprecated compaction signals refer to the same turn.
      const key = text(compact ? p.turnId : p.item.id)
      if (!key) return false
      tag = (compact ? 'compact/' : 'tool/') + key
    }
    if (method === 'thread/tokenUsage/updated' && (!p.tokenUsage?.last || !p.tokenUsage.total)) return false
    const record = this.#record(id)
    const { live, seen } = record
    switch (method) {
      case 'thread/started':
        live.branch = text(p.thread.gitInfo?.branch)
        live.startedAtMs = epoch(p.thread.createdAt)
        break
      case 'thread/tokenUsage/updated': {
        const u = p.tokenUsage
        const input = count(u.last.inputTokens), output = count(u.last.outputTokens)
        live.contextTokens = input != null && output != null
          ? count(input + output) : count(u.last.totalTokens)
        live.contextWindow = count(u.modelContextWindow) || null
        for (const k of usageFields) live[k] = count(u.total[k])
        record.contextAt = record.totalAt = now
        break
      }
      case 'turn/started':
      case 'turn/completed':
        live.working = method === 'turn/started'
        record.workingAt = now
        break
      case 'item/completed':
      case 'thread/compacted': {
        if (seen.has(tag)) return false
        if (seen.size >= 2048) seen.delete(seen.values().next().value)
        seen.add(tag)
        if (compact) {
          live.compactions = (live.compactions ?? 0) + 1
          live.contextTokens = null
          record.contextAt = now
        } else live.toolCalls = (live.toolCalls ?? 0) + 1
        break
      }
    }
    live.lastEventAtMs = now
    this.#checkLaunch(id, live)
    return true
  }

  snapshot(id, file = null, remembered = null) {
    if (!isId(id)) return {}
    const record = this.#threads.get(id)
    const live = record?.live || {}
    const saved = fromMeasurement(file, id)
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
    if (!saved) {
      this.#checkLaunch(id, values)
      if (this.#launch?.id === id) values.quality = { ...this.#launch.quality }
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
    return { ...values, sessionId: id, fromFile: !!saved }
  }
}
