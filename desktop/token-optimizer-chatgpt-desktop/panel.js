// Port the trusted, fixed dashboard template to a component with scoped DOM.
// Only JSON from the selected report crosses the data boundary.
function openReport(container) {
  const page = container.ownerDocument
  const root = container.attachShadow({mode:'open'})
  const style = page.createElement('style')
  style.textContent = /* REPORT_CSS */ ""
  style.textContent += `
    #to-shell { height:100%; display:flex; flex-direction:column; font:14px/1.5 system-ui,sans-serif }
    #to-start { max-width:36rem; margin:auto; padding:24px; overflow:auto }
    #to-start h2 { font-size:23px; font-weight:650 }
    #to-start p { margin:12px 0; color:var(--muted,inherit) }
    #to-start button,#to-disconnect { font:inherit; font-weight:550; color:inherit; cursor:pointer;
      padding:6px 12px; border:1px solid var(--edge,currentColor); border-radius:8px; background:transparent }
    #to-start button:hover,#to-disconnect:hover { background:var(--track,#8882) }
    #to-connect { margin-top:6px }
    #to-shell button:focus-visible { outline:2px solid var(--accent,currentColor) }
    #to-toolbar:not([hidden]) { display:flex; align-items:center; gap:8px; flex-wrap:wrap;
      font-size:12px; padding:8px 108px 8px 14px; min-height:50px }
    #to-status { flex:1 1 190px }
    #to-shell .theme-toggle { top:8px; right:12px }
    #to-shell .report { min-height:0; flex:1; overflow:auto }
    #to-shell .layout { width:100%; height:100% }
    @media (max-width:768px) { #to-shell .layout { height:auto } }
  `
  const shell = page.createElement('div')
  shell.id = 'to-shell'
  shell.innerHTML = `
    <section id="to-start" lang="de">
      <h2>Lokaler Profilbericht</h2>
      <p>Wähle die Datei <b>dashboard.json</b> aus deinem Testprofil.
        Sie kann Projektnamen und Audit-Auszüge enthalten.</p>
      <input id="to-local" type="file" accept=".json" hidden>
      <button type="button" id="to-import">Einmal öffnen</button>
      <button type="button" id="to-connect">Datei verbinden</button>
      <p id="to-explain">Bei einer Verbindung werden Änderungen an der Datei automatisch angezeigt,
        solange der Profilbericht geöffnet ist.</p>
      <p id="to-note" role="status">Mit dem Installer-Befehl „report“ kannst du die Datei erstellen.</p>
    </section>
    <div id="to-toolbar" lang="de" hidden><span id="to-status" role="status"></span>
      <button type="button" id="to-disconnect">Trennen</button></div>`
  root.append(style, shell)
  const node = id => root.getElementById(id)
  const start = node('to-start'), toolbar = node('to-toolbar'), status = node('to-status')
  const picker = node('to-local'), connect = node('to-connect'), note = node('to-note')
  const once = node('to-import'), disconnect = node('to-disconnect')
  if (!globalThis.showOpenFilePicker) connect.hidden = node('to-explain').hidden = true
  let current, view
  function stop(message) {
    clearInterval(current?.timer)
    current?.observer?.disconnect()
    current = null
    view?.dispose()
    view = null
    toolbar.hidden = true
    shell.prepend(start)
    note.textContent = message
    connect.disabled = once.disabled = false
  }
  disconnect.onclick = () => { stop('Du kannst eine andere Datei auswählen.'); once.focus() }

  const active = job => current === job && container.isConnected
  const visible = () => !page.hidden && !container.hidden
  async function load(job, single, force = false) {
    if (!active(job)) return
    if (force) job.refresh = true
    if (view && !visible()) return
    if (job.busy) { if (force) job.changed = true; return }
    job.busy = true
    try {
      if (job.handle?.queryPermission && await job.handle.queryPermission({mode:'read'}) !== 'granted') throw Error()
      if (!active(job)) return
      const file = single || await job.handle.getFile()
      if (!active(job)) return
      if (file.name !== 'dashboard.json' || file.size > 16 * 1024 * 1024) throw Error()
      const stamp = file.lastModified + ':' + file.size
      if (!job.refresh && stamp === job.stamp) return
      if (view?.editing()) {
        status.textContent = 'Aktualisierung pausiert. Bitte die Vorschau schließen oder Notiz und Auswahl leeren.'
        return
      }
      const text = await file.text()
      if (!active(job) || job.changed || (view && !visible())) return
      if (view?.editing()) return
      const data = JSON.parse(text, (key, value) => {
        if (/^(__proto__|password|private_key|api_key|auth_token|access_token|refresh_token|client_secret|authorization|cookie)$/i.test(key)
            || (typeof value === 'number' && !Number.isFinite(value))) throw Error()
        return value
      })
      const object = x => x && typeof x === 'object' && !Array.isArray(x)
      if (data?.runtime !== 'codex' || !object(data.snapshot?.components) || !object(data.snapshot?.totals)) throw Error()
      const selected = view?.wrap.querySelector('.nav-item.active')
      const scroll = view?.wrap.querySelector('.main-col').scrollTop || 0
      const focused = selected && root.activeElement === selected
      const next = renderReport(page, data, selected?.dataset.view || '')
      view?.dispose()
      view = next
      start.remove()
      toolbar.hidden = false
      shell.append(view.wrap)
      view.wrap.querySelector('.main-col').scrollTop = scroll
      if (focused) view.wrap.querySelector('.nav-item.active')?.focus({preventScroll:true})
      else if (!job.stamp) disconnect.focus({preventScroll:true})
      job.stamp = stamp
      job.refresh = false
      disconnect.textContent = single ? 'Andere Datei' : 'Trennen'
      status.textContent = (single ? 'Einmal geöffnet' : 'Verbunden · automatische Aktualisierung') +
        ' · Datei vom ' + new Date(file.lastModified).toLocaleString('de-DE')
    } catch {
      if (active(job) && !job.changed) stop('Ungültiger Bericht. Bitte Datei und Leserechte prüfen und erneut öffnen.')
    } finally {
      job.busy = false
      if (job.changed && active(job)) {
        job.changed = false
        void load(job, null, true)
      }
    }
  }
  once.onclick = () => picker.click()
  picker.onchange = () => {
    const file = picker.files[0]
    picker.value = ''
    if (!file || current) return
    connect.disabled = once.disabled = true
    current = {}
    void load(current, file)
  }
  connect.onclick = async () => {
    if (current) return
    connect.disabled = once.disabled = true
    const job = current = {}
    try {
      const [handle] = await globalThis.showOpenFilePicker({
        types:[{description:'Codex-Profilbericht', accept:{'application/json':['.json']}}]
      })
      if (!active(job)) return
      if (handle.name !== 'dashboard.json') throw Error()
      job.handle = handle
      await load(job)
      if (!active(job)) return
      // Some hosts have no observer or lose notifications on atomic replace.
      job.timer = setInterval(() => load(job), 5000)
      if (globalThis.FileSystemObserver) {
        try {
          job.observer = new FileSystemObserver(() => load(job, null, true))
          await job.observer.observe(handle)
          if (!active(job)) job.observer.disconnect()
        } catch { job.observer?.disconnect() }
      }
    } catch (error) {
      if (active(job)) stop(error.name === 'AbortError' ? 'Auswahl abgebrochen.' :
        'Verbindung fehlgeschlagen. Prüfe den Dateinamen oder wähle „Einmal öffnen“.')
    }
  }
  return () => { stop(''); container.remove() }
}

