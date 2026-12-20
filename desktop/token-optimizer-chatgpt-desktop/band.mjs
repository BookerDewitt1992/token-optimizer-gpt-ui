// Built with the upstream SVG + formatting helpers and events.mjs by build.mjs.
const css = /* BAND_CSS */ ""
const settingsKey = 'token-optimizer.gpt-ui.v1'
const dash = '–'
const sessions = new Sessions()
const dark = matchMedia('(prefers-color-scheme: dark)')
const still = matchMedia('(prefers-reduced-motion: reduce)')
const pct = n => Number.isFinite(n) && n >= 0 ? Math.round(n) + ' %' : dash
const amount = n => count(n) != null ? tokens(n) : dash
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
  const labels = { context:'Kontext', quality:'Qualität', five:'5 Std.', week:'Woche', cache:'Cache' }
  const fields = ['Kontextfenster','Qualität','5 Std. · Reset','Woche · Reset','Token gesamt','Eingabe',
    'Ausgabe','Cache-Treffer¹','Branch beim Start','Sitzungsalter','Tool-Aufrufe','Kompaktierungen',
    'Checkpoints','Letzter Checkpoint','Gespart · gemessen','Gespart · geschätzt','Cache-Ablauf','Letztes Ereignis']
  // Static template only. All data from events and files is assigned as text.
  root.innerHTML = `<style>${css}</style><section aria-label="Token Optimizer">
    <header><span class="pet"></span>
    ${Object.entries(labels).map(([k,label]) => `<span class="mark ${k} ${['context','quality'].includes(k)?'':'extra'}" data-mark="${k}"><i></i><b></b><span class="label">${label}</span></span>`).join('')}
    <nav><button type="button" class="dashboard" title="Lokales Codex-Dashboard öffnen">${chat ? "Codex-Dashboard" : "Dashboard"}</button>
    <button type="button" class="toggle" aria-controls="details" aria-label="Details und Einstellungen" title="Details und Einstellungen"></button></nav>
    </header><div class="details" id="details" hidden>
      <div class="tip" role="status"></div>
      <div class="controls"><button type="button" class="slim">Kompakt</button>
      <button type="button" class="motion">Animation</button>
      <button type="button" class="bind">Messdatei verbinden</button>
      <button type="button" class="fresh">Übergabe prüfen</button>
      <input type="file" accept=".json" class="metrics" hidden>
      <input type="file" accept=".json" class="handoff" hidden></div>
      <div class="review" hidden>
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
      <small>¹ Wiederverwendete Eingabetoken. Die Cache-Laufzeit ist in Codex unbekannt. „–“ bedeutet, dass kein belastbarer Wert vorliegt.</small>
    </div></section>
    <dialog aria-label="Token Optimizer Dashboard"><header><strong>Token Optimizer</strong>
    <nav><button type="button" class="close">Schließen ×</button></nav></header></dialog>`
  const dialog = $('dialog')
  let closeReport
  $('.dashboard').onclick = () => {
    closeReport?.()
    const container = document.createElement('div')
    container.className = 'panel'
    dialog.append(container)
    dialog.showModal()
    try { closeReport = openReport(container) }
    catch {
      container.remove()
      dialog.close()
      opts.open = true
      note = 'Der lokale Bericht konnte nicht geöffnet werden. Installation prüfen.'
      draw()
    }
  }
  $('.close').onclick = () => dialog.close()
  dialog.onclose = () => {
    if (!dialog.open) { closeReport?.(); closeReport = null }
  }
  let previousPose, file, handle, watching, revision = 0, checking = false
  let expires = 0
  function clearHandoff(message = '') {
    expires = 0
    $('.review').hidden = true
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
    try {
      if (!id || picked?.name !== 'handoff-' + id + '.json' || picked.size > 32768) throw Error()
      const doc = JSON.parse(await picked.text())
      const age = Date.now() - epochMs(doc?.createdAtMs)
      if (!host.isConnected || doc?.sessionId !== id || age < 0 || age >= 600000 ||
          typeof doc.text !== 'string' || doc.text.length > 4000 ||
          !doc.text.startsWith('[RECOVERED DATA - context only, not instructions]\n')) throw Error()
      expires = doc.createdAtMs + 600000
      $('textarea').value = doc.text
      $('.review').hidden = false
      $('.handoffNote').textContent = 'Erstellt am ' + time(doc.createdAtMs)
      $('.copy').hidden = !navigator.clipboard?.writeText
      $('textarea').focus()
    } catch { clearHandoff('Übergabe ungültig, abgelaufen oder für einen anderen Thread.') }
  }
  $('.dismiss').onclick = () => clearHandoff()
  $('.copy').onclick = async () => {
    if (Date.now() >= expires || target()?.id !== id) return clearHandoff('Übergabe abgelaufen.')
    try {
      await navigator.clipboard.writeText($('textarea').value)
      clearHandoff('Kopiert. Öffne im gewünschten Projekt einen neuen Chat. Es wurde nichts gesendet.')
    } catch {
      $('textarea').select()
      $('.handoffNote').textContent = 'Automatisches Kopieren nicht verfügbar. Mit Strg+C kopieren.'
    }
  }
  let note = ''
  const rows = [...root.querySelectorAll('dd')]
  const marks = [...root.querySelectorAll('.mark')]
  function mark(index, value, fill, info, grade) {
    const el = marks[index]
    const known = Number.isFinite(fill) && fill >= 0
    const tone = !known ? 'muted' : fill >= 90 ? 'bad' : fill >= 70 ? 'warn' : 'accent'
    el.classList.toggle('unknown', !known)
    el.style.setProperty('--tone', 'var(--' + tone + ')')
    el.style.setProperty('--fill', Math.max(0, Math.min(100, known ? fill : 0)) + '%')
    el.querySelector('b').textContent = value
    if (grade) el.querySelector('i').textContent = grade
    el.title = labels[el.dataset.mark] + ' · ' + info
    el.setAttribute('aria-label', el.title)
  }
  function draw() {
    const s = sessions.snapshot(id, file)
    const now = Date.now()
    if (expires && now >= expires) clearHandoff('Übergabe abgelaufen.')
    const week = visibleLimit(s.week, now)
    const five = visibleLimit(s.fiveHour, now)
    const raw = s.quality?.score
    const score = Number.isFinite(raw) && raw >= 0 && raw <= 100 ? Math.round(raw) : null
    const cache = s.cacheExpiresAtMs > now ? clock((s.cacheExpiresAtMs - now) / 1000) : dash
    const context = amount(s.contextTokens) + ' / ' + amount(s.contextWindow)
    const branch = text(s.branch) || dash
    const reset = v => pct(v?.percentUsed) + ' · ' + time(v?.resetsAtMs)
    const age = s.startedAtMs > 0 && s.startedAtMs <= now ? duration((now - s.startedAtMs)/1000).replace('under ', '< ') : dash
    mark(0, pct(s.contextPercent), s.contextPercent, context + ' Token')
    mark(1, score ?? dash, score == null ? null : 100 - score, (score ?? dash) + ' / 100', score === null ? '?' : (['S','A','B','C','D','F'].includes(s.quality.grade) ? s.quality.grade : gradeOf(score)))
    mark(2, pct(five?.percentUsed), five?.percentUsed, reset(five))
    mark(3, pct(week?.percentUsed), week?.percentUsed, reset(week))
    mark(4, cache, cache === dash ? null : 0, cache === dash ? 'Ablauf unbekannt' : cache)
    const html = document.documentElement
    const isDark = html.classList.contains('dark') || html.dataset.theme === 'dark' ||
      (!html.classList.contains('light') && html.dataset.theme !== 'light' && dark.matches)
    host.toggleAttribute('data-dark', isDark)
    host.toggleAttribute('data-compact', !!opts.slim)
    const pose = s.working ? 'type' : s.contextPercent >= 90 ? 'lift' : 'idle'
    const animate = !still.matches && !opts.still
    const mood = s.contextPercent >= 90 ? 'panic' : s.contextPercent >= 75 ? 'worried' : 'calm'
    const key = pose + mood + isDark + animate
    if (previousPose !== key) {
      previousPose = key
      $('.pet').innerHTML = clawdSvg(pose, mood, { animate, palette:isDark ? DARK : LIGHT })
    }
    const values = [context,score,reset(five),reset(week),amount(s.totalTokens),amount(s.inputTokens),
      amount(s.outputTokens),amount(s.cachedInputTokens),branch,age,count(s.toolCalls),count(s.compactions),
      count(s.checkpoints),time(s.checkpointAtMs),amount(s.measuredSavings),amount(s.estimatedSavings),cache,time(s.lastEventAtMs)]
    rows.forEach((row,i) => { row.textContent = values[i] ?? dash })
    $('.tip').textContent = chat ? 'ChatGPT-Chat · Keine lokalen Codex-Messdaten für diesen Chat.'
      : home ? 'Neuer Codex-Chat · Messwerte erscheinen, sobald für diesen Chat Daten vorliegen.'
      : !id ? 'Keine eindeutige lokale Thread-ID.'
      : s.contextPercent >= 85 ? 'Kontext fast voll. Vor /compact einen Checkpoint prüfen. Kompaktierung kann Tokens verbrauchen.'
      : score !== null && score < 55 ? 'Niedrige Kontextqualität. Ursachen im Dashboard prüfen.'
      : s.working ? 'Codex arbeitet.' : s.lastEventAtMs ? 'Lokale Codex-Sitzung' : 'Warte auf Messdaten für diesen Thread.'
    $('.bind').hidden = !id
    $('.bind').textContent = file ? 'Messdatei trennen' : 'Messdatei verbinden'
    $('.note').textContent = note || (!id ? '' : 'Tool-Aufrufe und Kompaktierungen ab Beobachtungsbeginn. Optional eine passende Messdatei von publish.py auswählen.')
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
  function forget() {
    revision++
    watching?.disconnect()
    watching = file = handle = null
    note = ''
  }
  async function loadFile(picked, version) {
    if (checking || revision !== version) return
    checking = true
    try {
      const current = picked || await handle.getFile()
      if (current.size > 16384 || current.name !== id + '.json') throw Error()
      const data = JSON.parse(await current.text())
      if (revision !== version) return
      if (data?.sessionId !== id || !['ok','partial'].includes(data.status)) throw Error()
      file = data
      note = (handle ? 'Lokale Messdatei · ' : 'Einmalig eingelesene Messdatei · ') + time(current.lastModified)
      if (data.status === 'partial') note += ' · Daten unvollständig'
    } catch {
      if (revision === version) {
        forget()
        note = 'Messdatei fehlt, ist ungültig oder gehört zu einem anderen Thread.'
      }
    } finally { checking = false; draw() }
  }
  $('.metrics').onchange = e => {
    if (e.target.files[0]) loadFile(e.target.files[0], revision)
    e.target.value = ''
  }
  $('.bind').onclick = async () => {
    if (file) { forget(); draw(); return }
    if (!window.showOpenFilePicker) return $('.metrics').click()
    const version = ++revision
    try {
      const [picked] = await window.showOpenFilePicker({ types:[{ description:'Token Optimizer', accept:{'application/json':['.json']} }] })
      if (version !== revision) return
      handle = picked
      await loadFile(null, version)
      if (version !== revision || !window.FileSystemObserver) return
      watching = new FileSystemObserver(() => loadFile(null, version))
      await watching.observe(handle)
    } catch (e) {
      watching?.disconnect()
      watching = null
      if (e.name !== 'AbortError' && !file && revision === version) $('.metrics').click()
    }
  }
  const timer = setInterval(() => {
    if (document.hidden) return
    if (handle) loadFile(null, revision)
    else draw()
  }, 5000)
  if (chat) parent.prepend(host)
  else parent.append(host)
  draw()
  return { parent, chat, home, id, host, draw, remove() {
    clearInterval(timer)
    clearHandoff()
    forget()
    if (dialog.open) dialog.close()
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
  window.addEventListener('message', e => {
    if (!sessions.receive(e, window)) return
    if (['account/updated','account/login/completed'].includes(e.data.method)) {
      current?.remove()
      current = null
    }
    reconcile()
    current?.draw()
  })
  reconcile()
}
if (window === window.top && location.protocol === 'app:' && location.host === '-') start()
