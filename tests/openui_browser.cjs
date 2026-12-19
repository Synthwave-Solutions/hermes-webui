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
  } finally {await browser.close();}
})().catch(err=>{console.error(err);process.exitCode=1;});
