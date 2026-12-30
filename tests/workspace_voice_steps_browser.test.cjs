// Isolated Chromium regressions. Production renderers and event handlers run
// unchanged; no server, microphone, provider, or real approval is contacted.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {before, after, test} = require('node:test');
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const origin = 'https://workspace-ui-fixture.invalid';
const index = fs.readFileSync('static/index.html', 'utf8');
const voiceStart = index.indexOf('<section id="realtimeVoiceBar"');
const voiceEnd = index.indexOf('\n    <div class="messages-shell">', voiceStart);
assert(voiceStart >= 0 && voiceEnd > voiceStart, 'production voice markup exists');
let browser;
before(async () => { browser = await chromium.launch({headless:true, executablePath:process.env.CHROMIUM_PATH || undefined}); });
after(async () => { await browser?.close(); });

async function scene(t) {
  const context = await browser.newContext({serviceWorkers:'block', locale:'en-US'});
  t.after(() => context.close());
  const requests = [], errors = [];
  await context.route('**/*', route => {
    if (route.request().url() === origin + '/') return route.fulfill({contentType:'text/html', body:
      '<!doctype html><html lang="en"><button id="btnRealtimeVoice">Voice</button>' +
      '<textarea id="msg">Unsent draft</textarea>' + index.slice(voiceStart, voiceEnd) +
      '<div id="steps"></div></html>'});
    const url = new URL(route.request().url());
    if (url.origin === origin && ['/static/i18n.js', '/static/i18n/en.js'].includes(url.pathname)) {
      return route.fulfill({contentType:'text/javascript', body:fs.readFileSync('.' + url.pathname, 'utf8')});
    }
    if (url.origin === origin && /^\/static\/connector-brands\/[a-z0-9-]+\.svg$/.test(url.pathname)) {
      return route.fulfill({contentType:'image/svg+xml', body:fs.readFileSync('.' + url.pathname)});
    }
    requests.push(route.request().url()); return route.abort('blockedbyclient');
  });
  if (context.routeWebSocket) await context.routeWebSocket('**/*', socket => { requests.push(socket.url()); socket.close(); });
  const page = await context.newPage();
  page.on('pageerror', error => errors.push(error.message));
  await page.goto(origin + '/');
  await page.addScriptTag({url:origin + '/static/i18n.js'});
  await page.evaluate(() => i18nReady);
  for (const file of ['icons.js', 'ui.js', 'connector-icons.js', 'tool-friendly.js', 'realtime_voice.js', 'work-steps.js']) {
    await page.addScriptTag({path:'static/' + file});
  }
  t.after(() => { assert.deepEqual(errors, [], 'no uncaught browser errors'); assert.deepEqual(requests, [], 'no external or server requests'); });
  return page;
}

test('voice renders an untitled task and keeps the written draft', async t => {
  const page = await scene(t);
  await page.evaluate(() => {
    synPulseVoice.d.status('muted', true);
    synPulseVoice.applySnapshot({tasks:[{task_id:'untitled', session_id:'child', status:'running', result:'Synthetic work'}]});
  });
  assert.equal(await page.locator('.realtime-voice-task-title').textContent(), 'Background task');
  assert.equal(await page.locator('.realtime-voice-task-status').textContent(), 'Running');
  assert.equal(await page.locator('#msg').inputValue(), 'Unsent draft');
});

test('voice sparse approval keeps exact child identity and exposes both choices', async t => {
  const page = await scene(t);
  await page.evaluate(() => {
    window.__approvals = [];
    synPulseVoice.d.status('muted', true);
    synPulseVoice.approveTask = (...args) => __approvals.push(args);
    synPulseVoice.applySnapshot({tasks:[{task_id:'approve-task', session_id:'child', status:'waiting_approval', title:'Synthetic action', approval:{approval_id:'approval-qa'}}]});
  });
  assert.equal(await page.locator('.realtime-voice-task > div').textContent(), 'Open task in a new tabThis action needs approval.Allow onceDeny');
  assert.equal(await page.locator('[data-approval-choice="once"]').isEnabled(), true);
  assert.equal(await page.locator('[data-approval-choice="deny"]').isEnabled(), true);
  await page.locator('[data-approval-choice="deny"]').click();
  assert.deepEqual(await page.evaluate(() => __approvals), [['approve-task', 'approval-qa', 'deny']]);
});

