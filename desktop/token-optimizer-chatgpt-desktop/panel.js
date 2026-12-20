// Port the trusted, fixed dashboard template to a component with scoped DOM.
// Only JSON from the selected report crosses the data boundary.
function openReport(container) {
  const page = container.ownerDocument
  const root = container.attachShadow({mode:'open'})
  const wrap = page.createElement('div')
  wrap.className = 'report'
  const style = page.createElement('style')
  style.textContent = /* REPORT_CSS */ ""
  wrap.innerHTML = /* REPORT_BODY */ ""
  root.append(style, wrap)
  const controller = new AbortController()
  const bus = new EventTarget()
  const location = {protocol:'file:',hash:''}
  const history = {replaceState:(_, unused, hash) => { location.hash = hash }}
  const localStorage = {
    getItem:key => globalThis.localStorage.getItem('token-optimizer.report.' + key),
    setItem:(key, value) => globalThis.localStorage.setItem('token-optimizer.report.' + key, value)
  }
  const document = {
    body:wrap, documentElement:wrap,
    querySelector:s => root.querySelector(s), querySelectorAll:s => root.querySelectorAll(s),
    getElementById:id => root.getElementById(id),
    createElement:tag => page.createElement(tag),
    addEventListener:(type, handler) => root.addEventListener(type, handler, {signal:controller.signal})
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
          result.addEventListener('click',() => root.querySelector('[data-view="manage"]')?.click())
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
  root.dispatchEvent(new Event('DOMContentLoaded'))
  return () => { controller.abort(); container.remove() }
}
