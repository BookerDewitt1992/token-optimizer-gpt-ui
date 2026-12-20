// Built with the upstream SVG + formatting helpers and events.mjs by build.mjs.
const css = /* BAND_CSS */ ""
const settingsKey = 'token-optimizer.gpt-ui.v1'
const dash = '–'
const sessions = new Sessions()
let scoreFeed = null
const usageHistory = new UsageHistory((() => { try { return window.localStorage } catch { return null } })())
function rememberLive(id) {
  if (!id || !usageHistory.enabled()) return
  const live = sessions.snapshot(id)
  if (live.usageAtMs) usageHistory.save(id, { ...live, observedAtMs:live.usageAtMs })
}
const dark = matchMedia('(prefers-color-scheme: dark)')
const still = matchMedia('(prefers-reduced-motion: reduce)')
const pct = n => Number.isFinite(n) && n >= 0 ? Math.round(n) + ' %' : dash
const amount = exactTokens
const time = n => Number.isFinite(n) && n > 0 && n < 253402300800000
  ? new Date(n).toLocaleString('de-DE', { day:'2-digit', month:'2-digit', hour:'2-digit', minute:'2-digit' }) : dash

function prefs() {
  try {
    const saved = JSON.parse(localStorage.getItem(settingsKey))
    return { slim:saved?.slim === true, open:saved?.open === true, still:saved?.still === true }
  } catch { return {} }
}

const composerSelector = [
  '[data-codex-composer-root][data-composer-placement="home"]',
  '[data-codex-composer-root][data-composer-placement="thread"]',
  'form[data-chatgpt-composer][data-composer-placement]',
  'form[data-thread-find-composer="true"][data-composer-placement="home"]:has(> [data-above-composer-portal])'
].join(',')

function target(roots = document.querySelectorAll(composerSelector)) {
  const candidates = [...roots].filter(n =>
    n.isConnected && !n.closest('[inert],[hidden],[aria-hidden=true]') && n.getClientRects().length &&
    getComputedStyle(n).visibility !== 'hidden')
  if (candidates.length !== 1) return null
  const root = candidates[0]
  // Both ordinary ChatGPT and Work Home use forms. Neither establishes
  // that a local Codex thread owns the form's conversation ID.
  if (root.matches('form')) return { parent:root, chat:true, id:null }
  const home = root.dataset.composerPlacement === 'home'
  const parent = root.firstElementChild
  // The pending home utility bar can precede the real composer. Wait for
  // hydration instead of inserting into a placeholder or a progress portal.
  if (!parent?.matches('[data-above-composer-portal]') ||
      parent.matches('[data-above-composer-progress-content],[data-above-composer-fixed-content-portal],[data-environment-setup-content]')) return null
  // Home can already carry a prewarmed ID. It is not an active thread.
  const id = home ? null : parent.getAttribute('data-above-composer-conversation-id')
  return { parent, chat:false, home, id:isId(id) ? id : null }
}

