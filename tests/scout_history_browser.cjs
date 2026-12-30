// Run with node --test tests/scout_history_browser.cjs. Synthetic data only.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const {chromium} = require('playwright');

test('history pages back per Scout and restores handled updates', async t => {
  const browser = await chromium.launch({executablePath:process.env.CHROMIUM_PATH || '/usr/bin/chromium'});
  t.after(() => browser.close());
  const page = await browser.newPage({viewport:{width:375,height:800}});
  page.setDefaultTimeout(4000);
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  await page.route('http://localhost/**', r => r.fulfill({contentType:'text/html', body:'<html lang="nl"><main></main></html>'}));
  await page.goto('http://localhost/');
  await page.evaluate(() => {
    const all = Array.from({length:7}, (_,i) => ({id:String(i).repeat(32), bot:i%2?'Sales':'Strategie', responsible:i%2?'b':'a', body:'Update '+i, run_at:'r'+i, at:1767225600-i, session_id:'s'+i, profile:'a', kind:'scout', handled:i===0}));
    Object.assign(window, {URLS:[], POSTS:[], S:{activeProfile:'t'}, __GOV_ME__:{email:'a@b.test'}, showToast(){}, SynthPulseWorkspace:{allowed:()=>true,permitted:()=>true},
      SynPulseFriendlyTools:{bots:{avatarHtml:()=>''}}, li:()=>'', t:x=>x, esc:String, _kanbanRenderMarkdown:x=>'<p>'+x+'</p>',
      api:async (url,opts) => {
        if (url.endsWith('/handled')) { const b=JSON.parse(opts.body); POSTS.push(b); all.find(r=>r.id===b.id).handled=b.handled; return b; }
        if (!url.startsWith('/api/me/findings')) return {};
        URLS.push(url);
        const q = new URL(url,'http://x').searchParams;
        if (q.get('surface') !== 'history') return {findings:structuredClone(all.filter(r=>!r.handled).slice(0,2))};
        const rows = all.filter(r => !q.get('bot') || r.responsible === q.get('bot')), from = q.get('before') ? rows.findIndex(r=>r.run_at===q.get('before').split('|')[0])+1 : 0;
        const list = rows.slice(from, from+3);
        return {findings:structuredClone(list), bots:[{id:'a',label:'Strategie'},{id:'b',label:'Sales'}], ...(from+3<rows.length ? {next_before:list.at(-1).run_at+'|x'} : {})};
      }});
  });
  for (const n of ['scout-status','workplace']) await page.addScriptTag({path:path.join(__dirname,'../static/'+n+'.js')});
  for (const n of ['scout-followups','workplace']) await page.addStyleTag({path:path.join(__dirname,'../static/'+n+'.css')});
  await page.evaluate(() => SPWorkplace.render(document.querySelector('main')));
  const count = n => page.waitForFunction(n => document.querySelectorAll('main .wp-finding:not([hidden])').length === n, n);
  await count(2);
  await page.click('[data-finding-feed=history]');
  await count(3);
  assert.match(await page.textContent('[data-finding-index="0"] .sp-done'), /Zet terug/);
  await page.click('[data-history-more]'); await count(6);
  await page.click('[data-history-more]'); await count(7);
  assert.equal(await page.locator('[data-history-more]').count(), 0);
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await page.click('[data-finding-index="0"] .sp-done');
  await page.waitForFunction(() => POSTS.length === 1 && !document.querySelector('[data-finding-index="0"] .is-done'));
  await page.click('[data-finding-index="1"] .sp-done');
  await page.waitForFunction(() => POSTS.length === 2 && document.querySelector('[data-finding-index="1"] .is-done'));
  assert.deepEqual(await page.evaluate(() => POSTS.map(p => p.handled)), [false,true]);
  await count(7);
  await page.selectOption('[data-history-bot]', 'b'); await count(3);
  assert.equal(await page.inputValue('[data-history-bot]'), 'b');
  // Per Scout leads straight to that Scout's history, and the reader pages inside it.
  await page.click('[data-finding-feed=scouts]'); await count(2);
  await page.click('[data-finding-index="0"] [data-finding-history]'); await count(3);
  assert.equal(await page.getAttribute('[data-finding-feed=history]','aria-pressed'), 'true');
  await page.click('[data-finding-index="2"] [data-finding-read]');
  await page.click('dialog [data-reader-next]');
  await page.waitForFunction(() => /4 \/ 4/.test(document.querySelector('dialog nav span').textContent));
  assert.match(await page.evaluate(() => URLS.at(-1)), /surface=history&bot=a&before=/);
  assert.deepEqual(errors, []);
});
