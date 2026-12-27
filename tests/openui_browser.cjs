// Run from the repository root with Playwright and the server's Python environment.
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const {execFileSync}=require('node:child_process');
const frame=execFileSync(process.env.PYTHON || '.venv/bin/python',['-c',
  'from api.interactive_ui import _openui_frame; import sys; html,csp,_=_openui_frame();sys.stdout.buffer.write(csp.encode()+b"\\n"+html)'
],{maxBuffer:6e6});
const split=frame.indexOf(10);
const demo=fs.readFileSync('static/commands.js','utf8').split('function cmdOpenUI(args){')[1].split('function cmdHelp(){')[0];
(async()=>{
  const browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH,args:['--no-sandbox']});
  try {
    const page=await browser.newPage({viewport:{width:720,height:740}});
    page.setDefaultTimeout(4500);
    const errors=[];
    page.on('pageerror',e=>errors.push(e.message));
    await page.route('**/*',route=>{
      const path=new URL(route.request().url()).pathname;
      if(path==='/') return route.fulfill({contentType:'text/html',body:'<html lang="nl" class="light"><body><div class="assistant-turn"><div class="iui-block" data-iui-kind="openui"></div></div></body></html>'});
      if(path==='/static/interactive-ui/openui.html') return route.fulfill({headers:{'Content-Security-Policy':frame.subarray(0,split).toString()},contentType:'text/html; charset=utf-8',body:frame.subarray(split+1)});
      return route.abort();
    });
    await page.goto('http://localhost/');
    await page.addStyleTag({path:'static/interactive_ui.css'});
    for(const path of ['static/interactive-ui/kit-core.js','static/interactive_ui.js']) await page.addScriptTag({path});
    await page.addScriptTag({content:'const S={messages:[]}; function renderMessages(){} function cmdOpenUI(args){'+demo});
    await page.evaluate(()=>{
      if(cmdOpenUI('mijn gegevens')!==false) throw Error('command did not pass through');
      cmdOpenUI('');
      const src=S.messages[0].content.split('\n')[1];
      if(!interactiveUiFenceAccepts('openui',src)) throw Error('fence rejected');
      document.querySelector('.iui-block').textContent=src;
      renderInteractiveUiBlocks(document);
    });
    const card=page.frameLocator('iframe');
    await card.getByText('Voorbeeld · Taken').waitFor();
    await page.setViewportSize({width:375,height:720});
    await page.evaluate(()=>document.documentElement.className='dark');
    await card.locator('html[data-openui-theme=dark]').waitFor();
    await card.getByText('Details',{exact:true}).click();
    await card.getByText('Dag',{exact:true}).waitFor();
    await card.getByText('Wat valt op?',{exact:true}).click();
    await page.locator('.iui-ask:not([hidden])').waitFor();
    assert.equal(await page.locator('.iui-ask-text').textContent(),'Wat valt op?');
    await page.getByText('Annuleren',{exact:true}).click();
    assert.equal(await page.locator('.iui-ask').isVisible(),false);
    const sample=fs.readFileSync('api/interactive_ui.py','utf8').split('```openui\n')[1].split('\n```')[0];
    await page.evaluate(source=>{
      const block=document.createElement('div');
      block.className='iui-block';
      block.dataset.iuiKind='openui';
      block.textContent=source;
      document.querySelector('.assistant-turn').replaceChildren(block);
      renderInteractiveUiBlocks(document);
    },sample);
    await card.getByText('Delivery',{exact:true}).waitFor();
    await card.getByText('Details',{exact:true}).click();
    await card.getByText('Day',{exact:true}).waitFor();
    await card.getByText('Next steps',{exact:true}).click();
    await page.locator('.iui-ask:not([hidden])').waitFor();
    assert.equal(await page.locator('.iui-ask-text').textContent(),'What should I prioritise?');
    assert.deepEqual(errors,[]);
    assert.equal(await page.locator('iframe').getAttribute('sandbox'),'allow-scripts');
    // The same isolated renderer is used by a live call without adding chat turns.
    await page.route('**/static/super-agent/rest.webp',r=>r.fulfill({path:'static/super-agent/rest.webp'}));
    await page.route('**/static/surfer_voice.mp4',r=>r.fulfill({path:'static/surfer_voice.mp4'}));
    await page.addStyleTag({path:'static/voice-display.css'});
    await page.addStyleTag({path:'static/module-live.css'});
    await page.addScriptTag({path:'static/voice-display.js'});
    await page.addScriptTag({path:'static/realtime_voice.js'});
    await page.setViewportSize({width:430,height:820});
    await page.evaluate(async()=>{
      document.body.innerHTML='<aside class="sp-module-live"><header><span class="ml-signal"></span><strong>Live</strong></header><div class="ml-body"><p class="ml-text">Ik kijk met je mee.</p></div></aside>';
      document.body.style='--surface:#121f34;--text:#eef5ff;--surface-subtle:#253b56;--border:#375071;--muted:#bad3ee';
      window.v=new SynPulseVoice({displayHost:()=>document.querySelector('.ml-text'),current:()=> 'sid',
        status(){},silence(){},error:message=>{throw Error(message);},end:async()=>{},
        media:async()=>({getTracks:()=>[]}),connect:async()=>({voice_id:'id',sdp:'sdp'}),
        peer:()=>({createDataChannel:()=>({readyState:'open',close(){}}),createOffer:async()=>({sdp:'abc'}),
          setLocalDescription:async()=>{},setRemoteDescription:async()=>{},close(){}})});
      await v.start('sid');
      window.sample={kind:'calendar',id:'cal',start:'2026-12-19',days:1,
        events:Array.from({length:6},(_,i)=>({title:'Overleg '+(i+1),start:'2026-12-19T10:00+01:00',end:'2026-12-19T11:00+01:00'}))};
      v.status('speaking');v.applySnapshot({display_card:sample});
    });
    await card.getByText('Overleg 1',{exact:true}).waitFor();
    await page.locator('.sv-frame.sv-ready').waitFor();
    assert.equal(await page.locator('.sv-host').getAttribute('data-voice-state'),'speaking');
    await page.getByRole('button',{name:'Volgende'}).click();
    await card.getByText('Overleg 6',{exact:true}).waitFor();
    await page.evaluate(()=>v.applySnapshot({display_card:sample}));
    await card.getByText('Overleg 6',{exact:true}).waitFor();
    await page.evaluate(()=>v.applySnapshot({display_card:{kind:'overview',id:'todo',title:'Taken',labels:['Taak','Status'],rows:[['Plan','Open']]}}));
    await card.getByText('Plan',{exact:true}).waitFor();
    await page.evaluate(()=>v.applySnapshot({display_card:{...sample,id:'empty',events:[]}}));
    await card.getByText('Geen afspraken gevonden').waitFor();
    await page.evaluate(()=>v.applySnapshot({}));
    assert.equal(await page.locator('.sv-panel').count(),0);
    await page.evaluate(()=>v.stop());
    assert.equal(await page.locator('.sv-host').count(),0);
    await page.emulateMedia({reducedMotion:'reduce'});
    await page.setViewportSize({width:260,height:360});
    await page.evaluate(async()=>{
      document.body.innerHTML='<div id="live"><div class="live-badge"></div><p id="liveCaption"></p></div>';
      v.d.displayHost=()=>document.getElementById('liveCaption');
      await v.start('sid');
      v.applySnapshot({display_card:sample});
    });
    assert.equal(await page.locator('.sv-frame').count(),0);
    assert.equal(await page.locator('.sv-row').count(),2);
    assert.equal(await page.locator('.sv-movie').evaluate(node=>node.paused),true);
    await page.setViewportSize({width:720,height:740});
    await page.evaluate(async()=>{
      v.stop();
      document.body.innerHTML='<div class="st-live-note"><p data-st-caption></p></div>';
      await v.start('sid',{interview:true});
      v.applySnapshot({display_card:sample});
      document.querySelector('.st-live-note').innerHTML='<p data-st-caption></p>';
      v.applySnapshot({display_card:sample});
    });
    await card.getByText('Overleg 1',{exact:true}).waitFor();
    assert.equal(await page.locator('.sv-panel').count(),1);
    await page.evaluate(()=>v.stop());
    assert.equal(await page.locator('.sv-panel').count(),0);
    assert.deepEqual(errors,[]);
  } finally {await browser.close();}
})().catch(err=>{console.error(err);process.exitCode=1;});
