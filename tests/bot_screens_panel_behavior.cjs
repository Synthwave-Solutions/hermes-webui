// Real workspace tab/entry code against an isolated browser shell. No credentials.
// PLAYWRIGHT_MODULE and PLAYWRIGHT_CHROMIUM_EXECUTABLE may select a local runtime.
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const root=process.env.TEST_SOURCE_ROOT||path.resolve(__dirname,'..');
const index=fs.readFileSync(path.join(root,'static/index.html'),'utf8');
const panel=index.slice(index.indexOf('<aside class="rightpanel">'),index.indexOf('</aside>',index.indexOf('<aside class="rightpanel">'))+8);

(async()=>{
  const browser=await chromium.launch({headless:true,...(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE?{executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE}:{})});
  try{
    for(const granted of [false,true]){
      const page=await browser.newPage({viewport:{width:1100,height:800}});
      page.setDefaultTimeout(5000);
      const errors=[];page.on('pageerror',e=>errors.push(e.message));
      let frames=0;
      await page.route('http://screen.test/**',async route=>{
        const url=new URL(route.request().url());
        if(url.pathname==='/api/bot-screen')return route.fulfill({json:granted?{bots:[{id:'test-bot'}]}:{bots:[]}});
        if(url.pathname==='/static/bot-screens.html'){frames++;return route.fulfill({contentType:'text/html',body:'<p>Isolated screen frame</p>'});}
        if(url.pathname.startsWith('/static/'))return route.fulfill({contentType:url.pathname.endsWith('.css')?'text/css':'text/javascript',body:fs.readFileSync(path.join(root,url.pathname))});
        return route.fulfill({contentType:'text/html',body:`<!doctype html><html class="dark"><head><link rel="stylesheet" href="/static/style.css"></head><body>
          <a id="btnBotScreens" hidden style="display:none">Bot Screens</a>${panel}
          <script>const $=id=>document.getElementById(id);const t=key=>key;const esc=text=>String(text).replaceAll('&','&amp;').replaceAll('<','&lt;');const S={activeProfile:'test-bot',session:null,messages:[],todos:[]};function syncWorkspacePanelUI(){}</script>
          <script src="/static/workspace.js"></script><script src="/static/bot-screens-link.js"></script></body></html>`});
      });
      await page.goto('http://screen.test/');
      if(!granted){
        await page.evaluate(()=>switchWorkspacePanelTab('screens'));
        assert.equal(await page.locator('#workspaceScreensTab').isVisible(),false);
        assert.equal(await page.locator('#workspaceScreensFrame').count(),0);
      }else{
        await page.locator('#workspaceScreensTab').waitFor();
        assert.equal(frames,0,'viewer must load lazily');
        await page.locator('#workspaceScreensTab').click();
        await page.frameLocator('#workspaceScreensFrame').locator('p').waitFor();
        assert.equal(await page.locator('#workspaceScreensTab').getAttribute('aria-selected'),'true');
        const src=await page.locator('#workspaceScreensFrame').getAttribute('src');
        assert.equal(new URL(src,'http://screen.test').searchParams.get('bot'),'test-bot');
        assert.equal(await page.locator('#fileTree').isVisible(),false);
        await page.evaluate(()=>{document.getElementById('previewArea').classList.add('visible');document.getElementById('previewEditArea').value='Unsaved draft';window.originalScreen=document.getElementById('workspaceScreensFrame');});
        assert.equal(await page.locator('#previewArea').isVisible(),false);
        for(const tab of ['files','artifacts','screens'])await page.evaluate(tab=>switchWorkspacePanelTab(tab),tab);
        assert.equal(await page.evaluate(()=>window.originalScreen===document.getElementById('workspaceScreensFrame')),true);
        assert.equal(await page.locator('#previewEditArea').inputValue(),'Unsaved draft');
        assert.equal(frames,1,'switching tabs must preserve the same viewer/lease');
        await page.evaluate(()=>showPreview('image'));
        assert.equal(await page.locator('#previewArea').isVisible(),true,'opening a document must reveal its preview');
        await page.locator('#workspaceScreensTab').click();
        assert.equal(await page.evaluate(()=>window.originalScreen===document.getElementById('workspaceScreensFrame')),true);
        await page.setViewportSize({width:390,height:800});
        await page.evaluate(()=>document.querySelector('.rightpanel').classList.add('mobile-open'));
        assert.equal(await page.locator('#workspaceScreensTab').isVisible(),true);
        assert.equal(await page.locator('#workspaceScreensFrame').isVisible(),true);
      }
      assert.deepEqual(errors,[]);
      await page.close();
    }
    await testChatViewer(browser);
    console.log('Bot Screens panel: grants, lazy mount, active bot, tab lifetime, unsaved preview, inline responder, missing bot and mobile passed');
  }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});

