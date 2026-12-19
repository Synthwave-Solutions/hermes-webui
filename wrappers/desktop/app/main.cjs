const { app, BrowserWindow, Menu, WebContentsView, ipcMain, session } = require('electron')
const { createHash } = require('node:crypto')
const path = require('node:path')
const fs = require('node:fs')
const { pathToFileURL } = require('node:url')
const { parseServer, trusted, probe, openTunnel } = require('./server.cjs')
const { configureMedia } = require('./permissions.cjs')
const { createDemo } = require('./demo.cjs')

const settingsPath = path.join(__dirname, 'settings.html')
const backgroundColor = '#0a111e'
const isolation = {
  sandbox: true, contextIsolation: true, nodeIntegration: false,
  webviewTag: false, spellcheck: false, devTools: false
}
const offline = 'Geen verbinding. Controleer Tailscale, de server-URL en of SynthPulse actief is.'
let win, current, saved, configPath

function showState(state) {
  win.webContents.send('state', { busy: false, ...state })
}

function resize() {
  const [width, height] = win.getContentSize()
  const y = current?.demo ? 56 : 0
  current?.view?.setBounds({ x: 0, y, width, height: height - y })
}

function disconnect() {
  const prior = current
  current = null
  if (!prior) return
  clearTimeout(prior.timer)
  prior.controller?.abort()
  prior.tunnel?.close()
  if (prior.view) {
    win.contentView.removeChildView(prior.view)
    prior.view.webContents.close()
  }
  if (prior.profile) {
    prior.profile.webRequest.onBeforeRequest((_, done) => done({ cancel: true }))
    prior.profile.setPermissionCheckHandler(() => false)
    prior.profile.setPermissionRequestHandler((_, __, done) => done(false))
    prior.profile.setDisplayMediaRequestHandler(null)
    prior.profile.closeAllConnections().catch(() => {})
  }
}

function settings(value = saved, error = '') {
  disconnect()
  win.webContents.focus()
  showState({ value, error })
}

async function openDemo() {
  if (current?.demo) return
  disconnect()
  const attempt = { demo: true }
  current = attempt
  showState({ demo: true })
  const leave = () => { if (current === attempt) settings() }
  const failed = () => { if (current === attempt) settings(saved, 'De lokale demo kon niet worden geopend.') }
  try {
    const { view, url } = createDemo(isolation, leave)
    attempt.view = view
    view.webContents.on('render-process-gone', failed)
    await view.webContents.loadURL(url)
    if (current !== attempt) return
    resize()
    win.contentView.addChildView(view)
    view.webContents.focus()
  } catch { failed() }
}

async function connect(value) {
  if (current) return
  let server
  try { server = parseServer(value) } catch (e) { return showState({ error: e.message }) }
  const attempt = { controller: new AbortController() }
  current = attempt
  showState({ busy: true, value: server.origin })
  const failed = () => { if (current === attempt) settings(server.origin, offline) }
  try {
    const address = await probe(server, attempt.controller.signal)
    if (current !== attempt) return
    const tunnel = await openTunnel(server, address)
    if (current !== attempt) return tunnel.close()
    attempt.tunnel = tunnel
    const partition = 'persist:server-' + createHash('sha256').update(server.origin).digest('hex')
    const profile = session.fromPartition(partition)
    attempt.profile = profile
    await profile.setProxy({
      mode: 'fixed_servers', proxyRules: 'http://127.0.0.1:' + tunnel.port, proxyBypassRules: '<-loopback>'
    })
    if (current !== attempt) return
    profile.webRequest.onBeforeRequest(({ url, resourceType }, done) => {
      done({ cancel: current !== attempt || !trusted(server, url, resourceType === 'webSocket') })
    })

    // No preload or IPC bridge is ever installed in the remote WebContents.
    const view = new WebContentsView({ webPreferences: { ...isolation, session: profile } })
    attempt.view = view
    const wc = view.webContents
    configureMedia(profile, win, wc, server)
    wc.setWindowOpenHandler(() => ({ action: 'deny' }))
    const guard = event => {
      if (!trusted(server, event.url)) event.preventDefault()
    }
    wc.on('will-frame-navigate', guard)
    wc.on('will-redirect', guard)
    wc.on('render-process-gone', failed)
    wc.on('did-fail-load', (_, code, __, ___, main) => {
      if (main && code !== -3) failed()
    })
    attempt.timer = setTimeout(failed, 30000)
    await wc.loadURL(server.origin + '/?source=pwa')
    if (current !== attempt) return
    clearTimeout(attempt.timer)
    if (!trusted(server, wc.getURL())) return failed()
    if (saved !== server.origin) {
      fs.writeFileSync(configPath, server.origin, { mode: 0o600 })
      saved = server.origin
    }
    resize()
    win.contentView.addChildView(view)
    wc.focus()

    async function check() {
      try {
        if (await probe(server, attempt.controller.signal) !== address) return failed()
      } catch { return failed() }
      if (current === attempt) attempt.timer = setTimeout(check, 20000)
    }
    attempt.timer = setTimeout(check, 20000)
  } catch { failed() }
}

function createWindow() {
  win = new BrowserWindow({
    width: 1240, height: 840, minWidth: 420, minHeight: 540,
    title: 'SynthPulse', backgroundColor, icon: path.join(__dirname, 'icon.png'),
    webPreferences: { ...isolation, preload: path.join(__dirname, 'preload.cjs') }
  })
  win.on('resize', resize)
  win.on('app-command', (_, command) => {
    if (command === 'browser-backward' && current?.demo) settings()
  })
  win.on('close', disconnect)
  win.on('closed', () => { win = null })
  win.webContents.on('will-navigate', event => event.preventDefault())
  win.webContents.setWindowOpenHandler(() => ({ action: 'deny' }))
  win.webContents.on('did-finish-load', () => {
    if (current?.demo) return showState({ demo: true })
    if (!current) saved ? connect(saved) : settings()
  })
  win.loadFile(settingsPath)
}

app.enableSandbox()
app.whenReady().then(() => {
  configPath = path.join(app.getPath('userData'), 'server.txt')
  try { saved = parseServer(fs.readFileSync(configPath, 'utf8')).origin } catch { saved = '' }
  const fromSettings = event => win && event.sender === win.webContents &&
    event.senderFrame === win.webContents.mainFrame && event.senderFrame.url === pathToFileURL(settingsPath).href
  ipcMain.on('connect', (event, value) => { if (fromSettings(event)) connect(value) })
  ipcMain.on('demo', (event, active) => {
    if (!fromSettings(event)) return
    if (active === true) openDemo()
    if (active === false && current?.demo) settings()
  })
  Menu.setApplicationMenu(Menu.buildFromTemplate([
    { label: 'SynthPulse', submenu: [
      { label: 'Serverinstellingen…', accelerator: 'CmdOrCtrl+,', click: () => { if (win) settings() } },
      { label: 'Opnieuw verbinden', accelerator: 'CmdOrCtrl+R', click: () => {
        if (win && saved && !current?.demo) { disconnect(); connect(saved) }
      } },
      { type: 'separator' }, { role: 'quit' }
    ] },
    { role: 'editMenu' }, { role: 'windowMenu' }
  ]))
  createWindow()
})
app.on('window-all-closed', () => app.quit())
