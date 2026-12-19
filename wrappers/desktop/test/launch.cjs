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

  const openDemo = async () => {
    assert.equal(await js('document.querySelector("#demo")?.textContent'), 'Lokale demo')
    await js('document.querySelector("#demo").click()')
    await until(() => win.contentView.children.length === 1)
    const page = win.contentView.children[0].webContents
    assert.ok(!page.session.isPersistent())
    assert.equal(await page.executeJavaScript('typeof require + "/" + typeof window.settings'), 'undefined/undefined')
    assert.ok(await page.executeJavaScript('document.querySelector("main").textContent.includes("Noordlicht")'))
    assert.ok(await page.executeJavaScript('document.querySelector("img").naturalWidth > 0'))
    assert.equal(await page.executeJavaScript('document.querySelector("nav button").getAttribute("aria-current")'), 'page')
    await page.executeJavaScript('document.querySelectorAll("nav button")[1].click()')
    assert.equal(await page.executeJavaScript('document.querySelectorAll("nav button")[1].getAttribute("aria-current")'), 'page')
    const ownFile = require('node:url').pathToFileURL(__filename).href
    await assert.rejects(page.session.fetch(ownFile))
    assert.equal(await js('document.querySelector("#leave").innerText'), 'Sluit demo')
    for (const url of [ownFile, 'https://example.invalid/', new URL('other.js', page.getURL()).href]) {
      assert.equal(await page.executeJavaScript('fetch(' + JSON.stringify(url) + ').then(() => true, () => false)'), false)
    }
    return page
  }
  const closeDemo = async page => {
    await js('document.querySelector("#leave").click()')
    await until(async () => !win.contentView.children.length && page.isDestroyed() &&
      await js('!document.querySelector("main").hidden'))
  }
  await closeDemo(await openDemo())
  assert.equal(fs.existsSync(path.join(profile, 'server.txt')), false)
  const again = await openDemo()
  again.sendInputEvent({ type: 'keyDown', keyCode: 'Escape' })
  await until(() => !win.contentView.children.length && again.isDestroyed())

  // Opt in only with a test server. No login, microphone or user actions.
  const url = process.env.SYNTHPULSE_TEST_SERVER
  if (url) {
    await submit(url)
    await until(() => win.contentView.children.length === 1)
    const remote = win.contentView.children[0].webContents
    assert.ok(new URL(remote.getURL()).origin === new URL(url).origin)
    assert.equal(await remote.executeJavaScript('typeof require + "/" + typeof window.settings'), 'undefined/undefined')
    if (process.env.SYNTHPULSE_TEST_REVIEW === '1') {
      // The review page deliberately blocks even same-origin fetch requests.
      assert.ok(await remote.executeJavaScript('document.querySelector("main").textContent.includes("Noordlicht")'))
      assert.equal(await remote.executeJavaScript('fetch("/health").then(() => true, () => false)'), false)
      await remote.executeJavaScript('document.querySelectorAll("nav button")[3].click()')
      assert.ok(await remote.executeJavaScript('Boolean(document.querySelector("progress"))'))
    } else {
      assert.equal(await remote.executeJavaScript('fetch("/health").then(res => res.status)'), 200)
    }
    Menu.getApplicationMenu().items[0].submenu.items[0].click()
    await until(() => win.contentView.children.length === 0)
    assert.ok(await js('document.querySelector("input").value') === new URL(url).origin)
    assert.ok(fs.readFileSync(path.join(profile, 'server.txt'), 'utf8') === new URL(url).origin)
    const offline = await openDemo()
    Menu.getApplicationMenu().items[0].submenu.items[1].click()
    await delay(250)
    assert.equal(win.contentView.children[0].webContents, offline)
    await closeDemo(offline)
    assert.equal(fs.readFileSync(path.join(profile, 'server.txt'), 'utf8'), new URL(url).origin)
  }
  console.log('SynthPulse desktop checks passed')
  app.quit()
}

testLaunch().catch(error => {
  console.error(error.message)
  app.exit(1)
})
