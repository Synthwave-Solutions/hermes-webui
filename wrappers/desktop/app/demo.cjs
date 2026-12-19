const { app, protocol, session, WebContentsView } = require('electron')
const { readFile } = require('node:fs/promises')
const { randomUUID } = require('node:crypto')
const path = require('node:path')

const scheme = 'synthpulse-demo'
const base = scheme + '://offline/'
const assets = Object.entries(require('./demo-files.cjs'))
const policy = [
  "default-src 'none'", "script-src 'self'", "style-src 'self'", "img-src 'self'",
  "form-action 'none'", "base-uri 'none'", "frame-ancestors 'none'", "worker-src 'none'"
].join('; ')

// Resolve relative asset paths without exposing file:// to the demo renderer.
protocol.registerSchemesAsPrivileged([{ scheme, privileges: { standard: true } }])

function createDemo(isolation, leave) {
  const root = app.isPackaged ? path.join(__dirname, '../demo') : path.join(__dirname, '../../demo/site')
  const profile = session.fromPartition('demo-' + randomUUID(), { cache: false })
  profile.enableNetworkEmulation({ offline: true })
  profile.setPermissionCheckHandler(() => false)
  profile.setPermissionRequestHandler((_, __, done) => done(false))
  profile.setDisplayMediaRequestHandler((_, done) => done({}))
  profile.on('will-download', event => event.preventDefault())
  const files = new Map(assets.map(([file, type]) => [base + file, { file, type }]))
  profile.webRequest.onBeforeRequest(({ url }, done) => done({ cancel: !files.has(url) }))
  profile.protocol.handle(scheme, async request => {
    const asset = files.get(request.url)
    if (!asset || request.method !== 'GET') return new Response(null, { status: 404 })
    return new Response(await readFile(path.join(root, asset.file)), {
      headers: { 'Content-Type': asset.type, 'Content-Security-Policy': policy }
    })
  })

  const view = new WebContentsView({ webPreferences: { ...isolation, session: profile } })
  const wc = view.webContents
  wc.setWindowOpenHandler(() => ({ action: 'deny' }))
  wc.on('will-frame-navigate', event => event.preventDefault())
  wc.on('will-redirect', event => event.preventDefault())
  wc.on('before-input-event', (event, key) => {
    if (key.type === 'keyDown' && (key.key === 'Escape' || key.key === 'BrowserBack' ||
        ((key.alt || key.meta) && key.key === 'ArrowLeft'))) {
      event.preventDefault()
      leave()
    }
  })
  wc.once('destroyed', () => profile.protocol.unhandle(scheme))
  return { view, url: base + 'index.html' }
}

module.exports = { createDemo }
