const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

function reports(lang) {
  const document = {documentElement:{lang}};
  const window = {};
  vm.runInNewContext(fs.readFileSync('static/job-reports.js','utf8'), {window,document});
  return window.SPJobReports;
}
const run = {job_id:'quick', status:'error', failure:{reason:'review_pending', count:1, exit:1, streak:4, only_failures:true}, failure_key:'x'};

test('status-only failure includes cause, next step and evidence in both languages',()=>{
  for(const lang of ['nl','en']){
    const view=reports(lang);
    const result=view.result('',run);
    assert.match(result.body,/Buffer/);
    assert.match(result.body,lang==='nl'?/controleer/i:/check/i);
    assert.match(result.details,/4/);
    assert.match(result.details,/1/);
    assert.match(result.details,lang==='nl'?/alleen pop-ups/:/only shows you popups/);
    assert.match(view.result('',{status:'error',failure:{reason:'missing_file'}}).body,lang==='nl'?/bestand/i:/file/i);
    assert.doesNotMatch(view.result('',{...run,status:'ok'}).body,/Buffer/);
    assert.doesNotMatch(view.result('Traceback: secret',{status:'error'}).body,/secret/);
    assert.match(view.result('',{...run,delivery_failed:true}).body,lang==='nl'?/versturen/i:/deliver/i);
  }
});
test('only identical repeated alerts are grouped, never recovery or a different cause',()=>{
  const view=reports('nl');
  const same=(overrides={},time=1000)=>view.repeatedAlert({...run,...overrides},time);
  assert.equal(same(),false);
  assert.equal(same({},1200),true);
  assert.equal(same({owner_profile:'different'}),false);
  assert.equal(same({job_id:'different'}),false);
  assert.equal(same({failure_key:'y'}),false);
  assert.equal(same({failure_key:'y'},3601001),false);
  assert.equal(same({status:'ok'}),false);
  assert.equal(same(),false);
  assert.equal(same({failure:{...run.failure,streak:1}}),false);
});

test('open a failed task without a linked chat from the real popup', async t=>{
  const {chromium}=require('playwright');
  const browser=await chromium.launch({executablePath:process.env.CHROMIUM || '/usr/bin/chromium'});
  t.after(()=>browser.close());
  for(const [lang,width] of [['nl',375],['en',1200]]){
    const p=await browser.newPage({viewport:{width,height:800}});
    p.setDefaultTimeout(4000);
    await p.setContent(`<html class="dark" lang="${lang}"><main></main></html>`);
    await p.evaluate(()=>{
      Object.assign(window,{
        S:{activeProfile:'test'},__GOV_ME__:{email:'test@example.test'},
        SynthPulseWorkspace:{allowed:()=>true},SynPulseFriendlyTools:{bots:{avatarHtml:()=>''}},
        li:()=>'',esc:s=>String(s),t:k=>k,_kanbanRenderMarkdown:s=>'<p>'+s+'</p>'
      });
    });
    for(const name of ['workplace.css','synthwave-skin.css']) await p.addStyleTag({path:'static/'+name});
    for(const name of ['job-reports','workplace','org-updates'])await p.addScriptTag({path:'static/'+name+'.js'});
    await p.evaluate(async failure=>{
      const row={...failure, store:'test',responsible:'test',job_name:'Content quickcheck',
        bot:'Monitor',body:'',session_id:'',kind:'task',at:1800000000,run_at:'2027-01-15T08:00:00Z'};
      window.api=async()=>({findings:[row]});
      await SPOrgUpdates.notify([{...row,completed_at:row.at}],()=>{throw Error('missing result');},()=>true);
    },run);
    assert.match(await p.locator('.sp-bot-bubble').innerText(),/Buffer/);
    const code=lang==='nl'?/Foutcode/:/Exit code/;
    assert.doesNotMatch(await p.locator('.sp-bot-bubble').innerText(),code);
    assert.match(await p.locator('.sp-bot-bubble').innerText(),lang==='nl'?/4 keer/:/4 times/);
    await p.click('[data-read]');
    const dialog=p.locator('dialog');
    assert.match(await dialog.innerText(),/Google Chat/);
    assert.doesNotMatch(await dialog.innerText(),code);
    await dialog.locator('summary').click();
    assert.match(await dialog.locator('pre').innerText(),/4/);
    assert.match(await dialog.locator('pre').innerText(),code);
    assert.ok(await dialog.evaluate(el=>el.scrollWidth<=el.clientWidth));
    await dialog.locator('[data-reader-close]').click();
    await p.evaluate(async ()=>{
      const row={store:'test',responsible:'test',job_id:'quick',job_name:'Content quickcheck',
        bot:'Monitor',body:'',session_id:'',kind:'task',at:1800000060,status:'ok',
        review:{next_inventory:'2027-01-15T08:30:00Z'}};
      window.api=async()=>({findings:[row]});
      await SPOrgUpdates.notify([{...row,completed_at:row.at}],()=>{throw Error('missing result');},()=>true);
    });
    const bubble=p.locator('.sp-bot-bubble');
    const text=await bubble.innerText();
    assert.match(text,lang==='nl'?/geen bevestigingen open/i:/no outstanding/i);
    assert.match(text,lang==='nl'?/volgende inhoudscontrole/i:/next content check/i);
    assert.doesNotMatch(text,code);
    assert.ok(await bubble.evaluate(el=>el.scrollWidth<=el.clientWidth));
    await bubble.locator('[data-read]').click();
    assert.match(await dialog.innerText(),lang==='nl'?/Afgerond/:/Completed/);
    await p.close();
  }
});

