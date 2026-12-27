/* Isolated browser smoke test, no production data or mail. Run from repository root. */
const {chromium} = require('playwright');
const assert = require('node:assert/strict');

(async () => {
  const browser = await chromium.launch({executablePath:process.env.CHROMIUM || '/usr/bin/chromium', args:['--no-sandbox']});
  try {
    for(const width of [320,390,768,1280]) for(const lang of ['nl','en']) {
      const p=await browser.newPage({viewport:{width,height:960},timezoneId:'America/New_York'});
      await p.setContent(`<html lang="${lang}"><style>body{background:#0b1220;font:15px Arial;--border:#2c3b52;--surface:#15243b;--text:white;--muted:#a9bdd5;--accent:#56c2ff;--sp-radius-lg:16px;color:white} .sm-btn{background:var(--surface);border:1px solid var(--border);border-radius:8px;color:white;padding:8px}</style>
         <main class="wp"><div hidden id="card"></div></main></html>`);
      for(const path of ['static/workplace.css','static/scout-followups.css'])await p.addStyleTag({path});
      await p.addScriptTag({path:'static/scout-followups.js'});
      await p.evaluate(async()=>{
        const item={id:'a'.repeat(32),title:'Offerte Q17 · <img src=x onerror=alert()>',state:'proposed',
          source:'https://mail.google.com/mail/u/?authuser=example#all/11',reason:'confirm',suggested:'2027-01-06',revision:0};
        const data={enabled:true,team:{count:2,ready:true,assessed:3,coordinated:1,last:1},profile:'synthwave-proposals',next_run:'2027-01-07T08:10:00+01:00',items:[item],goals:[]};
        window.calls=[];
        window.api=async(path,opts)=>{
          if(opts.body){
            const args=JSON.parse(opts.body);
            window.calls.push({method:opts.method,args});
            if(args.action==='confirm'){
              Object.assign(item,{state:'waiting',reason:'scheduled',revision:1,goal_id:'example'});
              data.goals=[{id:'example',title:args.goal,target:3,completed:0}];
            }
            if(args.action==='resolve')Object.assign(item,{state:'resolved',reason:'confirmed'});
          }
          return data;
        };
        await window.SPFollowups.mount(document.querySelector('#card'));
      });
      await p.locator('summary').click();
      await p.selectOption('[name=goal_id]','new');
      await p.fill('[name=goal]','Q1');
      await p.fill('[name=target]','3');
      assert.equal(await p.locator('img').count(),0);
      assert.equal(await p.evaluate(()=>document.body.scrollWidth<=innerWidth),true);
      if(process.env.SCOUT_PREVIEW && lang==='nl')await p.screenshot({path:process.env.SCOUT_PREVIEW+'/'+width+'.png'});
      await p.locator('[type=submit]').click();
      await p.locator('[data-action=resolve]').click();
      const calls=await p.evaluate(()=>window.calls);
      assert.deepEqual(calls.map(c=>c.method),['POST','PATCH']);
      assert.equal(calls[0].args.local,'2027-01-07T09:00');
      assert.equal(calls[1].args.revision,1);
      assert.match(await p.locator('#card').innerText(),/2 Scouts/);
      assert.match(await p.locator('#card').innerText(),lang==='nl'
        ? /1 aanvullende controle toegewezen/ : /1 supporting check assigned/);
      await p.evaluate(async()=>{
        const local=document.createElement('div');local.id='local';
        document.body.appendChild(local);
        window.api=async()=>({enabled:false,team:{count:1,ready:true,assessed:0,coordinated:0,last:null}});
        await window.SPFollowups.mount(local);
      });
      assert.match(await p.locator('#local').innerText(),/1 Scout/);
      assert.equal(await p.locator('#local [data-action=discover]').count(),0);
      assert.equal(await p.evaluate(()=>document.body.scrollWidth<=innerWidth),true);
      await p.close();
      console.log(width,lang,'OK');
    }
  }finally{await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1});
