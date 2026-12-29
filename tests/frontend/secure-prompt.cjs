// Real card, form and Bot Screen code with synthetic values; all network blocked.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {chromium} = require(process.env.PLAYWRIGHT_MODULE_PATH || 'playwright');
const root = path.join(__dirname, '../..');
const output = process.env.SYNTHPULSE_QA_OUTPUT;

(async () => {
  if (output) fs.mkdirSync(output, {recursive: true});
  const browser = await chromium.launch({headless: true, executablePath: process.env.CHROMIUM_PATH || undefined});
  try {
    const page = await browser.newPage({viewport: {width: 1200, height: 800}});
    page.setDefaultTimeout(5000);
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.route('**/*', route => route.abort());
    await page.setContent('<!doctype html><html class="dark"><body><div id="composerWrap" class="composer-wrap"><textarea id="msg"></textarea></div><button id="intgCustomApi" hidden>Add</button></body></html>');
    for (const file of ['style.css', 'workspace-clarity.css']) await page.addStyleTag({path: path.join(root, 'static', file)});
    await page.evaluate(() => {
      window.$ = id => document.getElementById(id);
      window.S = {session: {session_id: 'chat1'}};
      window.t = key => key;
      window.showToast = () => {};
      window.calls = []; window.pending = null; window.fail = 0;
      window.api = async (url, options = {}) => {
        if (options.method !== 'POST') return url.includes('secure-prompt') ? {pending} : {};
        calls.push({url, body: JSON.parse(options.body)});
        if (fail) { const e = Error('This name exists.'); e.status = fail; throw e; }
        return {ok: true};
      };
      window.ask = (id, kind) => { pending = {id, kind, site: 'shop.test', origin: 'https://shop.test', expires_at: Date.now() / 1000 + 60}; return SynthPulseSecurePrompt.sync('chat1'); };
    });
    for (const file of ['integrations.js', 'integration-hub.js', 'vault.js', 'secure-prompt.js']) await page.addScriptTag({path: path.join(root, 'static', file)});
    const card = page.locator('.secure-prompt');

    await page.evaluate(() => ask('p1', 'save_login'));
    assert.equal(await card.locator('[name=password]').getAttribute('type'), 'password');
    await card.locator('[name=identifier]').fill('me@shop.test');
    await page.evaluate(() => ask('p1', 'save_login'));
    assert.equal(await card.locator('[name=identifier]').inputValue(), 'me@shop.test', 'a repeated event keeps typed input');
    if (output) await page.screenshot({path: path.join(output, 'card-desktop.png')});
    await card.locator('[name=password]').fill('synthetic-pw');
    await page.setViewportSize({width: 390, height: 700});
    const box = await card.boundingBox();
    assert.ok(box.x >= 0 && box.x + box.width <= 390, 'fits a phone');
    if (output) await page.screenshot({path: path.join(output, 'card-phone.png')});
    await page.evaluate(() => { fail = 409; });
    await card.locator('[type=submit]').click();
    await card.getByText('expired').waitFor();
    assert.equal(await card.locator('[name=password]').inputValue(), '', 'secret cleared before sending');
    await page.evaluate(() => { fail = 0; });
    await card.locator('[name=identifier]').fill('me@shop.test');
    await card.locator('[name=password]').fill('synthetic-pw');
    await card.locator('[type=submit]').click();
    await card.waitFor({state: 'detached'});
    assert.deepEqual(await page.evaluate(() => calls.at(-1)), {url: '/api/secure-prompt/respond',
      body: {session_id: 'chat1', id: 'p1', values: {identifier: 'me@shop.test', password: 'synthetic-pw'}}});

    await page.evaluate(() => ask('p2', 'code'));
    await card.getByRole('button', {name: 'Not now'}).click();
    await card.waitFor({state: 'detached'});
    assert.equal(await page.evaluate(() => calls.at(-1).body.decline), true);
    await page.evaluate(() => ask('p3', 'unlock'));
    await page.evaluate(() => { S.session.session_id = 'chat2'; pending = null; return SynthPulseSecurePrompt.sync('chat2'); });
    assert.equal(await card.count(), 0, 'switching chats removes the card');

    await page.setViewportSize({width: 1200, height: 800});
    await page.evaluate(() => { window.loadIntegrations = async () => {}; return _intgEnable('private-api-generic'); });
    const dialog = page.getByRole('dialog');
    await dialog.locator('[name=name]').fill('Mollie');
    await dialog.locator('[name=base_url]').fill('https://api.mollie.com');
    if (output) await page.screenshot({path: path.join(output, 'custom-api.png')});
    await dialog.locator('[type=submit]').click();
    await dialog.waitFor({state: 'detached'});
    assert.deepEqual(await page.evaluate(() => calls.at(-1)), {url: '/api/integrations/custom-api',
      body: {name: 'Mollie', base_url: 'https://api.mollie.com', header: 'Authorization', prefix: 'Bearer'}});
    assert.deepEqual(errors, []);

    // An abandoned takeover on a stopped screen: Hand back is visible and works.
    const screen = await browser.newPage({viewport: {width: 420, height: 300}});
    screen.setDefaultTimeout(5000);
    const posts = [];
    let holder = 'human';
    await screen.route('**/*', async route => {
      const url = new URL(route.request().url());
      if (url.pathname === '/api/bot-screen') {
        const body = route.request().postDataJSON();
        if (body) posts.push(body.action);
        if (body?.action === 'confirm') return route.fulfill({json: {challenge: 'c'}});
        if (body?.action === 'recover') holder = 'agent';
        const rights = {view: true, control: true, admin: true};
        return route.fulfill({json: body || url.searchParams.get('bot')
          ? {running: false, can_start: true, holder, mine: false, private: holder === 'human', rights} : {bots: [{id: 'bot1', rights}], csrf: 'x'}});
      }
      const file = path.join(root, url.pathname);
      if (!url.pathname.startsWith('/static/') || !fs.existsSync(file)) return route.fulfill({status: 404});
      return route.fulfill({contentType: file.endsWith('.css') ? 'text/css' : file.endsWith('.html') ? 'text/html' : 'text/javascript', body: fs.readFileSync(file)});
    });
    await screen.goto('http://localhost:9/static/bot-screens.html?embedded=1&bot=bot1');
    await screen.locator('#recover').waitFor();
    if (output) await screen.screenshot({path: path.join(output, 'hand-back.png')});
    await screen.locator('#recover').click();
    await screen.locator('#confirm').click();
    await screen.locator('#recover').waitFor({state: 'hidden'});
    assert.deepEqual(posts, ['confirm', 'recover']);
    console.log('secure prompt, custom API form and hand back: ok');
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exit(1); });
