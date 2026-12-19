const {test} = require('node:test');
const assert = require('node:assert/strict');
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const path = require('node:path');

test('Studio demonstrations stay local, respect the visible scope and reject stale edits', async t=>{
  const browser = await chromium.launch({executablePath:process.env.CHROMIUM_PATH || '/usr/bin/chromium'});
  t.after(()=>browser.close());
  const page = await browser.newPage({viewport:{width:375,height:760}});
  page.setDefaultTimeout(3000);
  await page.route('http://localhost/**',r=>r.fulfill({contentType:'text/html',body:'<main id="mainStudio"><section id="editor"></section></main>'}));
  await page.goto('http://localhost/');
  await page.evaluate(()=>{
    window.SPLive={start:opts=>window.live=opts};
    window.esc=s=>s.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('"','&quot;');
    window.writes=[];
    window.api=async (url,opts)=>{
      if(opts.method==='POST')window.writes.push(url);
      if(url.includes('usecases?'))return {items:[{id:'one',title:'Invoice',impact:3,effort:2,secret:'Hidden'}],levels:{org:{}},level:'org'};
      if(url.endsWith('playbooks'))return {playbooks:['a','b','c'].map(id=>({id,title:id,steps:[],status:'published',visibility:id==='c'?'private':'org'}))};
      if(url.endsWith('playbook'))return {id:'x',editable:true,title:'Original',steps:[{title:'First',text:'Keep me',media:[]}]};
      throw Error(url);
    };
  });
  for (const name of ['processes','library','roadmap','portfolio'])
    await page.addScriptTag({path:path.resolve(__dirname,'../static/studio_'+name+'.js')});
  await page.evaluate(()=>SPLibrary.render(editor,'playbooks',[]));
  await page.click('[data-pb-new]');
  await page.click('[data-pb-live]');
  await page.fill('[data-pb-f=title]','Still editing');
  await page.evaluate(()=>live.apply({title:'No',steps:[{title:'Second',text:'Check',actor:'John'}]}));
  assert.equal(await page.inputValue('[data-pb-f=title]'),'Still editing');
  assert.equal(await page.inputValue('[data-pb-s="0:text"]'),'Keep me');
  assert.equal(await page.inputValue('[data-pb-s="1:title"]'),'Second');
  await assert.rejects(page.evaluate(()=>live.apply({steps:[]})));
  await page.click('[data-pb-run]');
  await page.click('[data-pb-live]');
  assert.equal(await page.evaluate(()=>live.mode),'coach');
  await page.click('[data-pb-run-cancel]');
  await page.click('[data-pb-back]');
  await page.click('[data-flow=maps]');
  await page.click('[data-flow=new]');
  await page.click('[data-flow=demo]');
  assert.deepEqual(await page.evaluate(()=>JSON.parse(live.context).playbooks.map(b=>b.id)),['a','b']);
  await assert.rejects(page.evaluate(()=>live.apply({nodes:['c'],edges:[]})));
  await page.evaluate(()=>live.apply({title:'Intake',nodes:['a','b'],edges:[{from:'a',to:'b',label:'Ready'}]}));
  assert.equal(await page.inputValue('[data-pf-field=title]'),'Intake');
  assert.equal(await page.locator('[data-flow=remove-edge]').count(),1);
  assert.deepEqual(await page.evaluate(()=>writes),['/api/studio/playbook']);
  await page.evaluate(()=>SPPortfolio.render(editor));
  await page.click('[data-rm-live]');
  assert.equal(await page.evaluate(()=>live.mode),'roadmap');
  assert.match(await page.evaluate(()=>live.context),/Invoice/);
  assert.doesNotMatch(await page.evaluate(()=>live.context),/Hidden/);
});