test('successful checks show their actual result, group unchanged ticks and report recovery',()=>{
  const view=reports('en');
  const success={job_id:'quick',name:'Review',status:'ok',next_run:'2026-12-27T21:16:00+01:00',
    review:{next_inventory:'2026-12-27T21:40:00+01:00'}};
  assert.match(view.result('',success).body,/no outstanding/i);
  assert.match(view.statusText(success,'fallback'),/no outstanding/i);
  assert.match(view.statusText(run,'fallback'),/Google Chat/i);
  assert.equal(view.repeatedAlert(success,10),false);
  assert.equal(view.repeatedAlert(success,20),true);
  assert.equal(view.repeatedAlert(run,30),false);
  assert.equal(view.repeatedAlert(success,40),false);
  assert.equal(view.repeatedAlert({...success,review:{next_inventory:'2026-12-27T22:10:00+01:00'}},50),false);
  assert.equal(view.repeatedAlert({...success,review:{posts:2,channels:1,eligible:1}},60),false);
  assert.match(view.result('',{...success,review:{posts:2,channels:1,eligible:1}}).body,/2 posts across 1 channel/);
  assert.equal(view.repeatedAlert({job_id:'other',status:'ok'},70),false);
  assert.equal(view.repeatedAlert({job_id:'other',status:'ok'},80),false);
});

test('plain-language cause and next step agree in the small notice and reader',()=>{
  const view=reports('nl');
  for(const [reason,expected] of [
    ['projects_paused',/projecten.*Lovable.*pauze/i],
    ['booking_changed',/geen afspraak.*prijs.*controleer/i],
    ['missing_folder',/map.*ontbreekt.*beheerder/i],
    ['domain_suspended',/blog.*domeinnaam.*geschorst/i],
    ['review_chat_timeout',/Google Chat.*op tijd.*herinnering.*controleer/i],
    ['review_change',/Buffer.*wijziging.*controleer/i],
    ['inbox_credits',/inbox.*tegoed/i],
    ['exit',/geen uitleg/i],
    ['unknown',/geen uitleg/i]
  ]){
    const row={...run,name:'Test',failure:{reason,exit:1}};
    const result=view.result('Traceback: confidential',row);
    assert.match(result.body,expected);
    assert.ok(view.statusText(row,'failed').includes(result.body));
    assert.doesNotMatch(view.statusText(row,'failed'),/foutcode|traceback|confidential/i);
    assert.match(result.details,/Foutcode/);
    assert.doesNotMatch(reports('en').result('',row).body,/geen uitleg|no specific cause|script stopped|task could not finish/i);
  }
});