test('Transparent Stream Enter and Space toggle a tool detail exactly once', async t => {
  const page = await scene(t);
  await page.evaluate(() => {
    const row = buildToolCard({name:'read_file', args:{path:'synthetic.txt'}, snippet:'Synthetic detail', done:true, tid:'transparent-qa'});
    document.getElementById('steps').append(row);
    _wireTransparentHeaderToggle(row.querySelector('.tool-card-header'));
  });
  const header = page.locator('#steps .tool-card-header'), card = page.locator('#steps .tool-card');
  await header.focus();
  await page.keyboard.press('Enter');
  assert.equal(await header.getAttribute('aria-expanded'), 'true');
  assert.equal(await card.evaluate(node => node.classList.contains('open')), true);
  await page.keyboard.press('Space');
  assert.equal(await header.getAttribute('aria-expanded'), 'false');
  assert.equal(await card.evaluate(node => node.classList.contains('open')), false);
  await header.click();
  assert.equal(await header.getAttribute('aria-expanded'), 'true');
});

test('compact steps preserve keyboard access and honest running, stopped, and unconfirmed states', async t => {
  const page = await scene(t);
  await page.evaluate(() => {
    document.getElementById('steps').innerHTML = '<div data-anchor-scene-owner="1"><div class="tool-call-group-summary"><span class="tool-call-group-chevron"></span></div><div id="rows"></div></div>';
    window.__rows = [
      {role:'tool', row_id:'read', status:'running', tool:{id:'read', name:'read_file', args:{path:'synthetic.txt'}, done:false}},
      {role:'tool', row_id:'stop', status:'cancelled', tool:{id:'stop', name:'terminal', done:false}},
      {role:'tool', row_id:'helper', status:'completed', tool:{id:'helper', name:'subagent_progress', args:{status:'running'}, done:true}},
    ];
    for (const row of __rows) document.getElementById('rows').append(_anchorSceneNodeForRow(row, {settled:false}));
    syncWorkStepOverview(document.querySelector('[data-anchor-scene-owner]'), __rows, {settled:false});
  });
  assert.equal(await page.locator('.work-step-summary').textContent(), '3 steps · 1 running · 1 stopped · 1 unconfirmed');
  assert.deepEqual(await page.locator('.work-step-number').allTextContents(), ['1','2','3']);
  const header = page.locator('#steps .tool-card-header').first();
  await header.focus(); await page.keyboard.press('Enter');
  assert.equal(await header.getAttribute('aria-expanded'), 'true');
  await page.keyboard.press('Space');
  assert.equal(await header.getAttribute('aria-expanded'), 'false');
  await page.evaluate(() => syncWorkStepOverview(document.querySelector('[data-anchor-scene-owner]'), __rows, {settled:true}));
  assert.equal(await page.locator('.work-step-summary').textContent(), '3 steps · 1 stopped · 2 unconfirmed');
});

