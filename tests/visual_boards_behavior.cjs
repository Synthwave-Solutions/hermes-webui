// Offline browser contract for the same sandbox and renderer shipped to chat and Studio.
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const path=require('node:path');
const assert=require('node:assert/strict');

(async()=>{
  const browser=await chromium.launch({executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE||undefined});
  try{
    const page=await browser.newPage({viewport:{width:390,height:840}});
    page.setDefaultTimeout(7500);
    const errors=[];
    page.on('pageerror',err=>errors.push(err.message));
    await page.route('**/*',route=>{
      const url=new URL(route.request().url());
      if(url.origin!=='https://visual.test'){errors.push('Unexpected request');return route.abort();}
      if(url.pathname.startsWith('/static/'))return route.fulfill({path:path.join(__dirname,'..',url.pathname)});
      return route.fulfill({contentType:'text/html',body:`<!doctype html><html lang="nl"><body>
        <div class="assistant-turn" data-msg-idx="1"><div class="iui-block"></div></div>
        <main><div id="rows"></div></main><textarea id="msg"></textarea>
        <script>window.__GOV_ME__={email:'operator@example.test'};window.S={session:{session_id:'a'}};</script>
        <script src="/static/visual-boards.js"></script></body></html>`});
    });
    await page.goto('https://visual.test/');
    const panel=page.frameLocator('iframe.sp-vis-frame');
    const chat=async(session,kind,doc)=>page.evaluate(({session,kind,doc})=>{
      S.session.session_id=session;
      const el=document.querySelector('.iui-block');
      el.textContent=JSON.stringify(doc);
      return SPVisualBoards.renderChat(el,kind);
    },{session,kind,doc});
    const checklist={blocks:[{type:'checklist',items:['Test','Controleren']}]};
    assert.equal(await chat('a','genui',{blocks:[{type:'script'}]}),false);
    assert(await chat('a','genui',checklist));
    await panel.getByRole('checkbox').first().click();
    await page.waitForFunction(()=>Object.keys(sessionStorage).some(key=>key.startsWith('sp-checklist-')));
    assert.equal(await page.locator('iframe').getAttribute('sandbox'),'allow-scripts');
    await chat('b','genui',checklist);
    assert.equal(await panel.getByRole('checkbox').first().getAttribute('aria-checked'),'false');
    await chat('a','genui',checklist);
    assert.equal(await panel.getByRole('checkbox').first().getAttribute('aria-checked'),'true');
    await chat('a','visualize',{title:'Proces',steps:[{title:'Start'},{title:'Controle'}]});
    await panel.locator('.react-flow__node').last().click();
    await panel.locator('article h3').getByText('Controle').waitFor();
    await page.setViewportSize({width:980,height:850});
    await chat('a','archify',{schema_version:2,diagram_type:'workflow',meta:{title:'Route',output:'route.html'},
      lanes:[{id:'one',label:'Team'}],nodes:[{id:'a',lane:'one',col:0,label:'Controle',type:'backend'}],edges:[]});
    await panel.locator('.react-flow__node').first().waitFor();
    await page.evaluate(()=>{
      document.querySelector('.iui-block').replaceChildren();
      SPVisualBoards.list(document.querySelector('#rows'),[
        {title:'Late',plan:{start:'2026-12-18'}},{title:'Early',plan:{start:'2026-12-12'}}
      ],true,()=> 'Test');
    });
    await page.locator('summary').click();
    await panel.locator('select').selectOption('start');
    assert.equal(await panel.locator('article h3').innerText(),'Early');
    assert.equal(await panel.locator('.period').count(),2);
    assert.deepEqual(errors,[]);
    console.log('Visual boards passed');
  }finally{await browser.close();}
})().catch(err=>{console.error(err);process.exitCode=1;});