async function testChatViewer(browser){
  const page=await browser.newPage({viewport:{width:390,height:800}});
  const queries=[], errors=[];
  page.setDefaultTimeout(5000);
  page.on('pageerror',err=>errors.push(err.message));
  await page.route('https://screen.test/**',async route=>{
    const url=new URL(route.request().url());
    if(url.pathname==='/api/bot-screen'){
      const id=url.searchParams.get('bot');
      if(id)queries.push(id);
      return route.fulfill({json:id?{running:false,can_start:true,rights:{control:true,admin:true}}
        :{bots:[{id:'first'},{id:'responder'}]}});
    }
    if(url.pathname.startsWith('/static/'))return route.fulfill({path:path.join(root,url.pathname)});
    return route.fulfill({contentType:'text/html',body:`<!doctype html>
      <button id="chatScreenButton" hidden>Open</button>
      <div id="msgInner"><div class="assistant-turn" data-msg-idx="0">
        <a href="/static/bot-screens.html?bot=first">Bot Screen</a>
        <a href="https://elsewhere.test/static/bot-screens.html?bot=first">External</a>
      </div></div>
      <section id="chatScreenDock" hidden><button id="chatScreenClose">Close</button></section>
      <script>
        const S={activeProfile:'first',session:{session_id:'a',profile:'first'},
          messages:[{role:'assistant',bot_profile:'responder'}]};
        const t=key=>key;
      </script>
      <script src="/static/bot-screens-link.js"></script>`});
  });
  await page.goto('https://screen.test/');
  const viewer=page.frameLocator('#chatScreenFrame');
  await viewer.locator('#start:enabled').filter({hasText:/start/i}).waitFor();
  assert.equal(await viewer.locator('#bot').inputValue(),'responder');
  assert.equal(await page.locator('[data-chat-screen]').count(),1);
  assert.equal(await page.locator('[data-chat-screen]').getAttribute('href'),'/static/bot-screens.html?bot=responder');
  await page.locator('#chatScreenClose').click();
  await page.evaluate(()=>SynthPulseBotScreens.decorate());
  assert.equal(await page.locator('iframe').count(),0,'rerender must respect close');
  await page.locator('[data-chat-screen]').click();
  await viewer.locator('#start:enabled').filter({hasText:/start/i}).waitFor();
  assert(queries.length>=2 && queries.every(id=>id==='responder'));
  await page.evaluate(()=>{
    S.messages.push({role:'assistant',bot_profile:'first'});
    const next=document.querySelector('.assistant-turn').cloneNode(true);
    next.dataset.msgIdx='1';
    document.querySelector('#msgInner').append(next);
    SynthPulseBotScreens.decorate();
  });
  await viewer.locator('#bot option[value="first"]:checked').waitFor({state:'attached'});
  assert.equal(await page.locator('#chatScreenFrame').count(),1);
  await page.evaluate(()=>{
    S.session={session_id:'b',profile:'first'};
    S.messages=[];
    SynthPulseBotScreens.sync();
  });
  assert.equal(await page.locator('iframe').count(),0,'chat switch detaches previous viewer');
  await page.locator('#chatScreenButton').click();
  await viewer.locator('#start:enabled').filter({hasText:/start/i}).waitFor();
  assert.equal(await viewer.locator('#bot').inputValue(),'first');
  await page.goto('https://screen.test/static/bot-screens.html?bot=unknown');
  await page.locator('#error').filter({hasText:/toegang|access/i}).waitFor();
  assert.equal(await page.locator('#bot').inputValue(),'');
  assert.deepEqual(errors,[]);
  await page.close();
}
