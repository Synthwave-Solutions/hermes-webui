const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const {chromium} = require('playwright');

const root = path.join(__dirname, '..', 'static');
const out = process.env.WATCH_SCREENSHOTS;
const sessions = ['Weekplanning', 'Scout voor design', 'Voorbereiding overleg'].map((title, i) => ({
  title, session_id:'chat-' + i, updated_at:'2026-11-28T09:45:00Z'
}));
const findings = [{session_id:'chat-1', kind:'scout', bot:'Design', at:1795854000, body:'Twee nieuwe ontwerpopdrachten gevonden.'},
  {session_id:'chat-0', kind:'task', bot:'Planning', at:1795843200, body:'Je weekoverzicht staat klaar.'}];

(async () => {
  let terminal = false;
  const server = http.createServer((req, res) => {
    const u = new URL(req.url, 'http://localhost');
    const json = data => {res.setHeader('Content-Type','application/json');res.end(JSON.stringify(data));};
    if (u.pathname.startsWith('/static/')) {
      const name = path.basename(u.pathname);
      res.setHeader('Content-Type', name.endsWith('.js') ? 'text/javascript' : name.endsWith('.css') ? 'text/css' : 'image/png');
      return res.end(fs.readFileSync(path.join(root, name)));
    }
    if (!u.pathname.startsWith('/api/')) {
      res.setHeader('Content-Type','text/html');
      return res.end(fs.readFileSync(path.join(root,'watch.html'),'utf8').replace('__WATCH_BASE__','/').replace('__CSRF_TOKEN_JSON__','"test"'));
    }
    switch (u.pathname.slice(5)) {
      case 'sessions': return json({sessions});
      case 'me/findings': return json({findings});
      case 'me/watch-push': return json({enabled:false,public_key:''});
      case 'session': {
        assert.equal(u.searchParams.get('session_id'), 'chat-0');
        const older = u.searchParams.has('msg_before');
        return json({session:{title:sessions[0].title, _messages_offset:older?0:2,_messages_truncated:!older, messages:older?
          [{role:'user',content:'Eerdere vraag'}]:[{role:'user',content:'Wat staat er op de planning?'},
          {role:'assistant',content:'Het weekoverzicht staat klaar.'}]}});
      }
      case 'chat/start':
        assert.equal(req.headers['x-csrf-token'],'test');
        return json({stream_id:'active'});
      case 'session/status': return json({progress:{run_id:'active',status:terminal?'completed':'running'},
        watch_run:{state:'settled',run_id:'active'},agent_running:!terminal,delegation_pending:false,
        watch_tasks:[{label:'Bronnen verzamelen',state:'completed'},{label:'Overzicht maken',state:'running'}]});
      default: return json({available:false});
    }
  });
  await new Promise(resolve => server.listen(0,'127.0.0.1',resolve));
  const base='http://127.0.0.1:'+server.address().port;
  let browser;
  try {
    browser = await chromium.launch({executablePath:process.env.CHROMIUM_BIN});
    const page = await browser.newPage({viewport:{width:240,height:240},deviceScaleFactor:2,hasTouch:true,isMobile:true,locale:'nl-NL'});
    const errors=[];
    page.on('pageerror',e=>errors.push(e.message));
    async function shot(name) {
      if (!out) return;
      fs.mkdirSync(out,{recursive:true});
      await page.addStyleTag({content:'html:after{content:"";position:fixed;inset:0;border-radius:50%;box-shadow:0 0 0 100vw #000;pointer-events:none;z-index:999}'});
      await page.screenshot({path:path.join(out,name+'.png')});
    }
    await page.addInitScript(() => {
      window.finishCues = 0;
      document.addEventListener('animationstart', event => {
        if (event.animationName === 'watch-draw-check') window.finishCues++;
      });
      window.SpeechRecognition = class {
        start() { window.testRecognition = this; }
        abort() {}
        stop() { this.onend?.(); }
      };
    });
    await page.goto(base+'/watch');
    await page.locator('#bootHint').waitFor({state:'hidden'});
    await shot('start');
    await page.click('#mic');
    assert.equal(await page.locator('#mic').getAttribute('data-phase'), 'opening');
    await page.evaluate(() => window.testRecognition.onstart());
    assert.equal(await page.locator('#mic').getAttribute('data-phase'), 'listening');
    const micRing = () => page.locator('#mic').evaluate(n => getComputedStyle(n, '::after').animationName);
    assert.equal(await micRing(), 'watch-record-ring');
    await page.emulateMedia({reducedMotion:'reduce'});
    assert.equal(await micRing(), 'none');
    await page.click('#mic');
    await page.locator('#compose').waitFor();
    await page.click('#compose .back');
    await page.emulateMedia({reducedMotion:'no-preference'});
    for(const width of [200,240,320]){
      await page.setViewportSize({width,height:width});
      for (const id of ['mic','showChats','showInbox','options']) {
        const box=await page.locator('#'+id).boundingBox();
        assert.ok(Math.hypot(box.x+box.width/2-width/2,box.y+box.height/2-width/2)<width/2-5);
      }
    }
    await page.setViewportSize({width:240,height:240});
    await page.click('#showChats');
    await page.getByText('Weekplanning',{exact:true}).waitFor();
    await shot('chats');
    assert.equal(await page.locator('#chats').evaluate(n => getComputedStyle(n).animationName), 'watch-view-in');
    await page.fill('#chatSearch','week');
    assert.equal(await page.locator('#chatList a').count(),1);
    await page.locator('#chatList a').first().click();
    await page.getByText('Het weekoverzicht staat klaar.').waitFor();
    await page.click('#older');
    await page.getByText('Eerdere vraag').waitFor();
    await page.click('#reply');
    await page.click('#type');
    await page.fill('#draft','Maak een overzicht');
    await page.click('#send');
    await page.locator('.task-running').waitFor();
    assert.equal(await page.locator('.signal i').first().evaluate(n=>getComputedStyle(n).animationName),'watch-signal');
    await shot('taken');
    await page.emulateMedia({reducedMotion:'reduce'});
    assert.equal(await page.locator('.signal i').first().evaluate(n=>getComputedStyle(n).animationName),'none');
    await page.click('#workHome');
    await page.click('#showInbox');
    await page.getByText(findings[0].body).waitFor();
    await shot('meldingen');
    assert.equal(await page.locator('#inboxList .new-finding').count(),0);
    findings.unshift({...findings[0], body:'Nieuwe bevinding', at:1795855000});
    await page.evaluate(()=>document.dispatchEvent(new Event('visibilitychange')));
    await page.getByText('Nieuwe bevinding').waitFor();
    assert.equal(await page.locator('#inboxList .new-finding').count(),1);
    await page.locator('#inboxList button').first().click();
    assert.ok((await page.locator('#findingChat').getAttribute('href')).endsWith('/session/chat-1?watch=1&view=chat'));
    terminal=true;
    await page.waitForFunction(()=>document.getElementById('state').textContent==='Klaar');
    assert.ok(await page.isVisible('#finding'));
    assert.ok(await page.isHidden('#taskPanel'));
    await page.goto(base+'/watch?view=inbox');
    await page.getByText(findings[1].body).waitFor();
    await page.goto(base+'/session/chat-0?watch=1&view=chat');
    await page.click('#reply');
    await page.emulateMedia({reducedMotion:'no-preference'});
    await page.click('#type');
    await page.fill('#draft','Rond af');
    await page.click('#send');
    await page.waitForFunction(()=>window.finishCues===1);
    assert.ok(await page.isVisible('#doneMark'));
    await page.click('#workHome');
    assert.equal(await page.evaluate(()=>window.finishCues),1);
    assert.deepEqual(errors,[]);
    console.log('Watch navigation, history pagination, notification links, task animation, terminal state and reduced motion passed.');
  } finally {
    if (browser) await browser.close();
    await new Promise(resolve=>server.close(resolve));
  }
})().catch(e=>{console.error(e);process.exitCode=1;});
