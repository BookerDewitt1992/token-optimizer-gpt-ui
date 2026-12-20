// Real Firefox in an empty profile. No web server, account, model, or live files.
'use strict'
const assert = require('node:assert/strict')
const { execFileSync } = require('node:child_process')
const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')
const { firefox } = require('playwright')

const report = {
  runtime: 'codex', runtime_label: 'Codex', version: 'test-42',
  generated_at: '2026-03-01T04:05:06Z',
  snapshot: {
    components: { agents_md_global: { tokens: 432, exists: true } },
    totals: { estimated_total: 432, controllable_tokens: 432 },
    context_window: 8192
  },
  plan: '## Quick Wins\n- [ ] **Kurze Testnotiz**: Testinhalt (~42 tokens)\n',
  audit: {}
}

function request(env, method, params) {
  // A finite input file guarantees EOF for the long-running stdio server,
  // including when a sandbox retains a duplicate of the stdin pipe.
  const file = path.join(env.TMPDIR, 'request.json')
  fs.writeFileSync(file, JSON.stringify({ jsonrpc:'2.0', id:1, method, params }) + '\n', {mode:0o600})
  const fd = fs.openSync(file, 'r')
  let raw
  try {
    raw = execFileSync('python3', ['-I', '-B', 'dashboard.py'], {
      cwd:__dirname, env, encoding:'utf8', stdio:[fd,'pipe','pipe'], timeout:15000
    })
  } finally { fs.closeSync(fd) }
  const { result, error } = JSON.parse(raw)
  assert.equal(error, undefined)
  return result
}

async function checkViews(frame) {
  await frame.locator('.layout').waitFor({ state: 'visible' })
  assert.equal(await frame.locator('#footer-version').textContent(), 'vtest-42')
  assert.equal(await frame.locator('#hero-total').textContent(), '432')
  assert.equal(await frame.locator('#to-start').count(), 0)
  const theme = frame.locator('#theme-toggle')
  const before = await theme.getAttribute('aria-pressed')
  await theme.click()
  assert.notEqual(await theme.getAttribute('aria-pressed'), before)
  const nav = frame.locator('.nav-item')
  assert.equal(await nav.count(), 11)
  for (const link of await nav.all()) {
    const name = await link.getAttribute('data-view')
    await link.click()
    const active = frame.locator('#view-' + name + '.active')
    await active.waitFor({ state: 'visible' })
    assert.equal(await active.locator('[id^="render-err-"]').count(), 0, name + ' render failed')
    if (name === 'quick') assert.match(await active.innerText(), /Kurze Testnotiz/)
  }
}

