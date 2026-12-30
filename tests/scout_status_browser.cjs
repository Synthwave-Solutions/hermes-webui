// Run with node --test tests/scout_status_browser.cjs. Synthetic data only.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const {chromium} = require('playwright');

test('handled updates disappear with undo and busy Scouts are visible', async t => {
  const browser = await chromium.launch({executablePath:process.env.CHROMIUM_PATH || '/usr/bin/chromium'});
  t.after(() => browser.close());
  const page = await browser.newPage({viewport:{width:1000,height:760}});
  page.setDefaultTimeout(5000);
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  await page.route('http://localhost/**', route => route.fulfill({contentType:'text/html', body:
    '<html lang="nl"><main></main><div id="dir"><div class="bot-directory-summary"></div><article data-report-bot="b1"><footer class="bot-directory-footer"></footer></article></div></html>'}));
  await page.goto('http://localhost/');
  await page.evaluate(() => {
    const all = [0,1,2].map(i => ({id:String(i).repeat(32), bot:'Bot '+i, body:'Bevinding '+i, run_at:'2026-01-01', at:1767225600-i,
      session_id:'s'+i, profile:'b'+i, responsible:'b'+i, job_name:'Scout '+i, kind:'scout', store:'b'+i, job_id:'j'+i}));
    const done = new Set(), feed = () => structuredClone(all.filter(r => !done.has(r.id)));
    Object.assign(window, {
      POSTS:[], OPENED:[], RUN:[], FAIL:false,
      S:{activeProfile:'test'}, __GOV_ME__:{email:'test@example.test'}, showToast:x=>{window.TOAST=x;},
      SynthPulseWorkspace:{allowed:()=>true,permitted:()=>true},
      SynPulseFriendlyTools:{bots:{avatarHtml:()=>''}}, li:()=>'', t:x=>x, esc:x=>String(x),
      _kanbanRenderMarkdown:body=>'<p>'+body+'</p>', _currentPanel:'chat',
      _profileMatchesActiveProfile:()=>true, _openSidebarSession:async row=>{OPENED.push(row.session_id); S.session=row;},
      api:async (url,opts) => {
        if (url==='/api/me/findings/handled') {
          if (FAIL) throw new Error('down');
          const b = JSON.parse(opts.body); POSTS.push(b); b.handled ? done.add(b.id) : done.delete(b.id); return b;
        }
        if (url==='/api/me/scouts-running') return {running:structuredClone(RUN), now:Date.now()/1000};
        if (url==='/api/me/findings?surface=org') return {findings:[], scout_findings:feed()};
        if (url.startsWith('/api/me/findings')) return {findings:feed()};
        return {};
      }
    });
  });
  for (const name of ['scout-status','workplace','today','job-reports','org-updates']) await page.addScriptTag({path:path.join(__dirname,'../static/'+name+'.js')});
  await page.addStyleTag({path:path.join(__dirname,'../static/workplace.css')});
  await page.evaluate(() => { SPWorkplace.render(document.querySelector('main')); SPOrgUpdates.mountDirectory(document.getElementById('dir')); });
  const cards = page.locator('main .wp-finding');
  await page.waitForFunction(() => document.querySelectorAll('main .wp-finding').length === 3);
  await page.waitForSelector('#dir article [data-updates=scouts]');

  // Tick off, everywhere, and undo.
  await cards.nth(1).locator('[data-finding-done]').click();
  await page.waitForFunction(() => document.querySelectorAll('main .wp-finding').length === 2);
  await page.waitForSelector('#dir article [data-updates=scouts]', {state:'detached'});
  await page.click('.sp-undo button');
  await page.waitForFunction(() => document.querySelectorAll('main .wp-finding').length === 3);
  await page.waitForSelector('#dir article [data-updates=scouts]');
  assert.deepEqual(await page.evaluate(() => POSTS.map(p => p.handled)), [true,false]);

  // A failed save brings the update back.
  await page.evaluate(() => { FAIL = true; });
  await cards.nth(0).locator('[data-finding-done]').click();
  await page.waitForFunction(() => window.TOAST && document.querySelectorAll('main .wp-finding').length === 3);
  await page.evaluate(() => { FAIL = false; });

  // The reader and the bubble offer the same action.
  await cards.nth(0).locator('[data-finding-read]').click();
  await page.click('dialog [data-finding-done]');
  await page.waitForFunction(() => document.querySelectorAll('main .wp-finding').length === 2);
  assert.equal(await page.locator('dialog').count(), 0);

  // Closing the reader checks activity at once. The strip opens the conversation.
  await cards.nth(0).locator('[data-finding-read]').click();
  await page.evaluate(() => { RUN = [{session_id:'s1',profile:'b1',responsible:'b1',store:'b1',job_id:'j1',bot:'Bot 1',job_name:'Scout 1',kind:'scout',activity:'chat',started_at:Date.now()/1000-130}]; });
  await page.click('dialog [data-reader-close]');
  await page.waitForSelector('main [data-scout-activity] button', {timeout:1200});
  assert.match(await page.textContent('main [data-scout-activity] button'), /Bot 1werkt aan je bericht · al 2 min/);
  assert.ok(await page.locator('main .wp-finding [data-scout-slot=s1]').isVisible());
  assert.ok(await page.locator('main .wp-finding [data-scout-slot=s2]').isHidden());
  assert.match(await page.textContent('#dir article > .sp-busy'), /Scout bezig/);
  await page.click('main [data-scout-activity] button');
  assert.deepEqual(await page.evaluate(() => OPENED), ['s1']);

  // It disappears by itself when the run ends.
  await page.evaluate(() => { RUN = []; });
  await page.waitForFunction(() => document.querySelector('main [data-scout-activity]').hidden && !document.querySelector('#dir article > .sp-busy'), null, {timeout:9000});
  assert.deepEqual(errors, []);
});
