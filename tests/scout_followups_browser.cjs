/* Isolated browser smoke test, no production data or mail. Run from repository root. */
const {chromium} = require('playwright');
const assert = require('node:assert/strict');

(async () => {
  const browser = await chromium.launch({executablePath:process.env.CHROMIUM || '/usr/bin/chromium', args:['--no-sandbox']});
  try {
    for(const width of [320,390,768,1280]) for(const lang of ['nl','en']) {
      const p=await browser.newPage({viewport:{width,height:960},timezoneId:'America/New_York'});
      p.setDefaultTimeout(4500);
      const errors=[];
      p.on('pageerror',error=>errors.push(error.message));
      await p.route('http://localhost/**', route=>route.fulfill({contentType:'text/html',body:
        `<html class="dark" lang="${lang}"><style>body{background:#0b1220;font:15px Arial;--border:#2c3b52;--surface:#15243b;--text:white;--strong:white;--muted:#a9bdd5;--accent:#56c2ff;--sp-radius-lg:16px;color:white} .sm-btn{background:var(--surface);border:1px solid var(--border);border-radius:8px;color:white;padding:8px}</style>
         <main id="mainStudio"></main></html>`}));
      await p.goto('http://localhost/');
      for(const path of ['static/orgmgmt.css','static/workplace.css','static/scout-followups.css','static/synthwave-skin.css'])await p.addStyleTag({path});
      await p.evaluate(()=>{
        window.S={activeProfile:'test'};
        window.__GOV_ME__={email:'test@example.test'};
        window.SynthPulseWorkspace={allowed:()=>true};
        window.SynPulseFriendlyTools={bots:{avatarHtml:()=>''}}; window.li=()=>'';
        window.t=x=>x;
        window.SPStudio={icon:()=>'<svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 11a9 9 0 1 1 2 7M3 5v6h6M12 7v5l3 2"/></svg>'};
        localStorage.setItem('sp-lens-home','mine');
        const item={id:'a'.repeat(32),title:'Offerte Q17 · <img src=x onerror=alert()>',state:'proposed',
          source:'https://mail.google.com/mail/u/?authuser=example#all/11',reason:'confirm',suggested:'2027-01-06',revision:0};
        const data={enabled:true,team:{count:2,ready:true,assessed:3,coordinated:1,last:1},profile:'synthwave-proposals',next_run:'2027-01-07T08:10:00+01:00',items:[item],goals:[]};
        window.calls=[];
        window.scoutData=data;
        window.reads=0;
        window.api=async(path,opts)=>{
          if(path.startsWith('/api/me/findings')){
            const byScout=path.includes('surface=scouts');
            return {findings:[{bot:byScout?'Planning':'Sales',body:byScout?'Check project status':'Review the quote',at:1767225600,session_id:'a'}]};
          }
          if(!path.startsWith('/api/scout/followups'))return {};
          if(!opts.body)window.reads++;
          if(opts.body){
            const args=JSON.parse(opts.body);
            window.calls.push({method:opts.method,args});
            if(args.action==='confirm'){
              Object.assign(item,{state:'waiting',reason:'scheduled',revision:1,goal_id:'example'});
              data.goals=[{id:'example',title:args.goal,target:3,completed:0}];
            }
            if(args.action==='resolve')Object.assign(item,{state:'resolved',reason:'confirmed'});
          }
          return window.scoutData;
        };
      });
      for(const path of ['static/scout-followups.js','static/workplace.js'])await p.addScriptTag({path});
      await p.evaluate(()=>SPWorkplace.render(document.querySelector('main')));
      const card=p.locator('[data-wp-findings]');
      const tab=name=>card.locator('[data-finding-feed='+name+']');
      const switchLens=lens=>p.evaluate(l=>{
        localStorage.setItem('sp-lens-home',l);
        document.dispatchEvent(new CustomEvent('sp-lens-change',{detail:{surface:'home'}}));
      },lens);
      await p.locator('[data-wp-followups]:visible').waitFor();
      if(process.env.SCOUT_PREVIEW && lang==='en')await card.screenshot({path:process.env.SCOUT_PREVIEW+'/'+width+'-overview.png'});
      assert.equal(await card.locator('[data-wp-followups]').count(),1);
      assert.equal(await card.locator('h3').count(),1);
      assert.equal(await card.locator('.wp-card').count(),0);
      assert.equal(await card.locator('[data-action=discover]').isVisible(),false);
      await tab('followups').click();
      assert.equal(await card.locator('[data-finding-index]:visible').count(),0);
      await card.locator('summary').click();
      await p.selectOption('[name=goal_id]','new');
      await p.fill('[name=goal]','Q1');
      await p.fill('[name=target]','3');
      assert.equal(await p.locator('img').count(),0);
      await switchLens('mine'); // unrelated dashboard repaint
      assert.equal(await tab('followups').getAttribute('aria-pressed'),'true');
      assert.equal(await p.evaluate(()=>window.reads),1);
      await tab('scouts').click();
      await card.getByText('Check project status').waitFor();
      await tab('followups').click();
      assert.equal(await p.inputValue('[name=goal]'),'Q1');
      assert.equal(await card.evaluate(el=>el.scrollWidth<=el.clientWidth),true);
      if(process.env.SCOUT_PREVIEW && lang==='nl')await card.screenshot({path:process.env.SCOUT_PREVIEW+'/'+width+'.png'});
      await p.locator('[type=submit]').click();
      await p.locator('[data-action=resolve]').click();
      const calls=await p.evaluate(()=>window.calls);
      assert.deepEqual(calls.map(c=>c.method),['POST','PATCH']);
      assert.equal(calls[0].args.local,'2027-01-07T09:00');
      assert.equal(calls[1].args.revision,1);
      assert.match(await card.innerText(),/2 Scouts/);
      assert.match(await card.innerText(),lang==='nl'
        ? /1 aanvullende controle toegewezen/ : /1 supporting check assigned/);
      await card.locator('[data-action=discover]').click();
      assert.equal(await p.evaluate(()=>window.calls.at(-1).args.action),'discover');
      await tab('recent').click();
      await card.getByText('Review the quote').waitFor();
      await p.evaluate(()=>{window.scoutData={enabled:false,team:{count:1,ready:true,assessed:0,coordinated:0,last:null}};});
      await card.locator('[data-action=refresh]').click();
      await card.getByText('1 Scout',{exact:true}).waitFor();
      assert.equal(await tab('followups').isVisible(),false);
      assert.equal(await card.locator('[data-action=discover]').count(),0);
      assert.equal(await card.evaluate(el=>el.scrollWidth<=el.clientWidth),true);
      const reads=await p.evaluate(()=>window.reads);
      await switchLens('org');
      assert.equal(await card.locator('[data-wp-followups]').count(),0);
      assert.equal(await p.evaluate(()=>window.reads),reads);
      assert.deepEqual(errors,[]);
      await p.close();
      console.log(width,lang,'OK');
    }
  }finally{await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1});