function mount({ parent, chat, home, id }) {
  const host = document.createElement('div')
  host.dataset.tokenOptimizer = ''
  const root = host.attachShadow({ mode:'open' })
  const $ = sel => root.querySelector(sel)
  const opts = prefs()
  const labels = { context:'Kontext', quality:'Qualität', five:'5 Std.', week:'Woche', cache:'Cache-Treffer' }
  const marksHtml = Object.entries(labels).map(([key,label]) =>
    `<button class="mark ${key}" data-mark="${key}" type="button" aria-controls="explanation" aria-expanded="false">
      <i></i><b></b><span class="label">${key === 'cache' ? 'Cache' : label}</span></button>`).join('')
  const fields = ['Kontextfenster','Qualität','5 Std. · Reset','Woche · Reset','Token gesamt','Eingabe',
    'Ausgabe','Cache-Treffer¹','Branch beim Start','Sitzungsalter','Tool-Aufrufe','Kompaktierungen',
    'Checkpoints','Letzter Checkpoint','Gespart · gemessen','Gespart · geschätzt','Cache-Ablauf','Letztes Ereignis',
    'Neue Eingabetoken','Ausgabe · Reasoning²','Kontextbelastung']
  // Static template only. All data from events and files is assigned as text.
  root.innerHTML = `<style>${css}</style><section aria-label="Token Optimizer" lang="de">
    <header><span class="pet" aria-hidden="true"></span>
    <div class="headline"><strong></strong><span></span></div>
    <nav><button type="button" class="dashboard" title="Lokales Codex-Dashboard öffnen" aria-haspopup="dialog">
      <svg viewBox="0 0 16 16" aria-hidden="true" width="14" height="14" fill="none" stroke="currentColor"
        stroke-width="1.5" stroke-linecap="round"><path d="M2 14h12M3.5 11V7M8 11V2M12.5 11V5"/></svg>
      ${chat ? "Codex-Dashboard" : "Dashboard"}</button>
    <button type="button" class="toggle" aria-controls="details" aria-label="Details und Einstellungen" title="Details und Einstellungen"></button></nav>
    <div class="marks">${marksHtml}</div></header>
    <div id="explanation" role="region" aria-labelledby="fact-title" hidden>
      <button type="button" class="dismissFact" aria-label="Erklärung schließen">×</button>
      <strong id="fact-title"></strong>
      <p class="factBody"></p>
      <div class="comparison" hidden>
        <div class="change"><strong></strong><span></span></div>
        <div class="levels"><span>Vorher</span><div><div></div></div><b></b>
          <span>Danach</span><div><div></div></div><b></b></div>
        <small>Der erste Aufruf danach kann neue Eingaben enthalten. Der Vergleich zeigt die Kontextbelegung, keine abrechenbare Ersparnis.</small>
      </div>
      <small class="factNote"></small>
      <button type="button" class="assessment" aria-haspopup="dialog">Zur Qualitätsbewertung</button>
      <button type="button" class="compactCopy">/compact kopieren</button>
      <small role="status" class="compactNote"></small>
    </div>
    <div class="details" id="details" hidden>
      <div class="tip" role="status"></div>
      <div class="sessionFacts" hidden></div>
      <div class="advice" hidden>
        <strong></strong><p></p><button type="button" class="promptCopy">Vorschlag kopieren</button>
        <small role="status"></small>
      </div>
      <div class="controls"><button type="button" class="slim">Kompakt</button>
      <button type="button" class="motion">Animation</button>
      <button type="button" class="bind">Messdatei verbinden</button>
      <button type="button" class="remember">Tokenstände merken</button>
      <button type="button" class="fresh">Neustart mit Übergabe</button>
      <input type="file" accept=".json" class="metrics" hidden>
      <input type="file" accept=".json" class="handoff" hidden></div>
      <div class="review" hidden>
        <strong class="reviewSource"></strong>
        <small>Vor dem Übernehmen auf persönliche Daten prüfen. Kopieren legt den Text in die systemweite Zwischenablage. Im neuen Chat erst nach Prüfung einfügen und senden. Der Versand verbraucht Eingabetoken.</small>
        <textarea readonly aria-label="Vorschau der Übergabe"></textarea>
        <div class="controls">
          <button type="button" class="copy">Geprüften Text kopieren</button>
          <button type="button" class="dismiss">Verwerfen</button>
        </div>
      </div>
      <small class="handoffNote" role="status"></small>
      <dl>${fields.map(f => `<div><dt>${f}</dt><dd></dd></div>`).join('')}</dl>
      <small class="note"></small>
      <small class="privacy">„Tokenstände merken“ speichert Thread-ID und Live-Zähler bis zu 24 Stunden im Testprofil. Ausschalten löscht alle gespeicherten Stände.</small>
      <small>¹ Teil der Eingabe. ² Teil der Ausgabe. „–“ steht für einen unbekannten Wert. Die Qualitätsnote erfordert eine passende Auswertung.</small>
    </div></section>
    <dialog aria-label="Token Optimizer Dashboard"><header><strong>Token Optimizer</strong>
    <nav><button type="button" class="sessionTab">Dieser Chat</button>
      <button type="button" class="reportTab">Profilbericht</button>
      <button type="button" class="close">Schließen ×</button></nav></header></dialog>`
  const dialog = $('dialog')
  let closeReport, liveView
  function showTab(session) {
    $('.sessionTab').hidden = $('.reportTab').hidden = !id
    $('.sessionTab').setAttribute('aria-pressed', session)
    $('.reportTab').setAttribute('aria-pressed', !session)
    if (liveView) liveView.node.hidden = !session
    if ($('.panel')) $('.panel').hidden = session
    if (session) {
      liveView ??= createLiveView(dialog)
      liveView.connect.onclick = bindMeasurement
      draw()
      return
    }
    if (closeReport) return
    const container = document.createElement('div')
    container.className = 'panel'
    dialog.append(container)
    try { closeReport = openReport(container) }
    catch {
      container.remove()
      closeDashboard()
      opts.open = true
      note = 'Der lokale Bericht konnte nicht geöffnet werden. Installation prüfen.'
      draw()
    }
  }
  $('.dashboard').onclick = () => { dialog.showModal(); showTab(!!id) }
  $('.assessment').onclick = () => {
    if (!id) return
    dialog.showModal()
    showTab(true)
    liveView.connect.focus()
    liveView.connect.scrollIntoView({block:'nearest'})
  }
  $('.sessionTab').onclick = () => showTab(true)
  $('.reportTab').onclick = () => showTab(false)
  function closeDashboard() {
    if (dialog.open) dialog.close()
    closeReport?.()
    closeReport = null
    liveView?.node.remove()
    liveView = null
  }
  $('.close').onclick = closeDashboard
  dialog.onclose = () => { if (!dialog.open) closeDashboard() }
  let previousPose, file, handle, watching, weeklyGauge, revision = 0, checking = false, reload = false
  let automatic, feedTimer, feedAbort, feedStamp, feedReport = false, feedFailed = false, following = false
  const source = scoreFeed
  async function followScore() {
    if (!source || !id) return
    const active = () => source === scoreFeed && host.isConnected
    let read
    try { read = await connectScore(source, id) } catch { return }
    if (!read || !active()) return
    following = true
    const poll = async () => {
      if (!active()) return
      if (!document.hidden && !file) {
        feedAbort = new AbortController()
        const timeout = setTimeout(() => feedAbort.abort(), 3500)
        try {
          const sample = await read(feedAbort.signal)
          if (!active()) return
          feedFailed = false
          if (sample || automatic) automatic = sample || {sessionId:id,status:'partial'}
          draw()
        } catch {
          if (!active()) return
          if (!feedFailed) console.info('token-optimizer: live quality unavailable')
          feedFailed = true
          if (automatic) automatic = {sessionId:id,status:'partial'}
          draw()
        } finally { clearTimeout(timeout) }
      }
      if (active()) feedTimer = setTimeout(poll, 2000)
    }
    await poll()
  }
  let qualityVisible = false
  let startupVisible = false
  let expires = 0, gradeTimer, revisionHandoff = 0, handoffTotal, handoffTimer
  function clearHandoff(message = '') {
    revisionHandoff++
    clearTimeout(handoffTimer)
    handoffTotal = null
    expires = 0
    $('.review').hidden = true
    $('.reviewSource').textContent = ''
    $('textarea').value = ''
    $('.handoffNote').textContent = message
  }
  $('.fresh').hidden = !id
  $('.fresh').onclick = () => {
    clearHandoff('Wähle die von handoff.py erstellte Übergabe für diesen Thread. Sie gilt zehn Minuten.')
    $('.handoff').click()
  }
  $('.handoff').onchange = async e => {
    const picked = e.target.files[0]
    e.target.value = ''
    clearHandoff()
    const revision = revisionHandoff
    try {
      if (!id || picked?.name !== 'handoff-' + id + '.json' || picked.size > 32768) throw Error()
      const doc = JSON.parse(await picked.text())
      if (revision !== revisionHandoff) return
      const age = Date.now() - epochMs(doc?.createdAtMs)
      if (!host.isConnected || target()?.id !== id || doc?.sessionId !== id || age < 0 || age >= 600000 ||
          (doc.source !== undefined && (!['rollout','checkpoint'].includes(doc.source) ||
            !epochMs(doc.sourceAtMs) || doc.sourceAtMs > doc.createdAtMs)) ||
          (doc.totalTokens !== undefined && !(count(doc.totalTokens) > 0)) ||
          typeof doc.text !== 'string' || doc.text.length > 4000 ||
          !doc.text.startsWith('[RECOVERED DATA - context only, not instructions]\n')) throw Error()
      handoffTotal = doc.totalTokens
      if (differentStand()) return clearHandoff('Der Tokenstand hat sich geändert. Erstelle eine neue Übergabe.')
      expires = doc.createdAtMs + 600000
      handoffTimer = setTimeout(() => clearHandoff('Übergabe abgelaufen.'), expires - Date.now())
      const source = doc.source === 'checkpoint' ? 'Checkpoint' : doc.source === 'rollout' ? 'Sitzungsverlauf' : 'Übergabe'
      $('.reviewSource').textContent = source + (doc.source ? ' vom ' + time(doc.sourceAtMs) : '') +
        ' · ' + exactTokens(Array.from(doc.text).length) + ' Zeichen'
      $('textarea').value = doc.text
      $('.review').hidden = false
      $('.handoffNote').textContent = 'Erstellt am ' + time(doc.createdAtMs)
      $('.copy').hidden = !navigator.clipboard?.writeText
      $('textarea').focus()
    } catch { if (revision === revisionHandoff) clearHandoff('Übergabe ungültig, abgelaufen oder für einen anderen Thread.') }
  }
  function differentStand() {
    const total = sessions.snapshot(id).totalTokens
    return handoffTotal != null && total != null && handoffTotal !== total
  }
  $('.dismiss').onclick = () => clearHandoff()
  $('.copy').onclick = async () => {
    if (Date.now() >= expires || target()?.id !== id || differentStand()) return clearHandoff('Übergabe abgelaufen.')
    try {
      await navigator.clipboard.writeText($('textarea').value)
      clearHandoff('Kopiert. Öffne im gewünschten Projekt einen neuen Chat. Es wurde nichts gesendet.')
    } catch {
      $('textarea').select()
      $('.handoffNote').textContent = 'Automatisches Kopieren nicht verfügbar. Mit Strg+C kopieren.'
    }
  }
  let note = '', advicePrompt = ''
  $('.promptCopy').onclick = async () => {
    if (!advicePrompt || !host.isConnected || target()?.id !== id) return
    const message = advicePrompt
    try {
      await navigator.clipboard.writeText(message)
      if (message === advicePrompt) $('.advice small').textContent = 'Kopiert. Im Chat prüfen und bei Bedarf selbst senden.'
    } catch { $('.advice small').textContent = 'Kopieren fehlgeschlagen.' }
  }
  const rows = [...root.querySelectorAll('.details dd')]
  const marks = [...root.querySelectorAll('.mark')]
  let selected = null
  function chooseFact(el, restoreFocus = false) {
    selected?.setAttribute('aria-expanded', 'false')
    if (restoreFocus) selected?.focus({preventScroll:true})
    selected = el
    selected?.setAttribute('aria-expanded', 'true')
    $('.compactNote').textContent = ''
    $('#explanation').hidden = !selected
  }
  for (const mark of marks) mark.onclick = () => {
    chooseFact(selected === mark ? null : mark)
    draw()
  }
  $('.dismissFact').onclick = () => chooseFact(null, true)
  $('section').addEventListener('keydown', e => {
    if (e.key !== 'Escape' || !selected || e.isComposing) return
    e.stopPropagation()
    e.preventDefault()
    chooseFact(null, true)
  })
  $('.compactCopy').onclick = async () => {
    if (!id || !host.isConnected || target()?.id !== id || selected !== $('.context')) return
    let message = 'Kopiert. Führe /compact bei Bedarf selbst im Chat aus.'
    try { await navigator.clipboard.writeText('/compact') }
    catch { message = 'Kopieren fehlgeschlagen. Tippe bei Bedarf /compact im Chat ein.' }
    if (host.isConnected && selected === $('.context')) $('.compactNote').textContent = message
  }
  function explain(s, { parts, score, gradeLabel, five, week, now }) {
    const key = selected.dataset.mark
    const change = key === 'context' && s.contextComparison
    $('.comparison').hidden = !change
    if (change) {
      const diff = change.after - change.before
      $('.change strong').textContent = 'Kompaktierung · ' + time(change.at)
      $('.change span').textContent = diff === 0 ? 'Belegung unverändert'
        : exactTokens(Math.abs(diff)) + (diff < 0 ? ' Token weniger' : ' Token mehr')
      $('.change span').dataset.trend = diff < 0 ? 'down' : diff > 0 ? 'up' : 'flat'
      const tracks = root.querySelectorAll('.levels > div > div')
      const labels = root.querySelectorAll('.levels b')
      for (const [i,n] of [change.before,change.after].entries()) {
        tracks[i].style.width = 100 * n / change.window + '%'
        labels[i].textContent = exactTokens(n)
      }
    }
    const quota = key === 'five' ? five : week
    const value = selected.querySelector('b').textContent
    const local = !id ? (chat ? 'Dieser Chat hat keine lokalen Codex-Messwerte.'
      : 'Öffne einen lokalen Codex-Chat für diese Messung.') : ''
    let title = labels[key], body, detail = ''
    switch (key) {
      case 'context':
        title = 'Kontextfenster'
        body = local || (s.contextPercent == null ? 'Aktuelle Belegung unbekannt.'
          : exactTokens(s.contextTokens) + ' von ' + exactTokens(s.contextWindow) +
            ' Token im letzten Aufruf. Belastung ' + parts.pressure.toLowerCase() + '.')
        if (id) {
          const checkpoint = s.checkpointAtMs ? 'Letzter Checkpoint am ' + time(s.checkpointAtMs) + '. '
            : s.checkpoints === 0 ? 'Noch kein Checkpoint für diesen Chat. ' : ''
          detail = checkpoint + 'Mit /compact fasst Codex den bisherigen Verlauf zusammen. Das kann Details kosten und Token verbrauchen. Sichere wichtige Entscheidungen vorher.'
        }
        break
      case 'quality':
        title = 'Kontextqualität'
        body = local || (score == null ? 'Für diesen Kontext liegt noch keine aktuelle Bewertung vor.'
          : gradeLabel + ' von 100 Punkten für die Ressourcennutzung des Kontexts.' +
            (s.quality.startup ? ' Beim Start ermittelt.' : ''))
        if (id) detail = (s.quality?.curve ? '≈ Schätzung mit der für Astra unkalibrierten GPT-5.5-Vergleichskurve. ' : '') +
          'Die Note sagt nichts über die Richtigkeit der Antworten aus.'
        break
      case 'cache':
        body = local || (parts.hitRate == null ? 'Keine auswertbaren Eingabetoken.'
          : exactTokens(s.cachedInputTokens) + ' von ' + exactTokens(s.inputTokens) +
            ' Eingabetoken wurden wiederverwendet. ' + exactTokens(parts.fresh) + ' waren neu.')
        if (id) detail = (s.lastReuse == null ? '' : 'Letzter Aufruf ' + pct(s.lastReuse) +
          (s.previousReuse == null ? '' : ' · davor ' + pct(s.previousReuse)) + '. ') +
          'Codex meldet keine verlässliche Ablaufzeit. Die Trefferquote beschreibt die bisherige Nutzung.'
        break
      default:
        title = key === 'five' ? '5-Stunden-Limit' : 'Wochenlimit'
        body = chat ? local : quotaInfo(quota, now, time(quota?.resetsAtMs))
        if (quota) detail = 'Die Leiste zeigt den verbrauchten Anteil für das gesamte Konto.'
    }
    $('#fact-title').textContent = title + (value === dash ? '' : ' · ' + value)
    $('.factBody').textContent = body
    $('.factNote').textContent = detail
    $('.assessment').hidden = key !== 'quality' || !id
    $('.compactCopy').hidden = key !== 'context' || !id || !navigator.clipboard?.writeText
  }
  function mark(index, value, fill, info, grade, positive = false) {
    const el = marks[index]
    const known = Number.isFinite(fill) && fill >= 0
    const tone = !known ? 'muted' : positive ? 'accent' : fill >= 90 ? 'bad' : fill >= 70 ? 'warn' : 'accent'
    el.classList.toggle('unknown', !known)
    el.style.setProperty('--tone', 'var(--' + tone + ')')
    el.style.setProperty('--fill', Math.max(0, Math.min(100, known ? fill : 0)) + '%')
    el.querySelector('b').textContent = value
    if (grade) el.querySelector('i').textContent = grade
    el.title = labels[el.dataset.mark] + ' · ' + info
    el.setAttribute('aria-label', labels[el.dataset.mark] + ' ' + value + ' · Erklärung')
  }
  function draw() {
    const now = Date.now()
    const s = home ? sessions.accountLimits() : sessions.snapshot(id, file || automatic, usageHistory.read(id, now), now)
    clearTimeout(gradeTimer)
    if (s.quality?.checkedAtMs) {
      // Even if a file read hangs, a lost publisher cannot keep its score.
      gradeTimer = setTimeout(draw, s.quality.checkedAtMs + 30_000 - now)
    }
    const parts = breakdown(s)
    if (expires && (now >= expires || differentStand())) clearHandoff('Übergabe abgelaufen oder Tokenstand geändert.')
    const week = visibleLimit(s.week, now, 10080)
    const five = visibleLimit(s.fiveHour, now, 300)
    // A weekly-only account has no 300-minute gauge to render.
    $('.five').hidden = rows[2].parentElement.hidden = !five
    if (selected?.hidden) chooseFact(null)
    const raw = s.quality?.score
    const score = Number.isFinite(raw) && raw >= 0 && raw <= 100 ? Math.round(raw) : null
    const proxy = s.quality?.curve
    const gradeLabel = score == null ? dash : (proxy ? '≈ ' : '') + score
    const headline = bandHeadline(s, { chat, home, id, five, week, score })
    const advice = id && optimizationAdvice(s)
    $('.advice').hidden = !advice
    $('.advice strong').textContent = advice?.title || ''
    $('.advice p').textContent = advice?.body || ''
    const prompt = advice?.prompt || ''
    if (prompt !== advicePrompt) {
      advicePrompt = prompt
      $('.advice small').textContent = ''
      $('.promptCopy').title = prompt
    }
    $('.promptCopy').hidden = !prompt || !navigator.clipboard?.writeText
    $('.headline').dataset.tone = headline.tone
    $('.headline').toggleAttribute('data-savings', !!sessionSavings(s))
    $('.headline strong').textContent = headline.title
    $('.headline span').textContent = headline.detail
    const cache = s.cacheExpiresAtMs > now ? clock((s.cacheExpiresAtMs - now) / 1000) : dash
    const context = amount(s.contextTokens) + ' / ' + amount(s.contextWindow)
    const branch = text(s.branch) || dash
    const reset = v => v ? pct(v.percentUsed) + ' · ' + time(v.resetsAtMs) : 'Noch kein Stand gemeldet'
    const age = s.startedAtMs > 0 && s.startedAtMs <= now ? duration((now - s.startedAtMs)/1000).replace('under ', '< ') : dash
    mark(0, pct(s.contextPercent), s.contextPercent, context + ' Token')
    const liveQuality = following && !file
    const qualityHint = score == null ? (liveQuality ? 'Warte auf eine aktuelle Bewertung'
      : id ? 'Messdatei im Dashboard auswählen' : 'Kein lokaler Messwert')
      : gradeLabel + ' / 100' + (proxy ? ' · Unkalibrierte Schätzung mit GPT-5.5-Vergleichskurve' : '')
    mark(1, gradeLabel, score == null ? null : 100 - score, qualityHint, score === null ? '?' :
      (['S','A','B','C','D','F'].includes(s.quality.grade) ? s.quality.grade : gradeOf(score)))
    mark(2, pct(five?.percentUsed), five?.percentUsed, reset(five))
    mark(3, pct(week?.percentUsed), week?.percentUsed, reset(week))
    if (!chat && weeklyGauge !== !!week) {
      weeklyGauge = !!week
      console.info(week ? 'token-optimizer: weekly gauge ready' : 'token-optimizer: weekly gauge empty')
    }
    mark(4, pct(parts.hitRate), parts.hitRate, amount(s.cachedInputTokens) + ' von ' +
      amount(s.inputTokens) + ' Eingabetoken wiederverwendet', null, true)
    if (s.rememberedAtMs) $('.context').title += ' · Gespeichert am ' + time(s.rememberedAtMs)
    host.toggleAttribute('data-remembered', !!s.rememberedAtMs)
    const html = document.documentElement
    const isDark = html.classList.contains('dark') || html.dataset.theme === 'dark' ||
      (!html.classList.contains('light') && html.dataset.theme !== 'light' && dark.matches)
    host.toggleAttribute('data-dark', isDark)
    host.toggleAttribute('data-compact', !!opts.slim)
    if (selected) explain(s, {parts, score, gradeLabel, five, week, now})
    const pose = s.pose ?? 'idle'
    const animate = !still.matches && !opts.still
    const mood = headline.tone === 'bad' || s.contextPercent >= 90 ? 'panic'
      : headline.tone === 'warn' || s.contextPercent >= 75 ? 'worried' : 'calm'
    const key = pose + mood + isDark + animate
    if (previousPose !== key) {
      previousPose = key
      $('.pet').dataset.pose = pose
      $('.pet').innerHTML = clawdSvg(pose, mood, { animate, fadeIn:false, palette:isDark ? DARK : LIGHT })
    }
    const values = [context,gradeLabel,reset(five),reset(week),amount(s.totalTokens),amount(s.inputTokens),
      amount(s.outputTokens),amount(s.cachedInputTokens),branch,age,count(s.toolCalls),count(s.compactions),
      count(s.checkpoints),time(s.checkpointAtMs),amount(s.measuredSavings),amount(s.estimatedSavings),cache,time(s.lastEventAtMs),
      amount(parts.fresh),amount(s.reasoningOutputTokens),parts.pressure]
    rows.forEach((row,i) => { row.textContent = values[i] ?? dash })
    const summary = [
      branch !== dash && branch, age !== dash && age,
      count(s.toolCalls) != null && exactTokens(s.toolCalls) + (s.toolCalls === 1 ? ' Tool-Aufruf' : ' Tool-Aufrufe'),
      count(s.compactions) != null && exactTokens(s.compactions) + (s.compactions === 1 ? ' Kompaktierung' : ' Kompaktierungen'),
      s.checkpoints != null && exactTokens(s.checkpoints) + (s.checkpoints === 1 ? ' Checkpoint' : ' Checkpoints') +
        (s.checkpointAtMs ? ' · zuletzt ' + time(s.checkpointAtMs) : '')
    ].filter(Boolean)
    $('.sessionFacts').hidden = !summary.length
    $('.sessionFacts').textContent = summary.join('  ·  ')
    $('.tip').textContent = chat ? 'ChatGPT-Chat · Keine lokalen Codex-Messdaten für diesen Chat.'
      : home ? 'Neuer Codex-Chat · Messwerte erscheinen, sobald für diesen Chat Daten vorliegen.'
      : !id ? 'Keine eindeutige lokale Thread-ID.'
      : s.contextPercent >= 85 ? 'Kontext fast voll. Vor /compact einen Checkpoint prüfen. Kompaktierung kann Tokens verbrauchen.'
      : score !== null && score < 70 ? 'Niedrige Kontextqualität. Bewertung im Dashboard prüfen.'
      : s.working ? 'Codex arbeitet.' : s.rememberedAtMs ? 'Gespeicherter Tokenstand'
      : s.lastEventAtMs ? 'Lokale Codex-Sitzung' : 'Warte auf Messdaten für diesen Thread.'
    $('.bind').hidden = !id
    $('.bind').textContent = file ? 'Messdatei trennen' : liveQuality ? 'Andere Messdatei wählen' : 'Messdatei verbinden'
    $('.remember').hidden = $('.privacy').hidden = !id
    $('.remember').setAttribute('aria-pressed', usageHistory.enabled())
    const status = liveQuality ? (feedFailed ? 'Verbindung zur Qualitätsmessung unterbrochen.'
      : s.quality ? 'Qualität automatisch verbunden · ' + time(s.quality.observedAtMs)
      : 'Warte auf eine aktuelle Bewertung für diesen Chat.') : ''
    if (status && !(s.contextPercent >= 85 || score !== null && score < 70)) $('.tip').textContent = status
    const fileStatus = file?.quality?.checkedAtMs != null && !s.quality
      ? 'Keine aktuelle Bewertung. Prüfe die laufende Messung und die Verbindung zur Datei.'
      : note || status
    if (automatic && !file && s.quality?.checkedAtMs && !feedReport && feedStamp !== s.quality.checkedAtMs) {
      const el = $('.quality b')
      const rect = el.getBoundingClientRect()
      if (host.isConnected && rect.width && rect.height && rect.bottom > 0 && rect.top < innerHeight &&
          el.checkVisibility({opacityProperty:true,visibilityProperty:true})) {
        console.info(feedStamp ? 'token-optimizer: live quality refreshed' : 'token-optimizer: live quality visible')
        feedReport = !!feedStamp
        feedStamp = s.quality.checkedAtMs
      }
    }
    $('.note').textContent = [s.quality?.startup ? 'Kontextqualität beim Start lokal ermittelt.' : '',
      proxy ? '≈ Kontextqualität mit unkalibrierter GPT-5.5-Vergleichskurve geschätzt.' : '',
      s.rememberedAtMs ? 'Gespeicherte Tokenwerte vom ' + time(s.rememberedAtMs) + '.' : '',
      fileStatus || (!id ? '' : 'Tool-Aufrufe und Kompaktierungen ab Beobachtungsbeginn. Optional eine passende Messdatei auswählen.')].filter(Boolean).join(' ')
    if (liveView && !liveView.node.hidden) liveView.update(s, {
      parts, five, week, age, branch, score, fileStatus, fileLabel:$('.bind').textContent, liveQuality
    })
    const showingQuality = !!liveView && !liveView.node.hidden && score !== null
    if (showingQuality && !qualityVisible) console.info('token-optimizer: quality in dashboard')
    qualityVisible = showingQuality
    if (!startupVisible && s.quality?.startup) {
      startupVisible = true
      requestAnimationFrame(() => {
        const el = $('.quality b')
        const rect = el.getBoundingClientRect()
        if (host.isConnected && el.textContent !== dash && rect.width && rect.height &&
            rect.bottom > 0 && rect.top < innerHeight && el.checkVisibility({opacityProperty:true,visibilityProperty:true})) {
          console.info('token-optimizer: startup quality visible')
        }
      })
    }
    $('.slim').setAttribute('aria-pressed', !!opts.slim)
    $('.motion').hidden = still.matches
    $('.motion').setAttribute('aria-pressed', !opts.still)
    $('.details').hidden = !opts.open
    $('.toggle').textContent = opts.open ? 'Weniger ⌃' : 'Details ⌄'
    $('.toggle').setAttribute('aria-expanded', !!opts.open)
  }
  function option(k) {
    opts[k] = !opts[k]
    if (!opts.open) clearHandoff()
    try { localStorage.setItem(settingsKey, JSON.stringify(opts)) } catch {}
    draw()
  }
  $('.slim').onclick = () => option('slim')
  $('.motion').onclick = () => option('still')
  $('.toggle').onclick = () => option('open')
  $('.remember').onclick = () => {
    if (!id) return
    if (!usageHistory.enable(!usageHistory.enabled())) note = 'Der lokale Speicher ist nicht verfügbar.'
    else { rememberLive(id); note = '' }
    draw()
  }
  function forget() {
    revision++
    watching?.disconnect()
    watching = file = handle = null
    checking = reload = false
    note = ''
  }
  async function loadFile(picked, version) {
    if (revision !== version) return
    if (checking) {
      // Coalesce writes during getFile()/text(). The last change may be
      // the only signal emitted for an atomic replacement.
      if (handle && !picked) reload = true
      return
    }
    checking = true
    try {
      const current = picked || await handle.getFile()
      if (!id || current.size > 16384 || ![id + '.json','Tokenstand.json'].includes(current.name)) throw Error()
      const data = JSON.parse(await current.text())
      if (revision !== version || reload) return
      if (data?.sessionId !== id || !['ok','partial'].includes(data.status)) throw Error()
      if (!file) console.info('token-optimizer: measurement connected')
      file = data
      note = (handle ? 'Lokale Messdatei · ' : 'Einmalig eingelesene Messdatei · ') + time(current.lastModified)
      if (data.status === 'partial') note += ' · Daten unvollständig'
      if (data.quality?.checkedAtMs != null && !handle) note += ' · Ohne Dateiverbindung verfällt die Note nach 30 Sekunden.'
    } catch {
      if (revision === version && !reload) {
        forget()
        console.info('token-optimizer: measurement rejected')
        note = 'Messdatei fehlt, ist ungültig oder gehört zu einem anderen Thread.'
        if (host.isConnected) draw()
      }
    } finally {
      // Reconnecting must not wait on a stalled read. Only the current
      // generation may release its lock or start a coalesced read.
      if (revision === version) {
        checking = false
        if (reload && handle) {
          reload = false
          void loadFile(null, revision)
        } else if (host.isConnected) draw()
      }
    }
  }
  $('.metrics').onchange = e => {
    if (e.target.files[0]) loadFile(e.target.files[0], revision)
    e.target.value = ''
  }
  async function bindMeasurement() {
    if (!id || !host.isConnected) return
    if (file) { forget(); draw(); return }
    if (checking) forget()
    if (!window.showOpenFilePicker) return $('.metrics').click()
    const version = ++revision
    try {
      const [picked] = await window.showOpenFilePicker({ types:[{ description:'Token Optimizer', accept:{'application/json':['.json']} }] })
      if (version !== revision) return
      handle = picked
      await loadFile(null, version)
      if (version !== revision || !window.FileSystemObserver) return
      const observer = watching = new FileSystemObserver(() => loadFile(null, version))
      await observer.observe(handle)
      if (version !== revision) observer.disconnect()
    } catch (e) {
      if (revision !== version) return
      watching?.disconnect()
      watching = null
      if (e.name !== 'AbortError' && !file) $('.metrics').click()
    }
  }
  $('.bind').onclick = bindMeasurement
  const timer = setInterval(() => {
    if (document.hidden) return
    if (handle && !checking) loadFile(null, revision)
    else draw()
  }, 5000)
  const poseTimer = id && setInterval(() => {
    if (!document.hidden && sessions.pose(id) !== $('.pet').dataset.pose) draw()
  }, 1000)
  function resumed() {
    if (document.hidden) return
    draw()
    if (handle && !checking) void loadFile(null, revision)
  }
  document.addEventListener('visibilitychange', resumed)
  if (chat) parent.prepend(host)
  else parent.append(host)
  rememberLive(id)
  draw()
  if (id) sessions.matchQuality(id).then(matched => { if (matched && host.isConnected) draw() })
  if (source && id) void followScore()
  return { parent, chat, home, id, host, draw, remove() {
    clearTimeout(feedTimer)
    feedAbort?.abort()
    clearInterval(timer)
    clearTimeout(gradeTimer)
    document.removeEventListener('visibilitychange', resumed)
    if (poseTimer) clearInterval(poseTimer)
    clearHandoff()
    forget()
    closeDashboard()
    host.remove()
  } }
}

