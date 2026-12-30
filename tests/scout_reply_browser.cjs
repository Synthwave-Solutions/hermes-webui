// Run with node --test tests/scout_reply_browser.cjs. No production data.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const {chromium} = require('playwright');

async function open(t, pane) {
  const browser = await chromium.launch({executablePath:process.env.CHROMIUM_PATH || '/usr/bin/chromium'});
  t.after(() => browser.close());
  const page = await browser.newPage({viewport:{width:1200,height:800}});
  page.setDefaultTimeout(5000);
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  await page.route('http://localhost/**', route => route.fulfill({contentType:'text/html', body:
    route.request().url().includes('pane=1') ? '<p>pane</p><script>'+pane+'</script>' : '<html lang="en"><main></main></html>'}));
  await page.goto('http://localhost/');
  await page.evaluate(() => {
    window.ASKED = [];
    const rows = ['A','B'].map((bot,i) => ({bot, body:bot+' draft text', run_at:'2026-01-0'+(i+1), at:1767225600+i, session_id:'id'+i, profile:'bot'+i}));
    Object.assign(window, {S:{activeProfile:'test'}, __GOV_ME__:{email:'test@example.test'},
      SynthPulseWorkspace:{allowed:()=>true,permitted:()=>true},
      SynPulseFriendlyTools:{bots:{avatarHtml:()=>''}}, li:()=>'', t:x=>x, esc:x=>String(x),
      _kanbanRenderMarkdown:body=>'<p>'+body+'</p>',
      api:async url => url.startsWith('/api/me/findings') ? {findings:rows} : {}});
  });
  await page.addScriptTag({path:path.join(__dirname,'../static/workplace.js')});
  await page.addStyleTag({path:path.join(__dirname,'../static/workplace.css')});
  await page.evaluate(() => SPWorkplace.render(document.querySelector('main')));
  await page.click('main [data-finding-index="0"] [data-finding-read]');
  return {page, errors, field:page.locator('dialog .wp-reader-reply textarea'), send:page.locator('dialog .wp-reader-reply button'),
    frame:page.locator('dialog iframe'), next:page.locator('dialog [data-reader-next]'), prev:page.locator('dialog [data-reader-prev]')};
}

test('a reply opens that exact conversation inside the reader and is sent once', async t => {
  const {page, errors, field, send, frame, next} = await open(t, 'window.SPPaneAsk=async x=>{parent.ASKED.push(x);return true;}');
  assert.ok(await send.isDisabled());
  await field.fill('first line');
  await field.press('Shift+Enter');
  assert.equal(await page.evaluate(() => ASKED.length), 0);
  await field.fill('Make it shorter');
  await field.press('Enter');
  await field.press('Enter').catch(() => {});
  await page.waitForFunction(() => ASKED.length > 0);
  const asked = await page.evaluate(() => ASKED);
  assert.equal(asked.length, 1);
  assert.equal(asked[0].sid, 'id0');
  assert.equal(asked[0].text, 'Make it shorter');
  assert.equal(asked[0].context, 'A draft text');
  assert.match(await frame.getAttribute('src'), /\?pane=1&compact=1&session=id0&bot=A$/);
  await page.locator('dialog .wp-reader-reply').waitFor({state:'hidden'});
  assert.ok((await frame.boundingBox()).height > 300);
  assert.ok(await page.locator('dialog .wp-finding-body').isVisible());
  assert.equal(await page.evaluate(() => S.activeProfile), 'test');
  await next.click();
  assert.equal(await frame.count(), 0);
  assert.ok(await field.isVisible());
  assert.equal(await field.inputValue(), '');
  assert.deepEqual(errors, []);
});

test('a refused conversation keeps the text, and drafts belong to one update', async t => {
  const {page, errors, field, send, frame, next, prev} = await open(t, 'window.SPPaneAsk=async()=>false');
  await field.fill('Please send it');
  await next.click();
  assert.equal(await field.inputValue(), '');
  await prev.click();
  assert.equal(await field.inputValue(), 'Please send it');
  await send.click();
  await page.locator('dialog .wp-reader-reply p:not([hidden])', {hasText:'could not open here'}).waitFor();
  assert.equal(await frame.count(), 0);
  assert.equal(await field.inputValue(), 'Please send it');
  assert.ok(await send.isEnabled());
  await page.click('dialog [data-reader-close]');
  await page.click('main [data-finding-index="0"] [data-finding-read]');
  assert.equal(await field.inputValue(), 'Please send it');
  assert.deepEqual(errors, []);
});

test('a discussed update reopens its conversation, also right after replying', async t => {
  const {page, errors, field, frame, next} = await open(t, 'window.SPPaneAsk=async x=>{parent.ASKED.push(x);return true;};window.SPPaneShow=async x=>{parent.ASKED.push({show:x});return true;}');
  await field.fill('Go');
  await field.press('Enter');
  await page.locator('dialog .wp-reader-reply').waitFor({state:'hidden'});
  await page.click('dialog [data-reader-close]');
  await page.click('main [data-finding-index="0"] [data-finding-read]');
  await page.waitForFunction(() => ASKED.length === 2);
  assert.deepEqual(await page.evaluate(() => ASKED[1]), {show:{sid:'id0', runAt:'2026-01-01'}});
  await page.locator('dialog .wp-reader-reply').waitFor({state:'hidden'});
  assert.ok((await frame.boundingBox()).height > 300);
  await next.click();
  assert.equal(await frame.count(), 0);
  assert.ok(await field.isVisible());
  // The server knows about conversations from another device or an earlier day.
  await page.click('dialog [data-reader-close]');
  await page.evaluate(() => { const old = api; window.api = async url => { const r = await old(url); r.findings?.forEach(x => { x.chatted = x.bot === 'B'; }); return r; }; SPWorkplace.render(document.querySelector('main')); });
  await page.waitForTimeout(200);
  await page.click('main [data-finding-index="1"] [data-finding-read]');
  await page.waitForFunction(() => ASKED.length === 3);
  assert.equal(await page.evaluate(() => ASKED[2].show.sid), 'id1');
  assert.deepEqual(errors, []);
});
