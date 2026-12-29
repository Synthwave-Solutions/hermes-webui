// The real Connect button and paste-back dialog with synthetic values; all network blocked.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {chromium} = require(process.env.PLAYWRIGHT_MODULE_PATH || 'playwright');
const root = path.join(__dirname, '../..');
const output = process.env.SYNTHPULSE_QA_OUTPUT;
const locale = name => Object.fromEntries([...fs.readFileSync(path.join(root, 'static/i18n', name + '.js'), 'utf8')
  .matchAll(/^\s*("(?:integrations|vault)_\w+"):\s*("(?:[^"\\]|\\.)*"),?$/gm)].map(m => [JSON.parse(m[1]), JSON.parse(m[2])]));

(async () => {
  if (output) fs.mkdirSync(output, {recursive: true});
  const browser = await chromium.launch({headless: true, executablePath: process.env.CHROMIUM_PATH || undefined});
  try {
    for (const [lang, width, height] of [['nl', 1200, 800], ['en', 390, 740]]) {
      const page = await browser.newPage({viewport: {width, height}});
      page.setDefaultTimeout(5000);
      const errors = [];
      page.on('pageerror', error => errors.push(error.message));
      await page.route('**/*', route => route.abort());
      await page.setContent('<!doctype html><html class="dark"><body><div id="list"></div></body></html>');
      for (const file of ['style.css', 'workspace-clarity.css']) await page.addStyleTag({path: path.join(root, 'static', file)});
      await page.evaluate(texts => {
        window.$ = id => document.getElementById(id);
        window.S = {session: null}; window.t = key => texts[key] || key; window.showToast = text => { window.toast = text; };
        window.calls = []; window.fail = ''; window.popups = 0; window.open = () => { popups++; return null; };
        window.api = async (url, options = {}) => {
          if (options.method !== 'POST') return {connections: [], providers: []};
          calls.push({url, body: JSON.parse(options.body)});
          if (url.endsWith('/connect')) return {status: 'native_oauth', provider_config_key: 'lovable-mcp', display_name: 'Lovable (MCP)',
            authorize_url: 'https://lovable.dev/oauth/authorize?state=s', redirect_uri: 'http://127.0.0.1:42817/callback'};
          if (fail) throw Error(fail);
          return {status: 'connected'};
        };
      }, locale(lang));
      for (const file of ['integrations.js', 'integration-hub.js', 'vault.js']) await page.addScriptTag({path: path.join(root, 'static', file)});
      await page.evaluate(() => { window._intgRefreshConnections = async () => { window.refreshed = true; }; window.done = _intgConnect('lovable-mcp'); });
      const dialog = page.getByRole('dialog');
      await dialog.waitFor();
      const link = dialog.getByRole('link');
      assert.equal(await link.getAttribute('href'), 'https://lovable.dev/oauth/authorize?state=s');
      assert.equal(await link.getAttribute('rel'), 'noopener noreferrer');
      assert.match(await dialog.innerText(), lang === 'nl' ? /niet laadt/ : /does not load/);
      const box = await dialog.boundingBox();
      assert.ok(box.x >= 0 && box.x + box.width <= width && box.height <= height, 'fits the screen');
      assert.equal(await dialog.evaluate(el => el.scrollWidth <= el.clientWidth), true, 'no sideways scrolling');
      if (output) await page.screenshot({path: path.join(output, `lovable-${lang}-${width}.png`)});
      const field = dialog.locator('[name=callback_url]');
      const address = 'http://127.0.0.1:42817/callback?code=c&state=s';
      await page.evaluate(() => { fail = 'Not the right address.'; });
      await field.fill('wrong'); await dialog.locator('[type=submit]').click();
      await dialog.getByText('Not the right address.').waitFor();
      assert.equal(await field.inputValue(), '');
      await page.evaluate(() => { fail = ''; });
      await field.fill(address); await dialog.locator('[type=submit]').click();
      await dialog.waitFor({state: 'detached'});
      await page.evaluate(() => done);
      assert.deepEqual(await page.evaluate(() => calls.at(-1)), {url: '/api/integrations/native-oauth/complete',
        body: {provider_config_key: 'lovable-mcp', callback_url: address}});
      assert.equal(await page.evaluate(() => popups), 0);
      assert.equal(await page.evaluate(() => refreshed), true);
      assert.deepEqual(errors, []);
      await page.close();
    }
    console.log('native-oauth: ok');
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
