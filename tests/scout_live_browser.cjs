// Run with node --test tests/scout_live_browser.cjs. No production data or media.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const {chromium} = require('playwright');

test('Studio, report reader and bot directory start one scoped Scout conversation', async t => {
  const browser = await chromium.launch({executablePath:process.env.CHROMIUM_PATH || '/usr/bin/chromium'});
  t.after(() => browser.close());
  const page = await browser.newPage({viewport:{width:375,height:760}});
  page.setDefaultTimeout(3000);
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  await page.route('http://localhost/**', route => route.fulfill({contentType:'text/html', body:
    '<html lang="nl"><main></main><div id="dir"><div class="bot-directory-summary"></div><article data-report-bot="a"><footer class="bot-directory-footer"></footer></article></div>'}));
  await page.goto('http://localhost/');
  await page.evaluate(() => {
    const rows = ['A','B'].map((bot,i) => ({bot, body:bot.repeat(210)+' end', run_at:'2026-01-01', at:1767225600, session_id:'id'+i}));
    Object.assign(window, {
      S:{activeProfile:'test'}, __GOV_ME__:{email:'test@example.test'},
      SYN:[], SPLive:{start:spec=>SYN.push(spec)}, SynthPulseWorkspace:{allowed:()=>true,permitted:()=>true},
      SynPulseFriendlyTools:{bots:{avatarHtml:()=>''}}, li:()=>'', t:x=>x, esc:x=>String(x),
      _kanbanRenderMarkdown:body=>'<p>'+body+'</p>',
      api:async url=>{
        if (url==='/api/me/findings') return {findings:rows, next_before:'abc|id1'};
        if (url==='/api/me/findings?before=abc%7Cid1') return {findings:[{...rows[1],bot:'C',body:'older page'}]};
        if (url==='/api/me/findings?surface=scouts') return {findings:[...rows, {...rows[1],bot:'Quiet',body:'older',responsible:'quiet',kind:'scout'}]};
        if (url==='/api/me/findings?surface=org') return {findings:[],scout_findings:rows.map(r=>({...r,kind:'scout',responsible:'a'}))};
        if (url.startsWith('/api/kanban/waiting')) return {tasks:[{title:'Controleer voorraad'}]};
        return {};
      }
    });
  });
  for (const name of ['workplace','today','job-reports','org-updates']) {
    await page.addScriptTag({path:path.join(__dirname,'../static/'+name+'.js')});
  }
  await page.addStyleTag({path:path.join(__dirname,'../static/workplace.css')});
  await page.evaluate(() => SPWorkplace.render(document.querySelector('main')));
  await page.click('main [data-finding-index="1"] [data-finding-live]');
  await page.click('main [data-finding-index="0"] [data-finding-read]');
  const prev = page.locator('dialog [data-reader-prev]'), next = page.locator('dialog [data-reader-next]');
  assert.ok(await prev.isDisabled());
  await next.click();
  assert.equal(await page.textContent('dialog h2'),'B');
  await next.click();
  assert.ok(await next.isDisabled());
  assert.equal(await page.textContent('dialog h2'),'C');
  assert.equal(await page.textContent('dialog nav span'),'3 / 3');
  assert.ok(await page.locator('dialog nav').evaluate(n=>n.scrollWidth <= n.clientWidth));
  await prev.click();
  await prev.click();
  assert.ok(await prev.isDisabled());
  await next.click();
  await next.click();
  await page.click('dialog [data-finding-live]');
  await page.click('[data-today-live]');
  await page.click('[data-finding-feed=scouts]');
  await page.click('main [data-finding-index="1"] [data-finding-read]');
  await next.click();
  assert.ok(await next.isDisabled());
  await page.click('dialog [data-finding-live]');
  await page.evaluate(() => SPOrgUpdates.mountDirectory(document.getElementById('dir')));
  await page.click('#dir article [data-finding-live]');
  await page.click('#dir article [data-updates="scouts"]');
  await page.click('[data-step="1"]');
  await page.click('.sp-bot-bubble [data-read]');
  assert.ok(await next.isDisabled());
  await prev.click();
  assert.equal(await page.textContent('dialog h2'),'A');
  await next.click();
  await page.click('dialog [data-finding-live]');
  await page.click('main [data-finding-index="0"] [data-finding-read]');
  await page.evaluate(()=>{
    Object.assign(window,{
      _currentPanel:'chat',_pendingSelections:[],_profileMatchesActiveProfile:()=>true,
      _openSidebarSession:async row=>{S.session=row;},
      _addNamedContextBlock:(text,name)=>{_pendingSelections.push({id:'selected',name,text});return 'selected';}
    });
  });
  await page.click('dialog [data-reader-chat]');
  await page.waitForFunction(()=>window._pendingSelections.length===1);
  assert.match(await page.evaluate(()=>SPReportView.selectedScoutContext('id0')),/A{210} end/);
  assert.equal(await page.evaluate(()=>SPReportView.selectedScoutContext('id1')),'');
  assert.equal(await page.evaluate(()=>{_pendingSelections=[];return SPReportView.selectedScoutContext('id0');}),'');
  await page.click('main [data-finding-index="0"] [data-finding-read]');
  await page.evaluate(()=>{ S.activeProfile='other'; });
  await next.click();
  assert.equal(await page.locator('dialog[open]').count(),0);
  await page.click('main [data-finding-index="0"] [data-finding-live]');
  await page.click('#dir article [data-finding-live]');
  const starts = await page.evaluate(()=>SYN);
  assert.deepEqual(starts.map(s=>s.mode),['scout','scout','today','scout','scout','scout']);
  assert.ok(starts.every(s=>s.listen));
  assert.deepEqual(starts.filter(s=>s.mode==='scout').map(s=>s.context),['B','older page','older','A','B'].map(c=>c.startsWith('older')?c:c.repeat(210)+' end'));
  assert.match(starts[2].context,/Controleer voorraad/);
  assert.match(starts[2].context,/A{210} end/);
  assert.deepEqual(errors,[]);
});