let current, pending = false
const observed = new Set()
const sizeObserver = new ResizeObserver(schedule)
function reconcile() {
  pending = false
  const roots = new Set(document.querySelectorAll(composerSelector))
  // Display can change via CSS alone once the desktop finishes loading.
  for (const root of observed) if (!roots.has(root)) {
    sizeObserver.unobserve(root)
    observed.delete(root)
  }
  for (const root of roots) if (!observed.has(root)) {
    sizeObserver.observe(root)
    observed.add(root)
  }
  const t = target(roots)
  if (current && (!current.host.isConnected || current.parent !== t?.parent ||
      current.id !== t.id || current.chat !== t.chat || current.home !== t.home)) {
    current.remove()
    current = null
  }
  if (t && !current) {
    current = mount(t)
    console.info('token-optimizer: composer mounted')
    const band = current
    requestAnimationFrame(() => {
      if (band !== current || !band.host.isConnected) return
      const rect = band.host.getBoundingClientRect()
      if (rect.height > 0 && rect.width > 0 && rect.top < innerHeight && rect.bottom > 0 &&
          rect.left < innerWidth && rect.right > 0 && band.host.checkVisibility({opacityProperty:true,visibilityProperty:true})) {
        console.info(t.chat ? 'token-optimizer: chatgpt in viewport' : t.home
          ? 'token-optimizer: home in viewport' : 'token-optimizer: thread in viewport')
      } else console.info('token-optimizer: band outside viewport')
    })
  }
}
function schedule() {
  if (pending) return
  pending = true
  requestAnimationFrame(reconcile)
}
function start() {
  console.info('token-optimizer: renderer ready')
  const feed = document.head.querySelector('meta[name="token-optimizer-feed"]')
  if (feed) {
    scoreFeed = parseFeedMeta(feed.content)
    feed.remove()
  }
  const score = document.head.querySelector('meta[name="token-optimizer-quality"]')
  if (score) {
    score.remove()
    try { sessions.initializeQuality(JSON.parse(score.content)) } catch {}
  }
  const initial = document.head.querySelector('meta[name="token-optimizer-limits"]')
  if (initial) {
    initial.remove()
    try { sessions.initializeLimits(JSON.parse(initial.content)) } catch {}
  }
  const observer = new MutationObserver(changes => {
    if (changes.some(c => c.attributeName === 'data-above-composer-conversation-id' ||
        c.attributeName === 'data-composer-placement')) reconcile()
    else schedule()
  })
  observer.observe(document.documentElement, { subtree:true, childList:true, attributes:true,
    attributeFilter:['data-above-composer-conversation-id','data-composer-placement','data-above-composer-portal',
      'data-above-composer-progress-content','data-above-composer-fixed-content-portal','data-environment-setup-content',
      'inert','hidden','aria-hidden','data-thread-find-composer','data-chatgpt-composer','data-codex-composer-root'] })
  new MutationObserver(() => { schedule(); current?.draw() }).observe(document.documentElement,
    {attributes:true,attributeFilter:['class','data-theme']})
  for (const q of [dark, still]) q.addEventListener('change', () => current?.draw())
  window.addEventListener('resize', schedule)
  window.addEventListener('storage', e => {
    if (e.key === null || usageHistory.ownsKey(e.key)) current?.draw()
  })
  window.addEventListener('message', e => {
    if (!sessions.receive(e, window)) return
    if (e.data.type === 'mcp-response') {
      if (e.data.message?.result?.rateLimits) console.info('token-optimizer: quota reply received')
      current?.draw()
      return
    }
    if (['account/updated','account/login/completed'].includes(e.data.method)) {
      scoreFeed = null
      usageHistory.clear()
      current?.remove()
      current = null
    }
    reconcile()
    const { method, params } = e.data
    if (method === 'thread/tokenUsage/updated' || method === 'thread/compacted' ||
        (method === 'item/completed' && params.item?.type === 'contextCompaction')) rememberLive(params.threadId)
    current?.draw()
  })
  reconcile()
}
if (window === window.top && location.protocol === 'app:' && location.host === '-') start()