async function checkRefresh(page, panel) {
  // Use real Firefox OPFS in a disposable origin. Only the picker is stubbed.
  const context = page.context()
  await context.route('**/*', route => route.request().url() === 'https://optimizer.test/report'
    ? route.fulfill({ contentType:'text/html', body:'<div id="mount" style="height:760px"></div>' })
    : route.abort())
  // Firefox rejects even intercepted navigations with NS_ERROR_OFFLINE.
  await context.setOffline(false)
  await page.goto('https://optimizer.test/report')
  await context.setOffline(true)
  await page.clock.install()
  await page.evaluate(async data => {
    const dir = await navigator.storage.getDirectory()
    const file = await dir.getFileHandle('dashboard.json', { create:true })
    window.writeReport = async version => {
      const writer = await file.createWritable()
      await writer.write(JSON.stringify({...data,version}))
      await writer.close()
    }
    await window.writeReport('initial')
    window.showOpenFilePicker = async () => [file]
    window.FileSystemObserver = undefined
  }, report)
  await page.addScriptTag({ content:panel + '\nwindow.closeReport = openReport(document.getElementById("mount"))' })
  const mount = page.locator('#mount')
  const connect = mount.locator('#to-connect')
  const version = mount.locator('#footer-version')
  const disconnect = mount.locator('#to-disconnect')
  const ready = name => mount.getByText('v' + name, {exact:true}).waitFor({state:'attached'})
  await connect.click()
  await ready('initial')
  await mount.locator('.nav-item[data-view="quick"]').press('Enter')
  await mount.locator('#notes-input').fill('Entwurf')
  await page.evaluate(() => window.writeReport('changed-longer'))
  await page.clock.fastForward(5100)
  await mount.getByText(/Aktualisierung pausiert/).waitFor()
  assert.equal(await version.textContent(), 'vinitial')
  assert.equal(await mount.locator('#notes-input').inputValue(), 'Entwurf')
  await mount.locator('#notes-input').fill('')
  await mount.locator('.nav-item[data-view="quick"]').focus()
  await page.clock.fastForward(5100)
  await ready('changed-longer')
  await mount.locator('#view-quick.active').waitFor()
  assert.equal(await mount.evaluate(n => n.shadowRoot.activeElement?.dataset.view), 'quick')
  await disconnect.click()
  await connect.waitFor()
  assert.equal(await version.count(), 0)
  // Control event delivery, timestamps and permission loss independently.
  await page.evaluate(data => {
    window.counts = {reads:0, releases:0, prompts:0}
    window.permission = 'granted'
    window.sample = data
    window.FileSystemObserver = class {
      constructor(callback) { this.callback = callback }
      observe() { window.changed = this.callback }
      disconnect() { window.counts.releases++ }
    }
    window.showOpenFilePicker = async () => [{
      name:'dashboard.json',
      queryPermission:async () => window.permission,
      requestPermission:async () => { window.counts.prompts++; return 'denied' },
      getFile: async () => {
        window.counts.reads++
        const file = new File([JSON.stringify(window.sample)],'dashboard.json',{lastModified:1000})
        if (window.delay) await new Promise(resolve => { window.finishRead = resolve })
        return file
      }
    }]
  }, report)
  await connect.click()
  await ready('test-42')
  await mount.evaluate(n => { n.hidden = true })
  await page.evaluate(() => { window.sample.version = 'test-43'; return window.changed() })
  await page.clock.fastForward(5100)
  assert.equal(await page.evaluate(() => window.counts.reads), 1)
  await mount.evaluate(n => { n.hidden = false })
  // The earlier notification must be remembered even though size and mtime
  // did not change and no second notification arrives after switching tabs.
  await page.clock.fastForward(5100)
  await ready('test-43')
  await page.evaluate(() => { window.permission = 'prompt'; return window.changed() })
  await connect.waitFor()
  assert.equal(await version.count(), 0)
  assert.deepEqual(await page.evaluate(() => window.counts), {reads:2, releases:1, prompts:0})
  await page.evaluate(() => { window.permission = 'granted' })
  await connect.click()
  await ready('test-43')
  await page.evaluate(() => { window.sample.runtime = 'claude'; return window.changed() })
  await connect.waitFor()
  assert.equal(await version.count(), 0)
  await page.evaluate(() => { window.sample.runtime = 'codex' })
  await connect.click()
  await ready('test-43')
  await page.evaluate(() => { window.delay = true; window.changed() })
  await page.waitForFunction(() => window.finishRead != null)
  await disconnect.click()
  await page.evaluate(() => { window.finishRead(); window.delay = false; window.finishRead = null })
  await connect.waitFor()
  assert.equal(await version.count(), 0)
  await connect.click()
  await ready('test-43')
  await page.evaluate(() => { window.delay = true; window.changed() })
  await page.waitForFunction(() => window.finishRead != null)
  const reads = await page.evaluate(() => {
    window.closeReport()
    window.finishRead()
    window.changed()
    return window.counts.reads
  })
  await page.clock.fastForward(10100)
  assert.equal(await mount.count(), 0)
  assert.deepEqual(await page.evaluate(() => window.counts), {reads, releases:4, prompts:0})
}