test('live summary follows the active step without closing details or stealing focus', async t => {
  const page = await scene(t);
  await page.addStyleTag({path:'static/work-steps.css'});
  await page.evaluate(() => {
    window.S = {session:{session_id:'step-session'},messages:[]};
    document.getElementById('steps').innerHTML = `
      <div class="agent-activity-group tool-worklog-group activity open" data-tool-worklog-group="1"
        data-anchor-scene-owner="1" data-live-anchor-scene-owner="1" data-live-tool-worklog-group="1"
        data-activity-disclosure-key="live:test">
        <button class="tool-call-group-summary tool-worklog-summary" onclick="_toggleActivityGroup(this)">
          <span class="tool-worklog-label"></span><span class="tool-call-group-chevron"></span>
        </button>
        <div class="activity-body"><div class="worklog"><div class="tool-worklog-list"></div></div></div>
      </div>`;
    window.stepsData = [{role:'tool',row_id:'one',status:'running',
      tool:{id:'one',name:'read_file',args:{path:'synthetic.txt'},done:false}}];
    window.redraw = () => _renderAnchorSceneRowsIntoWorklog(
      document.querySelector('#steps .activity'), stepsData, {live:true,settled:false});
    redraw();
  });
  const summary = page.locator('#steps button.tool-worklog-summary');
  const title = summary.locator('.work-step-title');
  assert.equal(await summary.getAttribute('aria-expanded'), 'false');
  const initial = await title.textContent();
  const flow = await title.evaluateHandle(el => el.getAnimations().find(a => a.animationName === 'step-text-flow'));
  assert.equal(await flow.evaluate(a => a?.playState), 'running');
  assert.ok(initial && !initial.includes('synthetic.txt'));
  await summary.click();
  const header = page.locator('#steps .tool-card-header').first();
  await header.press('Enter');
  assert.equal(await header.getAttribute('aria-expanded'), 'true');
  await page.evaluate(() => {
    window.original = document.activeElement;
    stepsData[0].status = 'completed';
    Object.assign(stepsData[0].tool,{done:true,snippet:'Updated result'});
    stepsData.push({role:'tool',row_id:'two',status:'running',
      tool:{id:'two',name:'search_files',args:{pattern:'test'},done:false}});
    for(let i=0;i<8;i++) redraw();
  });
  assert.equal(await page.evaluate(() => original === document.activeElement && original.isConnected), true);
  assert.notEqual(await title.textContent(), initial);
  assert.equal(await title.evaluate((el, a) => el.getAnimations().includes(a), flow), true);
  assert.equal(await page.evaluate(() => document.getAnimations().filter(a => a.animationName === 'step-text-flow').length), 1);
  for (const media of [{reducedMotion:'reduce'}, {forcedColors:'active'}]) {
    await page.emulateMedia(media);
    assert.equal(await title.evaluate(el => getComputedStyle(el).backgroundImage), 'none');
    await page.emulateMedia({reducedMotion:'no-preference',forcedColors:'none'});
  }
  assert.equal(await title.evaluate(el => getComputedStyle(el).animationName), 'step-text-flow');
  assert.equal(await header.getAttribute('aria-expanded'), 'true');
  assert.equal(await page.locator('.tool-card-result').innerText(), 'Updated result');
  assert.deepEqual(await page.locator('.work-step-number').allTextContents(), ['1','2']);
  await summary.click();
  await page.evaluate(() => {
    stepsData[1].status = 'failed';
    Object.assign(stepsData[1].tool,{is_error:true,done:true});
    redraw();
  });
  assert.equal(await summary.getAttribute('aria-expanded'), 'false');
  assert.equal(await title.count(), 0);
  assert.equal(await page.evaluate(() => document.getAnimations().some(a => a.animationName === 'step-text-flow')), false);
  assert.match(await summary.textContent(), /1 failed/);
  await summary.click();
  assert.equal(await header.getAttribute('aria-expanded'), 'true');
  await header.press('Space');
  assert.equal(await header.getAttribute('aria-expanded'), 'false');
});

test('the live mark follows the active connector and the open row keeps its own logo', async t => {
  const page = await scene(t);
  await page.addStyleTag({path:'static/work-steps.css'});
  await page.evaluate(() => {
    window.S = {session:{session_id:'brand-session'},messages:[]};
    document.getElementById('steps').innerHTML = `
      <div class="agent-activity-group tool-worklog-group activity open" data-tool-worklog-group="1"
        data-anchor-scene-owner="1" data-live-anchor-scene-owner="1" data-live-tool-worklog-group="1"
        data-activity-disclosure-key="live:logos">
        <button class="tool-call-group-summary tool-worklog-summary" onclick="_toggleActivityGroup(this)">
          <span class="tool-worklog-label"></span><span class="tool-call-group-chevron"></span>
        </button>
        <div class="activity-body"><div class="worklog"><div class="tool-worklog-list"></div></div></div>
      </div>`;
    window.items = [{role:'tool',row_id:'1',status:'running',
      tool:{id:'1',name:'mcp__claude_ai_Gmail__search_threads',args:{query:'synthetic'},done:false}}];
    window.draw = () => _renderAnchorSceneRowsIntoWorklog(
      document.querySelector('#steps .activity'), items, {live:true,settled:false});
    draw();
  });
  const button = page.locator('#steps .tool-worklog-summary');
  const mark = button.locator('.step-app-icon');
  assert.equal(await mark.getAttribute('title'), 'Gmail');
  await button.click();
  const first = page.locator('#steps .tool-card-header').first();
  await first.press('Enter');
  await page.evaluate(() => {
    items[0].status = 'completed';
    items[0].tool.done = true;
    items[0].tool.snippet = JSON.stringify({messages:[
      {subject:'Planning <script>',from:'Noor',snippet:'Test <b>tekst</b>'},
      {subject:'Update',from:'Sam',snippet:'Test 2'}
    ]});
    items.push({role:'tool',row_id:'2',status:'running',tool:{id:'2',name:'terminal',
      args:{command:'gws-hermes --as example@test.invalid calendar +agenda'},done:false}});
    draw();
    window.originalMark = document.querySelector('.tool-worklog-summary img');
    draw();
  });
  assert.equal(await mark.getAttribute('title'), 'Google Calendar');
  assert.equal(await mark.evaluate(img => img === originalMark), true);
  assert.equal(await first.getAttribute('aria-expanded'), 'true');
  assert.equal(await first.locator('img').getAttribute('title'), 'Gmail');
  const mail = page.locator('#steps .step-mail');
  assert.equal(await mail.count(), 2);
  await mail.first().locator('summary').click();
  assert.equal(await mail.first().locator('.step-mail-body div').textContent(), 'Test <b>tekst</b>');
  assert.equal(await mail.locator('b,script').count(), 0);
  await page.locator('#steps img').evaluateAll(imgs => Promise.all(imgs.map(img => img.decode())));
  await page.evaluate(() => {
    items[0].tool.duration = 1.4;
    items[1].status = 'completed';
    items[1].tool.done = true;
    items.push({role:'tool',row_id:'3',status:'running',tool:{id:'3',name:'web_search',args:{query:'Gmail'},done:false}});
    draw();
  });
  assert.equal(await mail.first().evaluate(el => el.open), true);
  assert.equal(await mark.count(), 0);
  assert.equal(await page.locator('#steps .tool-card-header img').count(), 2);
});

