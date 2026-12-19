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
  const history = [
    {role:'user',content:'Eerdere vraag'}, {role:'assistant',content:'Eerder antwoord'},
    ...Array.from({length:6},(_,i)=>({role:i%2?'assistant':'user',content:'Regel '+i})),
    {role:'user',content:'Wat staat er op de planning?'}, {role:'assistant',content:'Het weekoverzicht staat klaar.'}];
  history[3] = {role:'assistant', content:'🗓️ Voorraad is mislukt bij de run: Traceback example',
    cron_delivery:{job_id:'inventory', job_name:'Voorraad', status:'error'}};
  const reader = 'a'.repeat(64);
  let pending = null, answer = '', follow = 'off', ceiling = null, liveModuleLoads = 0;
  let active = '', partial = '', sent = 0, revision = 1, historyOnly = false;
  const transcripts = new Map([['chat-0', history]]);
  const submitted = [];
  function startTurn(text, id='chat-0') { transcripts.get(id).push({role:'user',content:text});active='run-'+(++revision);partial=''; }
  function finishTurn(text, id='chat-0') { transcripts.get(id).push({role:'assistant',content:text});active='';partial='';revision++; }
  const server = http.createServer((req, res) => {
    const u = new URL(req.url, 'http://localhost');
    const json = data => {res.setHeader('Content-Type','application/json');res.end(JSON.stringify(data));};
    if (u.pathname.startsWith('/static/')) {
      const name = u.pathname.slice('/static/'.length);
      if (!/^(?:fonts\/[\w-]+\.woff2|[\w.-]+)$/.test(name)) { res.writeHead(404); return res.end(); }
      if (name === 'realtime_voice.js') liveModuleLoads++;
      const types = {'.js':'text/javascript', '.css':'text/css', '.woff2':'font/woff2', '.png':'image/png'};
      res.setHeader('Content-Type', types[path.extname(name)] || 'application/octet-stream');
      return res.end(fs.readFileSync(path.join(root, name)));
    }
    if (!u.pathname.startsWith('/api/')) {
      res.setHeader('Content-Type','text/html');
      return res.end(fs.readFileSync(path.join(root,'watch.html'),'utf8').replace('__WATCH_BASE__','/').replace('__WATCH_READER__',reader).replace('__CSRF_TOKEN_JSON__','"test"'));
    }
    switch (u.pathname.slice(5)) {
      case 'sessions': assert.equal(u.searchParams.get('surface'),'watch'); return json({sessions:sessions.map((s,i)=>({...s,message_count:i===0?history.length:0}))});
      case 'me/watch-center':
      case 'me/watch-answer': {
        if(req.method==='GET'){
          if(u.searchParams.has('notices'))return json({notices:[{sid:'chat-0',title:'Weekplanning',kind:'result'}]});
          if(u.searchParams.has('sid'))return json({mode:follow,run:active,ceiling});
          return json({reader,waiting:pending?[pending]:[]});
        }
        let body='';req.on('data',chunk=>body+=chunk);req.on('end',()=>{
          const x=JSON.parse(body);assert.equal(req.headers['x-csrf-token'],'test');
          if(u.pathname.endsWith('watch-answer')){
            if(!pending || x.clarify_id!==pending.id || x.session_id!==pending.sid){res.statusCode=409;return json({});}
            pending=null;answer=x.response;
          }else if(x.action==='follow')follow=x.mode;
          else if(x.action==='price')ceiling=x.ceiling;
          return json({ok:true});
        });return;
      }
      case 'me/findings': return json({findings});
      case 'me/watch-push': return json({enabled:false,public_key:''});
      case 'session/new': {
        const id='fresh-'+transcripts.size;
        transcripts.set(id,[]);
        return json({session:{session_id:id}});
      }
      case 'transcribe': return json({ok:true,transcript:'Losse dicteertest'});
      case 'session': {
        const history=transcripts.get(u.searchParams.get('session_id'));
        assert.ok(history);
        const end = u.searchParams.has('msg_before')?Number(u.searchParams.get('msg_before')):history.length;
        const start = Math.max(0,end-Number(u.searchParams.get('msg_limit')||8));
        return json({session:{title:sessions[0].title, _messages_offset:start,_messages_truncated:start>0,
          message_count:history.length, active_stream_id:active, read_only:historyOnly, messages:history.slice(start,end)}});
      }
      case 'chat/start': {
        assert.equal(req.headers['x-csrf-token'],'test');
        let raw='';
        req.on('data',part=>raw+=part);
        req.on('end',()=>{ const turn=JSON.parse(raw); submitted.push(turn); sent++; startTurn(turn.message,turn.session_id); json({stream_id:active}); });
        return;
      }
      case 'session/status': {
        if (historyOnly) { res.statusCode=404; return json({error:'Session not found'}); }
        const id=active || u.searchParams.get('watch_run');
        return json({progress:{run_id:id,status:active?'running':'completed'},watch_run:{state:'settled',run_id:id},
          agent_running:!!active,active_stream_id:active,message_count:history.length,updated_at:revision,
          delegation_pending:false,watch_text:u.searchParams.has('watch_chat')?partial:undefined,
          watch_tasks:[{label:'Bronnen verzamelen',state:'completed'},{label:'Overzicht maken',state:'running'}]});
      }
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
      await page.evaluate(async () => {
        await document.fonts.ready;
        const finite = document.getAnimations().filter(a => Number.isFinite(a.effect?.getComputedTiming().endTime));
        await Promise.allSettled(finite.map(a => a.finished));
      });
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
    assert.ok(await page.getByText('SynthPulse',{exact:true}).isVisible(), 'The home wordmark stays visible alongside the overview');
    await page.evaluate(() => document.fonts.ready);
    for (const font of ['700 16px Montserrat','400 16px Roboto']) {
      assert.ok(await page.evaluate(f => document.fonts.check(f),font), 'The local watch font loads: '+font);
    }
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
      for (const id of ['briefOpen','type','mic','liveStart','showChats','showInbox','options']) {
        const box=await page.locator('#'+id).boundingBox();
        assert.ok(Math.hypot(box.x+box.width/2-width/2,box.y+box.height/2-width/2)<width/2-5);
      }
      const clipped = await page.locator('.watch-brand, .watch-nav button').evaluateAll(nodes => nodes.filter(node => {
        const range = document.createRange();
        range.selectNodeContents(node.matches('button') ? node.lastChild : node);
        const box = range.getBoundingClientRect(), radius = innerWidth / 2;
        return [box.left,box.right].some(x => [box.top,box.bottom].some(y => Math.hypot(x-radius,y-radius)>radius));
      }).map(node => node.textContent));
      assert.deepEqual(clipped, [], 'Home labels inside the '+width+'px circle');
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
    const failedReport = page.locator('#messages .bubble').filter({hasText:'De taak kon niet worden afgerond.'});
    await failedReport.waitFor();
    assert.ok(!(await failedReport.innerText()).includes('Traceback'));
    await failedReport.locator('summary').click();
    assert.ok((await failedReport.innerText()).includes('Traceback'));
    await page.click('#older');
    await page.getByText('Eerdere vraag').waitFor();
    assert.equal(await page.locator('#messages .bubble').first().locator('small').innerText(), 'Jij');
    await page.click('#reply');
    await page.fill('#draft','Maak oud morgen');
    await page.locator('#draft').evaluate(n=>n.setSelectionRange(5,8));
    await page.click('#dictate');
    await page.evaluate(()=>{
      testRecognition.onstart();
      testRecognition.onresult({results:[[{transcript:'het overzicht'}]]});
    });
    assert.ok(await page.locator('#send').isDisabled());
    await page.click('#dictate');
    assert.equal(await page.inputValue('#draft'),'Maak het overzicht morgen');
    assert.equal(sent,0);
    await shot('dicteren');
    await page.click('#send');
    await page.locator('#thread').waitFor();
    await page.locator('#messages').getByText('Maak het overzicht morgen',{exact:true}).waitFor();
    assert.equal(sent,1);
    assert.equal(submitted[0].session_id,'chat-0','Reageer stays in its chat');
    partial='Je donderdag begint om negen uur met het teamoverleg. Daarna heb je tijd voor de weekplanning.';
    await page.locator('#liveReply:not([hidden])').waitFor();
    await page.locator('#timeline').evaluate(n=>{n.scrollTop=0;});
    await page.locator('#latest').waitFor();
    const readingAt=await page.locator('#timeline').evaluate(n=>n.scrollTop);
    partial+=' Ik schrijf op wat er volgt.';
    await page.waitForFunction(()=>document.getElementById('replyText').textContent.includes('wat er volgt'));
    assert.ok(Math.abs(await page.locator('#timeline').evaluate(n=>n.scrollTop)-readingAt)<3);
    await page.click('#latest');
    assert.ok(await page.locator('#latest').isHidden());
    partial='Morgen begint je overleg om negen uur.';
    await page.waitForFunction(()=>document.getElementById('replyText').textContent==='Morgen begint je overleg om negen uur.');
    await shot('gesprek-live');
    await page.click('#threadWork');
    await page.locator('.task-running').waitFor();
    assert.equal(await page.locator('.signal i').first().evaluate(n=>getComputedStyle(n).animationName),'watch-signal');
    await shot('taken');
    await page.emulateMedia({reducedMotion:'reduce'});
    assert.equal(await page.locator('.signal i').first().evaluate(n=>getComputedStyle(n).animationName),'none');
    await page.click('#workHome');
    await page.click('#showInbox');
    await page.getByText(findings[0].body).waitFor();
    const firstFinding = await page.locator('#inboxList button').first().boundingBox();
    assert.ok(firstFinding.y + firstFinding.height / 2 < 200, 'The first scout finding is visible on opening the inbox');
    await shot('meldingen');
    assert.equal(await page.locator('#inboxList .new-finding').count(),0);
    findings.unshift({...findings[0], body:'Nieuwe bevinding', at:1795855000});
    await page.evaluate(()=>document.dispatchEvent(new Event('visibilitychange')));
    await page.getByText('Nieuwe bevinding').waitFor();
    assert.equal(await page.locator('#inboxList .new-finding').count(),1);
    await page.locator('#inboxList button').first().click();
    assert.ok((await page.locator('#findingChat').getAttribute('href')).endsWith('/session/chat-1?watch=1&view=chat'));
    finishTurn('Je overzicht is bijgewerkt.');
    await page.waitForFunction(()=>document.getElementById('state').textContent==='Klaar');
    assert.ok(await page.isVisible('#finding'));
    assert.ok(await page.isHidden('#taskPanel'));
    await page.goto(base+'/watch?view=inbox');
    await page.getByText(findings[1].body).waitFor();
    await page.goto(base+'/session/chat-0?watch=1&view=chat');
    await page.getByText('Je overzicht is bijgewerkt.',{exact:true}).waitFor();
    // A turn started on another device also appears in an already-open thread.
    startTurn('Vraag vanaf desktop'); partial='Eerste woorden';
    await page.evaluate(()=>document.dispatchEvent(new Event('visibilitychange')));
    await page.locator('#liveReply:not([hidden])').waitFor();
    assert.equal(await page.locator('#replyText').innerText(),'Eerste woorden');
    finishTurn('Definitief antwoord');
    await page.getByText('Definitief antwoord',{exact:true}).waitFor();
    assert.ok(await page.locator('#liveReply').isHidden());
    assert.equal(await page.locator('#messages').getByText('Definitief antwoord',{exact:true}).count(),1);
    await page.click('#reply');
    await page.fill('#draft','Bewaar mijn tekst.');
    await page.click('#dictate');
    await page.evaluate(()=>testRecognition.onerror({error:'no-speech'}));
    assert.equal(await page.inputValue('#draft'),'Bewaar mijn tekst.');
    assert.ok(await page.locator('#send').isEnabled());
    await page.click('#dictate');
    await page.evaluate(()=>{window.lateResult=testRecognition.onend;});
    await page.click('#compose .back');
    await page.evaluate(()=>window.lateResult());
    assert.ok(await page.isVisible('#thread'));
    assert.equal(sent,1);
    await page.click('#thread .goHome');
    await page.emulateMedia({reducedMotion:'no-preference'});
    await page.click('#mic');
    await page.evaluate(()=>{testRecognition.onstart();testRecognition.onresult({results:[[{transcript:'Rond af'}]]});});
    await page.click('#mic');
    await page.locator('#work:not([hidden]) .task-running').waitFor();
    const homeChat=submitted.at(-1).session_id;
    assert.notEqual(homeChat,'chat-0','The home microphone starts an independent chat');
    finishTurn('Gereed',homeChat);
    await page.waitForFunction(()=>window.finishCues===1);
    assert.ok(await page.isVisible('#doneMark'));
    await page.click('#workHome');
    assert.equal(await page.evaluate(()=>window.finishCues),1);
    historyOnly=true;
    await page.goto(base+'/session/chat-0?watch=1&view=chat');
    await page.locator('#messages').getByText('Definitief antwoord',{exact:true}).waitFor();
    finishTurn('Nieuwe regel uit geïmporteerde chat');
    await page.evaluate(()=>document.dispatchEvent(new Event('visibilitychange')));
    await page.locator('#messages').getByText('Nieuwe regel uit geïmporteerde chat',{exact:true}).waitFor();
    assert.ok(await page.locator('#reply').isDisabled());
    historyOnly=false;
    await page.goto(base+'/watch?view=brief');
    await page.waitForFunction(()=>localStorage.getItem('watch-ready:'+('a'.repeat(64)))==='true');
    const cursor=history.length;
    pending={sid:'chat-0',kind:'question',id:'vraag-2',title:'Weekplanning',question:'Welk tijdstip?',choices:['09.00','14.00']};
    for(let i=0;i<20;i++)finishTurn('Update '+i);
    await page.evaluate(()=>document.dispatchEvent(new Event('visibilitychange')));
    await page.locator('#attentionOpen').filter({hasText:'Wacht op jou · 1'}).waitFor();
    await page.locator('#unreadList button').first().waitFor();await shot('overzicht');
    await page.click('#unreadList button');
    await page.locator('.unread-start').getByText('Update 0',{exact:true}).waitFor();
    assert.equal(new URL(page.url()).searchParams.get('from'),String(cursor));
    await page.click('#newer');
    await page.locator('.unread-start').getByText('Update 8',{exact:true}).waitFor();
    await page.click('#latest');await page.locator('#messages').getByText('Update 19',{exact:true}).waitFor();
    await page.goto(base+'/watch?view=attention&first=1');await page.getByRole('heading',{name:'Welk tijdstip?',exact:true}).waitFor();
    await shot('vraag');await page.click('#choices button:last-child');
    await page.getByText('Alles is beantwoord.',{exact:true}).waitFor();assert.equal(answer,'14.00');
    pending={sid:'chat-0',kind:'question',id:'vraag-3',title:'Weekplanning',question:'Wanneer dan?',choices:[]};
    await page.goto(base+'/watch?view=attention&first=1');await page.click('#freeAnswer');await page.fill('#draft','Dinsdag');
    await page.click('#send');await page.getByText('Alles is beantwoord.',{exact:true}).waitFor();
    assert.equal(answer,'Dinsdag');
    startTurn('Gevolgde taak');
    await page.goto(base+'/session/chat-0?watch=1&view=chat');await page.locator('#messages').getByText('Gevolgde taak',{exact:true}).waitFor();
    await page.click('#threadMore');await page.click('#followOpen');await page.getByText('Alleen als ik nodig ben',{exact:true}).click();
    assert.equal(follow,'attention');await page.click('#pinChat');
    await page.fill('#pinName','Mijn overleg');await page.fill('#pinPrompt','Wanneer is mijn overleg?');await page.fill('#pinSource','Werkagenda');await page.click('#savePin');
    finishTurn('Overleg klaar');
    await page.getByText('Mijn overleg',{exact:true}).click();await page.locator('#compose').waitFor();
    assert.equal(await page.inputValue('#draft'),'Wanneer is mijn overleg?\n\nBron: Werkagenda');assert.ok(page.url().includes('/session/chat-0'));
    await page.goto(base+'/watch?view=inbox');await page.locator('#inboxList button').first().click();
    await page.click('#priceOpen');await page.fill('#priceInput','250');await page.click('#priceSave');assert.equal(ceiling,250);
    await page.click('#backInbox');await page.getByLabel('Meldingsopties',{exact:true}).click();await page.click('#followNotices');await page.getByText('Resultaat klaar',{exact:true}).waitFor();
    // The Home-key bridge can launch from a warm thread, including one with an active run.
    async function nativeDraft(){
      await page.evaluate(()=>{
        const emit=d=>document.dispatchEvent(new CustomEvent('sp-watch-native',{detail:JSON.stringify(d)}));
        emit({action:'start'});emit({action:'chunk',audio:btoa('1234')});emit({action:'end'});
      });
      await page.waitForFunction(()=>document.getElementById('draft').value==='Losse dicteertest');
    }
    await page.goto(base+'/session/chat-0?watch=1&view=chat');
    await page.click('#reply');await page.fill('#draft','Nog niet verstuurd');
    const beforeNative=transcripts.size;
    await nativeDraft();
    assert.equal(transcripts.size,beforeNative,'Recording into a draft does not allocate a chat');
    await page.click('#send');await page.locator('#thread').waitFor();
    const firstNative=submitted.at(-1).session_id;
    assert.notEqual(firstNative,'chat-0');
    await nativeDraft();await page.click('#send');await page.locator('#thread').waitFor();
    const secondNative=submitted.at(-1).session_id;
    assert.notEqual(secondNative,firstNative);
    assert.equal(transcripts.size,beforeNative+2);
    assert.ok(await page.evaluate(id=>localStorage.getItem('watch-run:'+id),firstNative),'Earlier run remains resumable');
    assert.deepEqual(transcripts.get(firstNative).map(m=>m.content),['Losse dicteertest']);
    finishTurn('Antwoord',secondNative);
    await page.goto(base+'/session/chat-0?watch=1&view=chat');
    await page.click('#reply');assert.equal(await page.inputValue('#draft'),'Nog niet verstuurd');
    await page.route('**/api/voice/realtime/capability',route=>route.fulfill({json:{available:true,live_model:'gpt-live-1.2',classic:true}}));
    await page.goto(base+'/watch');
    await page.waitForFunction(()=>typeof window.SynPulseVoice==='function');
    await page.evaluate(()=>{
      window.liveChats=[];
      SynPulseVoice.prototype.start=async function(id,options){
        window.liveOptions=options;
        window.liveChats.push(id);
      };
    });
    for(const n of [1,2]){
      await page.click('#liveStart');await page.waitForFunction(n=>liveChats.length===n,n);
      await page.click('#liveEnd');
    }
    const liveChats=await page.evaluate(()=>liveChats);
    assert.equal(new Set([secondNative,...liveChats]).size,3,'Separate Live calls have separate contexts');
    await page.evaluate(()=>{
      document.dispatchEvent(new Event('sp-watch-live'));
      document.dispatchEvent(new Event('sp-watch-live'));
    });
    await page.waitForFunction(()=>liveChats.length===3,null,{timeout:2500});
    assert.equal(await page.locator('#face').getAttribute('data-view'),'live');
    assert.equal(new Set(await page.evaluate(()=>liveChats)).size,3);
    await page.evaluate(()=>document.dispatchEvent(new Event('sp-watch-live-end')));
    await page.locator('#home').waitFor();
    assert.deepEqual(await page.evaluate(()=>liveOptions),{live:true,video:false});
    await page.click('#options');await page.click('#liveWork');
    await page.waitForFunction(()=>liveChats.length===4);
    assert.equal(await page.evaluate(()=>liveOptions.live),false);
    await page.click('#liveEnd');
    await page.click('#showInbox');await page.locator('#inboxList button').first().click();
    await page.click('#findingLive');await page.waitForFunction(()=>liveChats.length===5);
    assert.equal(await page.evaluate(()=>liveOptions.live),true);
    await page.click('#liveEnd');
    await page.unroute('**/api/voice/realtime/capability');
    console.log('Watch brief, paged first unread, closed-loop replies, scoped shortcuts, follow rules and scout price controls passed.');
    assert.ok(liveModuleLoads>0,'The Live module warms up before a tap');
    await page.evaluate(() => localStorage.clear());
    await page.goto(base+'/watch');
    await page.waitForFunction(()=>typeof window.SynPulseVoice==='function');
    const warmed=liveModuleLoads;
    await page.evaluate(()=>document.dispatchEvent(new Event('sp-watch-live')));
    await page.waitForFunction(()=>document.querySelector('#feedback').textContent.includes('Live'),null,{timeout:2500});
    assert.equal(await page.locator('#mic').getAttribute('data-phase'),'idle');
    await page.click('#liveStart');
    await page.locator('#mic[data-phase="opening"]').waitFor();
    assert.equal(liveModuleLoads,warmed,'Live reuses the warm module and falls back to local speech');
    assert.deepEqual(errors,[]);
    console.log('Watch dictation, draft insertion, live thread, reading position, other-device turns, navigation, task animation and reduced motion passed.');
  } finally {
    if (browser) await browser.close();
    await new Promise(resolve=>server.close(resolve));
  }
})().catch(e=>{console.error(e);process.exitCode=1;});