// Each generation gets its own scoped document, event listeners and DB state.
// Initialize the detached view before replacing the previous one.
function renderReport(page, report, selected) {
  const wrap = page.createElement('div')
  wrap.className = 'report'
  wrap.innerHTML = /* REPORT_BODY */ ""
  const controller = new AbortController()
  const bus = new EventTarget()
  const location = {protocol:'file:',hash:selected}
  const history = {replaceState:(_, unused, hash) => { location.hash = hash }}
  const localStorage = {
    getItem:key => globalThis.localStorage.getItem('token-optimizer.report.' + key),
    setItem:(key, value) => globalThis.localStorage.setItem('token-optimizer.report.' + key, value)
  }
  let ready
  const document = {
    body:wrap, documentElement:wrap,
    querySelector:s => wrap.querySelector(s), querySelectorAll:s => wrap.querySelectorAll(s),
    getElementById:id => wrap.querySelector('#' + CSS.escape(id)),
    createElement:tag => page.createElement(tag),
    addEventListener(type, handler) {
      if (type === 'DOMContentLoaded') ready = handler
      else wrap.addEventListener(type, handler, {signal:controller.signal})
    }
  }
  const window = Object.assign(bus, {
    document, location, history, localStorage,
    matchMedia:query => {
      const media = globalThis.matchMedia(query)
      const listen = fn => media.addEventListener('change',fn,{signal:controller.signal})
      return {get matches() { return media.matches }, addListener:listen, addEventListener:(_, fn) => listen(fn)}
    }
  })
  // Parse dynamic markup only in an inert template. Recreate a limited set
  // of display elements, never move the parsed nodes into the host document.
  const allowed = new Set(('div span p strong b i em code pre br small h1 h2 h3 h4 ul li label input ' +
    'button select option textarea table thead tbody tr th td details summary section a svg title path ' +
    'line text circle polyline rect g').split(' '))
  function clean(markup) {
    const tpl = page.createElement('template')
    tpl.innerHTML = String(markup)
    function clone(node, target, depth) {
      if (node.nodeType === 3) { target.append(node.data); return }
      const tag = node.localName
      if (depth > 90 || !allowed.has(tag)) return
      const result = node.namespaceURI === 'http://www.w3.org/2000/svg'
        ? page.createElementNS(node.namespaceURI,tag) : page.createElement(tag)
      for (const {name, value} of node.attributes) {
        if (/^(class|title|id|role|tabindex|for|value|colspan|rowspan|open|selected|checked|disabled|hidden|placeholder|readonly|aria-[\w-]+|data-[\w-]+)$/.test(name)) {
          result.setAttribute(name,value)
        } else if (name === 'type' && tag === 'input' && /^(checkbox|radio|text|number|search)$/.test(value)) {
          result.setAttribute(name,value)
        } else if (name === 'style') {
          for (const key of node.style) {
            const v = node.style.getPropertyValue(key)
            if (!key.startsWith('--') && !/url|image|expression|attr\(|[\\@]/i.test(v)) result.style.setProperty(key,v)
          }
        } else if (/^(viewBox|width|height|x|x1|x2|y|y1|y2|cx|cy|r|points|d|transform|fill|stroke|stroke-width|stroke-linecap|stroke-dasharray|opacity|font-size|text-anchor)$/.test(name)
            && !/url|[\\@]/i.test(value)) {
          result.setAttribute(name,value)
        } else if (tag === 'a' && name === 'href' && value === '#manage') {
          result.addEventListener('click',() => wrap.querySelector('[data-view="manage"]')?.click())
        }
      }
      if (tag === 'button') result.type = 'button'
      for (const child of node.childNodes) clone(child,result,depth+1)
      target.append(result)
    }
    const fragment = page.createDocumentFragment()
    for (const node of tpl.content.childNodes) clone(node,fragment,0)
    return fragment
  }
  function safeTarget(el) {
    return {set html(value) { el.replaceChildren(clean(value)) }}
  }
  /* REPORT_SCRIPTS */
  window.__TOKEN_DATA__ = report
  try { ready() } catch (error) { controller.abort(); throw error }
  // Upstream navigation uses anchors without href. Make them keyboard-operable
  // and focusable so a refresh can return focus to the selected view.
  for (const link of wrap.querySelectorAll('.nav-item[data-view]')) {
    link.tabIndex = 0
    link.setAttribute('role','button')
    link.addEventListener('keydown', event => {
      if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); link.click() }
    })
  }
  return {
    wrap,
    editing: () => !!(wrap.querySelector('#notes-input')?.value ||
      wrap.querySelector('[data-toggle] input:checked, .skill-archive-check:checked, #prompt-modal-overlay.visible, .cmd-toast') ||
      Object.keys(window._pendingManageCmds || {}).length),
    dispose() { controller.abort(); wrap.remove() }
  }
}