test('step disclosure survives the streaming transition reset and scopes image previews to the session', async t => {
  const page = await scene(t);
  await page.addStyleTag({content:`
    #liveAssistantTurn * {transition-property:none!important;transition-duration:0s!important;transition-delay:0s!important}
    .activity-body {opacity:0} .activity.open .activity-body {opacity:1}
    .tool-card-detail {overflow:hidden;opacity:0} .tool-card.open .tool-card-detail {opacity:1}
  `});
  await page.addStyleTag({path:'static/work-steps.css'});
  const files = [];
  await page.route('**/api/file/raw?*', route => {
    const url = new URL(route.request().url());
    files.push([url.searchParams.get('session_id'),url.searchParams.get('path')]);
    return route.fulfill({path:'static/synthwave-symbol.png'});
  });
  await page.evaluate(() => {
    S.session = {session_id:'local',workspace:'/demo'};
    document.getElementById('steps').innerHTML = `
      <div id="liveAssistantTurn"><div class="agent-activity-group tool-worklog-group activity open"
        data-tool-worklog-group="1" data-anchor-scene-owner="1" data-live-anchor-scene-owner="1"
        data-live-tool-worklog-group="1" data-activity-disclosure-key="live:preview">
        <button class="tool-call-group-summary tool-worklog-summary" onclick="_toggleActivityGroup(this)">
          <span class="tool-worklog-label"></span><span class="tool-call-group-chevron"></span>
        </button>
        <div class="activity-body"><div class="worklog"><div class="tool-worklog-list"></div></div></div>
      </div></div>`;
    const tools = [
      {name:'view_image',args:{images:"['/demo/a.png', 'b.png', '../skip.jpg', 'https://example.test/skip.png']"},done:true},
      {name:'read_file',args:{path:'report.md'},done:true},
      {name:'exec_command',args:{command:'ls'},done:true},
      {name:'execute_code',args:{code:'print(1)'},done:false}
    ];
    _renderAnchorSceneRowsIntoWorklog(document.querySelector('#steps .activity'),
      tools.map((tool,i)=>({role:'tool',row_id:String(i),status:tool.done?'completed':'running',tool:{...tool,id:String(i)}})),
      {live:true,settled:false});
  });
  assert.equal(await page.locator('.tool-worklog-summary .step-glyph').getAttribute('data-icon'),'terminal');
  // Nothing loads while the steps are closed; opening them loads the previews.
  assert.deepEqual(files,[]);
  await page.locator('.tool-worklog-summary').click();
  assert.match(await page.locator('.activity-body').evaluate(el=>getComputedStyle(el).transitionProperty), /grid-template-rows/);
  assert.deepEqual(await page.locator('.tool-card-header .step-glyph').evaluateAll(a=>a.map(el=>el.dataset.icon)),['image','file-text','terminal','terminal']);
  await page.locator('.tool-card-header').first().press('Enter');
  await page.locator('.step-image img').evaluateAll(imgs=>Promise.all(imgs.map(img=>img.decode())));
  assert.deepEqual(files.sort(),[['local','a.png'],['local','b.png']]);
  await page.locator('.step-image').first().click();
  await page.keyboard.press('ArrowRight');
  assert.equal(await page.locator('.img-lightbox img').getAttribute('alt'),'b.png');
  await page.keyboard.press('Escape');
  await page.locator('.img-lightbox').waitFor({state:'detached'});
  await page.emulateMedia({reducedMotion:'reduce'});
  assert.equal(await page.locator('.activity-body').evaluate(el=>getComputedStyle(el).transitionDuration),'0s');
});
