const assert = require('node:assert/strict');
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
(async()=>{
  const browser = await chromium.launch({executablePath:process.env.CHROMIUM_PATH});
  try {
    const page = await browser.newPage({viewport:{width:390,height:844}});
    page.setDefaultTimeout(4500);
    page.on('pageerror', e=>{throw e;});
    await page.route('http://localhost/**',r=>r.fulfill({contentType:'text/html',body:`<html lang="nl">
      <main id="mainStudio"><section id="intake"></section></main>
      <div id="profileDetailTitle"></div><div id="profileDetailEmpty"></div><div id="profileDetailBody"></div>
      <button id="btnSaveProfileDetail"></button></html>`}));
    await page.goto('http://localhost/');
    await page.evaluate(()=>{
      window.esc=s=>String(s??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('"','&quot;');
      window._profileMode=''; window._setProfileHeaderButtons=()=>{};
      window.SPLive={start:spec=>{window.active=spec;}};
      window.posts=[];
      window.api=async(url,o)=>{
        if(o?.method==='POST')posts.push(JSON.parse(o.body));
        if(url.includes('builder'))return {can_edit:true,config:{bot_memory:'private'}};
        if(url.endsWith('who=me'))return {tools:['Excel'],prefs:{never:'private'}};
        return {editable:true,policy:'private'};
      };
    });
    for(const name of ['studio_intake','bot-builder','help-features','help-guide'])await page.addScriptTag({path:'static/'+name+'.js'});
    const click=sel=>page.locator(sel).click();
    const apply=d=>page.evaluate(d=>active.apply(d),d);
    const check=async mode=>assert.deepEqual(await page.evaluate(()=>[active.mode,active.context.includes('private')]),[mode,false]);
    await page.evaluate(()=>SPIntake.render(document.getElementById('intake'),'me'));
    await click('[data-in-live]'); await check('personal');
    const personal={title:'Analist',tasks:[{name:'Forecast maken',minutes:5,cadence:'daily'}],focus:['Planning'],tools:['Mail'],opportunities:['<b>Forecast</b>']};
    await page.fill('[data-in-f="role.title"]','Ander werk');
    assert.equal(await apply(personal),false);
    await click('[data-in-live]');
    assert.equal(await apply(personal),true);
    assert.match(await page.innerText('#intake'),/Excel, Mail/);
    assert.match(await page.innerText('#intake'),/<b>Forecast<\/b>/);
    await click('[data-in-go="1"]');
    assert.equal(await page.inputValue('[data-in-task="0:name"]'),'Forecast maken');
    await page.evaluate(()=>SPIntake.render(document.getElementById('intake'),'org'));
    assert.equal(await apply(personal),false);
    await click('[data-in-live]');await check('organisation');
    assert.equal(await apply({name:'Demo',sector:'Test',description:'Proces',systems:['CRM'],goals:[{goal:'Sneller',kpi:'10%'}]}),true);
    assert.match(await page.innerText('#intake'),/Sneller.*10%/);
    await page.evaluate(()=>BotBuilder.open());
    await page.fill('#builderName','demo');
    await click('#builderLive');await check('bot');
    assert.equal(await apply({title:'Sales',description:'Pipeline',system_prompt:'Review',name:'other',allowed_users:['all']}),true);
    assert.equal(await page.inputValue('#builderName'),'demo');
    await click('#builderNext');
    assert.equal(await page.inputValue('#builderPrompt'),'Review');
    await click('#builderLive');await page.fill('#builderPrompt','Edited');
    assert.equal(await apply({system_prompt:'Replace'}),false);
    await page.evaluate(()=>SynthPulseFeatureGuide.open({feature:SynthPulseFeatureGuide.featureIds()[0],locale:'nl'}));
    await page.getByText('Bespreek met Live Support').click();
    assert.equal(await page.evaluate(()=>active.mode),'help');
    assert.equal(await page.evaluate(()=>spFeatureGuide.open),false);
    assert.deepEqual(await page.evaluate(()=>posts),[]);
    console.log('Live intake, bot and help browser checks passed.');
  }finally{await browser.close();}
})().catch(err=>{console.error(err);process.exitCode=1;});
