const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const path = require('node:path');
(async () => {
  const browser = await chromium.launch({executablePath:process.env.CHROMIUM_PATH, args:['--enable-unsafe-swiftshader']});
  try {
    const page = await browser.newPage({viewport:{width:375,height:425}});
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    page.on('console', m => { if(['warning','error'].includes(m.type())) console.log(m.text().slice(0,160)); });
    const url = '/api/profile/avatar?profile=helper&v=orbling2&form=clay-cube&hue=91';
    await page.route('http://test/**', r => {
      const file = new URL(r.request().url()).pathname;
      if(file === '/') return r.fulfill({contentType:'text/html', body:`<!DOCTYPE html>
        <link rel="stylesheet" href="/static/style.css"><link rel="stylesheet" href="/static/chat-bots.css">
        <link rel="stylesheet" href="/static/vendor/orbling/engine.css">
        <body style="display:block;padding:36px">
        <div id="chatBotRosterItems"><button class="chat-bot-recipient" data-bot="helper"><img width="32" height="32" src="${url}"><span>Helper</span></button></div>
        <div id="liveAssistantTurn" class="assistant-turn" data-session-id="a" style="margin-top:42px"><div class="msg-role assistant"><div class="role-icon assistant"><span class="sp-bot-avatar sp-chat-face"><img src="${url}"></span></div>Helper</div></div>
        <script>const S={session:{session_id:'a',profile:'helper'},activeStreamId:'s',busy:true,toolCalls:[]}</script>
        <script src="/static/orbling-live.js"></script>`});
      return r.fulfill({path:path.resolve('.'+(file.startsWith('/static/') ? file : '/static/vendor/orbling/clay-cube.png'))});
    });
    await page.goto('http://test/');
    await page.evaluate(()=>SPOrbling.sync());
    await page.waitForSelector('#liveAssistantTurn .sp-orbling[data-ready]',{timeout:10000});
    assert.equal(await page.locator('.sp-orbling').count(),2);
    await page.waitForSelector('[data-act=ponder]',{timeout:5000});
    const frame = () => page.locator('#liveAssistantTurn canvas').evaluate(c=>c.toDataURL());
    for(const [mood,act] of Object.entries({thinking:'ponder',working:'gear',typing:'dots',asking:'wonder'})){
      await page.evaluate(m=>SPOrbling.signal('a','s',m),mood);
      await page.waitForSelector('#liveAssistantTurn [data-act='+act+']',{timeout:5000});
      const a=await frame();
      await page.waitForTimeout(540);
      assert.notEqual(a,await frame(),mood+' must move');
      await page.evaluate(()=>SPOrbling.signal('a','old','typing'));
      assert.equal(await page.locator('#liveAssistantTurn .sp-orbling').getAttribute('data-mood'),mood);
    }
    await page.evaluate(()=>{S.toolCalls=[{done:true},{done:false}];SPOrbling.signal('a','s','thinking')});
    await page.waitForSelector('[data-act=gear]');
    await page.emulateMedia({reducedMotion:'reduce'});
    await page.waitForSelector('canvas',{state:'detached'});
    await page.emulateMedia({reducedMotion:'no-preference'});
    await page.waitForSelector('canvas');
    await page.evaluate(()=>{S.busy=false;SPOrbling.sync()});
    assert.equal(await page.locator('canvas').count(),0);
    assert.deepEqual(errors,[]);
    console.log('Orbling live states, motion, ownership and teardown passed');
  } finally { await browser.close(); }
})();