async function run() {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'optimizer-dashboard-'))
  let browser
  try {
    const env = {
      PATH: '/usr/bin:/bin', HOME: tmp, TMPDIR: tmp, LANG: 'C.UTF-8',
      CODEX_HOME: path.join(tmp, '.codex'), XDG_RUNTIME_DIR: tmp
    }
    const panel = execFileSync('python3', ['-B', '-c',
      'import renderer_package,sys;sys.stdout.buffer.write(renderer_package.panel_code())'
    ], { cwd: __dirname, env, encoding: 'utf8', stdio:['ignore','pipe','pipe'] })
    const { resources } = request(env, 'resources/list', {})
    const { contents } = request(env, 'resources/read', { uri: resources[0].uri })
    const mcp = contents[0].text
    const file = path.join(env.CODEX_HOME, '_backups/token-optimizer/dashboard.html')
    fs.mkdirSync(path.dirname(file), { recursive: true })
    fs.writeFileSync(file, '<script>\nwindow.__TOKEN_DATA__ = ' + JSON.stringify(report) +
      ';\n</script><script>throw new Error("untrusted report code")</script>', { mode: 0o600 })
    browser = await firefox.launch({ headless: true, env })
    const context = await browser.newContext({ offline: true, serviceWorkers: 'block' })
    const errors = []
    const requests = []
    context.on('request', r => requests.push(r.url()))
    for (const [mode, width, html] of [['panel', 1280, panel], ['mcp', 470, mcp]]) {
      const page = await context.newPage()
      page.setDefaultTimeout(5000)
      page.on('pageerror', e => errors.push(e.message))
      page.on('console', msg => { if (msg.type() === 'error') errors.push(msg.text()) })
      await page.setViewportSize({ width, height: 810 })
      const calls = []
      await page.exposeFunction('onMessage', ({ method, params }) => {
        calls.push(method)
        if (method === 'ui/initialize') return { protocolVersion: '2026-01-26' }
        if (method === 'tools/call') return request(env, method, params)
      })
      if (mode === 'panel') {
        await page.setContent('<div id="mount" style="height:780px"></div>')
        await page.addScriptTag({ content:html + '\nopenReport(document.getElementById("mount"))' })
      } else await page.evaluate(html => {
        const iframe = document.createElement('iframe')
        iframe.sandbox = 'allow-scripts'
        iframe.style = 'width:100%;height:780px;border:0'
        window.addEventListener('message', async event => {
          if (event.source !== iframe.contentWindow) return
          const result = await window.onMessage(event.data)
          if (event.data.id) event.source.postMessage({ jsonrpc:'2.0', id:event.data.id, result }, '*')
        })
        iframe.srcdoc = html
        document.body.append(iframe)
      }, html)
      const frame = mode === 'panel' ? page.locator('#mount') : page.frameLocator('iframe')
      await frame.locator('#to-start').waitFor({ state:'visible' })
      assert.equal(await frame.locator('.layout').isVisible(), false)
      if (mode === 'panel') {
        const input = frame.locator('#to-local')
        assert.ok(await frame.locator('#to-connect').isHidden())
        const chooser = page.waitForEvent('filechooser')
        await frame.locator('#to-import').click()
        await (await chooser).setFiles({ name:'unrelated.json', mimeType:'application/json',
          buffer: Buffer.from(JSON.stringify(report)) })
        await frame.getByText('Ungültiger Bericht.', { exact:false }).waitFor()
        await input.setInputFiles({ name: 'dashboard.json', mimeType:'application/json',
          buffer: Buffer.from(JSON.stringify({ ...report, runtime: 'claude' })) })
        await frame.getByText('Ungültiger Bericht.', { exact:false }).waitFor()
        await input.setInputFiles({ name:'dashboard.json', mimeType:'application/json',
          buffer: Buffer.from(JSON.stringify(report)) })
      } else {
        const button = frame.locator('#to-open-dashboard')
        await frame.getByText('Nur Anzeige.', { exact:false }).waitFor()
        assert.deepEqual(calls, ['ui/initialize', 'ui/notifications/initialized'])
        await button.click()
      }
      await checkViews(frame)
      if (mode === 'panel') {
        await frame.locator('#to-disconnect').click()
        await frame.locator('#to-start').waitFor()
        await checkRefresh(page, panel)
        console.log('Connected report, paused edits, permission loss and cleanup passed')
      }
      assert.deepEqual(calls, mode === 'panel' ? [] : ['ui/initialize', 'ui/notifications/initialized', 'tools/call'])
      await page.close()
      console.log(mode + ': 11 views and theme passed at ' + width + 'px')
    }
    assert.deepEqual(errors, [])
    assert.deepEqual(requests, ['https://optimizer.test/report'])
    console.log('Offline component and MCP App passed in Firefox ' + browser.version())
  } finally {
    if (browser) await browser.close()
    fs.rmSync(tmp, { recursive:true, force:true })
  }
}
run().catch(error => { console.error(error); process.exitCode = 1 })
