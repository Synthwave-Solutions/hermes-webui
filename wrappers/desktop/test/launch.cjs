// Run with Electron on a desktop or under xvfb. No user profile is opened.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')
const { setTimeout: delay } = require('node:timers/promises')
const { app, BrowserWindow, Menu } = require('electron')

const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'synthpulse-test-'))
app.setPath('userData', profile)
require('../app/main.cjs')

async function until(check) {
  for (let n = 0; n < 180; n++) {
    if (await check()) return
    await delay(250)
  }
  throw Error('Timed out waiting for desktop state')
}

async function testLaunch() {
  await app.whenReady()
  const win = BrowserWindow.getAllWindows()[0]
  const js = code => win.webContents.executeJavaScript(code)
  await until(() => js('Boolean(document.querySelector("form") && window.settings)'))
  const submit = value => js('document.querySelector("input").value=' + JSON.stringify(value) +
    '; document.querySelector("form").requestSubmit()')
  await submit('https://example.com')
  await until(() => js('document.querySelector("[role=status]").textContent.includes("server-URL")'))
  assert.equal(win.contentView.children.length, 0)
  assert.equal(fs.existsSync(path.join(profile, 'server.txt')), false)

  // Opt in only with a test server. No login, microphone or user actions.
  const url = process.env.SYNTHPULSE_TEST_SERVER
  if (url) {
    await submit(url)
    await until(() => win.contentView.children.length === 1)
    const remote = win.contentView.children[0].webContents
    assert.ok(new URL(remote.getURL()).origin === new URL(url).origin)
    assert.equal(await remote.executeJavaScript('typeof require + "/" + typeof window.settings'), 'undefined/undefined')
    assert.equal(await remote.executeJavaScript('fetch("/health").then(res => res.status)'), 200)
    Menu.getApplicationMenu().items[0].submenu.items[0].click()
    await until(() => win.contentView.children.length === 0)
    assert.ok(await js('document.querySelector("input").value') === new URL(url).origin)
    assert.ok(fs.readFileSync(path.join(profile, 'server.txt'), 'utf8') === new URL(url).origin)
  }
  console.log('SynthPulse desktop checks passed')
  app.quit()
}

testLaunch().catch(error => {
  console.error(error.message)
  app.exit(1)
})
