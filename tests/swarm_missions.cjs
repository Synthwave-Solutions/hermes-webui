/* Isolated fixture. Real panel styles, no authenticated services or external requests. */
const fs = require('node:fs');
const assert = require('node:assert/strict');
const {chromium} = require('playwright');
const source = name => fs.readFileSync('static/'+name, 'utf8');

(async () => {
  const browser = await chromium.launch({executablePath:process.env.CHROMIUM || '/usr/bin/chromium', args:['--no-sandbox']});
  try {
    for(const width of [1440,840,390]) {
      const page = await browser.newPage({viewport:{width,height:900}});
      page.setDefaultTimeout(4500);
      const errors = [];
      page.on('pageerror', e => errors.push(e.message));
      await page.route('**/*', route => route.abort());
      await page.setContent('<html lang="'+(width===840?'en':'nl')+'"><body style="display:block;overflow:auto"><section id="swHome" style="max-width:100%;box-sizing:border-box"><div id="swMissions"></div></section></body></html>');
      for(const f of ['style.css','swarms.css','swarm-missions.css'])await page.addStyleTag({content:source(f)});
      await page.evaluate(()=>{
        const schedule=window.setTimeout.bind(window);
        window.setTimeout=(fn,ms,...args)=>{
          if(ms===7000)window.poll=fn;
          return schedule(fn,ms,...args);
        };
        window.calls=[];
        window.SPSwarms={handoffMission:m=>{window.handoff=m;},scheduleMission:payload=>{window.planned=payload;}};
        window.reads=0;
        window.missions=[];
        window.enabled=true;
        window.budget=false;
        window.online=true;
        window.engines=['hermes','opencode'];
        window.api=async(path,opt={})=>{
          const url=new URL(path,'http://fixture.invalid');
          if(url.pathname!=='/api/swarms/missions')throw Error('wrong path');
          if(opt.method!=='POST'){
            ++window.reads;
            const id=window.lastQuery=url.searchParams.get('mission_id');
            const detail=id?window.missions.find(m=>m.id===id):window.missions[0];
            const missions=window.missions.slice(0,1).map(({id,goal,status,updated})=>({id,goal,status,updated}));
            return structuredClone({enabled:window.enabled,budget_supported:window.budget,online:window.online,engines:window.engines,missions,detail});
          }
          const b=JSON.parse(opt.body);
          calls.push(b);
          if(b.action==='create'){
            if(calls.length===1)throw Error('timeout');
            const tasks=b.tasks.map((t,i)=>({...t,id:'t'+i,status:i?'blocked':'done',attempts:1,checkpoint:'Step 1',error:i?'Missing access':'',result:i?'':'<img onerror=alert() src=x>',updated:1700000000}));
            tasks.push({id:'synthesis',team:'Synthesis',goal:'Combine',engine:'hermes',status:'waiting',attempts:0});
            window.missions=[{...b,id:'m1',status:'active',messages:[],tasks,created:1700000000,updated:1700000001}];
          }
          const m=window.missions[0];
          if(b.action==='message')m.messages.push({...b,sender:'Operator',created:1700000002});
          if(b.action==='steer')m.directives.push({...b,id:'d'+calls.length,delivered:false,created:1700000003});
          if(['approve','deny'].includes(b.action))m.approvals.find(a=>a.id===b.approval_id).status=b.action==='approve'?'approved':'denied';
          if(b.action==='approve'&&b.approval_id==='plan')m.status='active';
          if(b.action==='pause')m.status='paused';
          if(b.action==='resume')m.status='active';
          if(b.action==='cancel')m.status='cancelled';
          if(b.action==='retry')m.tasks[1].status='ready';
          return {mission:structuredClone(m)};
        };
      });
      await page.addScriptTag({content:source('swarm-missions.js')});
      await page.evaluate(()=>{SPMissions.load(document.getElementById('swMissions')); SPMissions.load(document.getElementById('swMissions'));});
      const q=sel=>page.locator('#swMissions '+sel);
      await q('[name=goal]').fill('Analyse <b>check</b>');
      assert.equal(await page.evaluate(()=>window.reads),1);
      assert.match(await q('.spm-scope').innerText(),/goedkeuren|approval/i);
      for(const field of ['parallelism','max_depth','max_tasks']){
        const input=q('[name='+field+']');
        assert.equal(await input.inputValue(),'');
        assert.equal(await input.getAttribute('max'),null);
        assert.equal(await input.getAttribute('step'),'1');
      }
      assert.match(await q('.spm-hint').first().innerText(),/wachtrij|queue/i);
      assert(!await q('[name=capabilities]').isChecked());
      assert.deepEqual(await q('[name=approval_mode]').evaluateAll(nodes=>nodes.map(n=>n.value).sort()),['approve','auto','bypass','each']);
      assert(await q('[name=approval_mode][value=auto]').isChecked());
      assert(!await q('[name=budget]').isVisible());
      assert(await q('.spm-unpriced').isVisible());
      await q('[data-act=add]').click();
      assert.equal(await q('[name=team]').count(),3);
      await q('[data-act=remove]').last().click();
      assert.equal(await q('[value=deerflow]').count(),0);
      assert.equal(await q('.spm-deerflow').isVisible(),false);
      await page.evaluate(async()=>{window.engines.push('deerflow');await window.poll();});
      assert(await q('.spm-deerflow').isVisible());
      await q('[data-act=add]').click();
      for(const i of [0,1,2]){
        await q('[name=team]').nth(i).fill('Group '+i);
        await q('[name=work]').nth(i).fill('Check '+i);
      }
      await q('[name=engine]').nth(1).selectOption('opencode');
      await q('[name=engine]').nth(2).selectOption('deerflow');
      await page.evaluate(async()=>{window.engines.pop();await window.poll();});
      assert.equal(await q('[value=deerflow]').count(),0);
      assert.equal(await q('[name=engine]').nth(2).inputValue(),'');
      await q('[data-act=schedule]').click();
      assert.equal(await page.evaluate(()=>window.planned),undefined);
      await page.evaluate(async()=>{window.engines.push('deerflow');await window.poll();});
      assert.equal(await q('[name=engine]').nth(2).inputValue(),'deerflow');
      await q('[data-act=schedule]').click();
      const defaults=await page.evaluate(()=>window.planned);
      assert.equal(defaults.budget_cents,0);
      assert.equal(defaults.capabilities,false);
      assert.equal(defaults.max_depth,-1);
      assert.equal(defaults.parallelism,0);
      assert.equal(defaults.max_tasks,0);
      assert.equal(defaults.approval_mode,'auto');
      await q('[name=approval_mode][value=bypass]').check();
      for(const act of ['schedule','create']){
        let warning='';
        page.once('dialog',d=>{warning=d.message();d.dismiss();});
        await q('[data-act='+act+']').click();
        assert.match(warning,/verplichte|mandatory/i);
        assert.equal(await page.evaluate(()=>window.planned.approval_mode),'auto');
        assert.equal(await page.evaluate(()=>window.calls.length),0);
      }
      page.once('dialog',d=>d.accept());
      await q('[data-act=schedule]').click();
      assert.equal(await page.evaluate(()=>window.planned.approval_mode),'bypass');
      await q('[name=approval_mode][value=approve]').check();
      await q('[name=max_depth]').fill('0');
      await q('[data-act=schedule]').click();
      assert.equal(await page.evaluate(()=>window.planned.max_depth),0);
      assert.equal(await page.evaluate(()=>window.planned.approval_mode),'approve');
      await q('[name=approval_mode][value=each]').check();
      await page.evaluate(()=>{window.planned=null;});
      for(const [name,value] of [['max_depth','-1'],['max_tasks','3.5'],['parallelism','0'],['parallelism','1.2']]){
        const field=q('[name='+name+']');
        await field.fill(value);
        await q('[data-act=schedule]').click();
        assert.equal(await page.evaluate(()=>window.planned),null);
        await field.fill('');
      }
      await q('[name=max_tasks]').fill('2');
      await q('[data-act=create]').click();
      assert.equal(await page.evaluate(()=>window.calls.length),0);
      await q('[name=max_tasks]').fill('4096');
      await q('[name=max_depth]').fill('19');
      await q('[name=capabilities]').check();
      await q('[name=parallelism]').fill('512');
      await page.evaluate(async()=>{window.budget=true;await window.poll();});
      await q('[name=budget]').fill('10.29');
      await page.evaluate(async()=>{window.budget=false;await window.poll();});
      assert(await q('[data-act=create]').isDisabled());
      assert(await q('[data-act=schedule]').isDisabled());
      await page.evaluate(async()=>{window.budget=true;await window.poll();});
      if(process.env.SHOTS)await page.screenshot({path:process.env.SHOTS+'/mission-create-'+width+'.png'});
      await q('[data-act=schedule]').click();
      const scheduled=await page.evaluate(()=>window.planned);
      assert.equal(scheduled.parallelism,512);
      assert.equal(scheduled.max_depth,19);
      assert.equal(scheduled.approval_mode,'each');
      assert.equal(scheduled.max_tasks,4096);
      assert.equal(scheduled.capabilities,true);
      assert.equal(scheduled.budget_cents,1029);
      assert.equal(scheduled.tasks.length,3);
      assert.equal(scheduled.tasks[1].engine,'opencode');
      assert.equal(scheduled.tasks[2].engine,'deerflow');
      assert(!('key' in scheduled)&&!('action' in scheduled));
      assert.equal(await page.evaluate(()=>window.calls.length),0);
      for(let i=0;i<2;i++)await q('[data-act=create]').click();
      await q('[data-act=pause]').waitFor();
      const [a,b]=await page.evaluate(()=>window.calls);
      assert.match(a.key,/^[a-f0-9]{32}$/);
      assert.deepEqual(a,b);
      assert.deepEqual(b,{...scheduled,key:b.key,action:'create'});
      assert.match(await q('.spm-limits').innerText(),/3 \/ 4096/);
      assert.match(await q('.spm-limits').innerText(),/19/);
      assert.match(await q('.spm-limits').innerText(),/Elke stap|Every step/i);
      assert.match(await q('.spm-summary').innerText(),/512/);
      await page.evaluate(async()=>{
        const m=window.missions[0];
        m.max_depth=0;
        await window.poll();
      });
      assert.match(await q('.spm-limits').innerText(),/Uit|Off/i);
      await q('[data-act=new]').click();
      assert(await q('[name=approval_mode][value=auto]').isChecked());
      assert(!await q('[name=capabilities]').isChecked());
      await q('[data-act=new]').click();
      assert.equal(b.tasks[1].engine,'opencode');
      assert.equal(b.tasks[2].engine,'deerflow');
      assert.equal(await q('img').count(),0);
      assert.equal(await q('.spm-card').count(),4);
      if(process.env.SHOTS)await page.screenshot({path:process.env.SHOTS+'/mission-board-'+width+'.png'});
      await q('[data-act=pause]').click();
      await q('[data-act=resume]').click();
      await q('[data-act=retry]').first().click();
      await q('[name=recipient]').selectOption({label:'Group 0'});
      await q('[name=message]').fill('Proceed <script>');
      await q('details').last().locator('summary').click();
      await page.evaluate(async()=>{
        window.missions[0].tasks[1].status='running';
        await window.poll();
      });
      assert.equal(await q('[name=message]').inputValue(),'Proceed <script>');
      assert.equal(await q('details[open]').count(),1);
      await q('[data-act=message]').click();
      await page.waitForFunction(()=>window.calls.length===6);
      const actions=await page.evaluate(()=>window.calls);
      assert.equal(actions[4].task_id,'t1');
      assert.equal(actions[5].team,'Group 0');
      assert.equal(actions[5].mission_id,'m1');
      assert.equal(await q('script').count(),0);
      assert(await page.evaluate(()=>document.querySelector('#swMissions').scrollWidth<=document.querySelector('#swMissions').clientWidth+1));
      await page.evaluate(async()=>{
        const m=window.missions[0];
        m.spent_cents=119;
        m.activity=[{operation:'skills_list',cents:0,child_id:'child1',task_id:'t1',created:1700000000}];
        m.tasks[0].status='joining';
        Object.assign(m.tasks[1],{parent_id:'t0',depth:1,children:[
          {id:'child1',status:'running',tool:'browser<script>',updated:1700000000},
          {id:'child2',status:'stopping',tool:'search',updated:1700000000}
        ]});
        m.directives=[];
        m.approvals=['pending','pending','expired'].map((status,i)=>({
          id:'a'+i,status,task_id:'t1',name:i===1?'model_step':'send',arguments:{recipient:'<img src=x>',index:i},created:1700000000
        }));
        await window.poll();
      });
      assert.match(await q('.spm-cost').innerText(),/1[.,]19.*10[.,]29/);
      assert.equal(await q('.spm-card').count(),4);
      assert.match(await q('.spm-card[data-id=t1] .spm-parent').innerText(),/Group 0/);
      assert.equal(await q('.spm-child').count(),2);
      assert.match(await q('.spm-child').last().innerText(),/Stopping|Wordt gestopt/);
      await q('.spm-parent').click();
      assert.equal(await page.evaluate(()=>document.activeElement.dataset.id),'t0');
      assert.equal(await q('.spm-child [data-act=target]').count(),1);
      assert.equal(await q('script').count(),0);
      assert.equal(await q('img').count(),0);
      await q('[name=filter]').fill('browser');
      assert.equal(await q('.spm-card:visible').count(),1);
      await q('[name=filter]').fill('');
      const controls=q('[data-act=approve]');
      assert.equal(await controls.count(),2);
      const history=q('details[data-part=activity]');
      await history.locator('summary').click();
      assert.match(await history.innerText(),/skills_list/);
      const approval=q('.spm-approval[data-id=a0]');
      await approval.locator('summary').click();
      assert.deepEqual(JSON.parse(await approval.locator('pre').textContent()),{recipient:'<img src=x>',index:0});
      if(process.env.SHOTS)await page.screenshot({path:process.env.SHOTS+'/mission-control-'+width+'.png'});
      await page.evaluate(async()=>{
        window.missions[0].tasks[1].checkpoint='refreshed';
        await window.poll();
      });
      assert.equal(await approval.locator('details[open]').count(),1);
      assert(await history.evaluate(d=>d.open));
      page.once('dialog',d=>d.dismiss());
      await controls.first().click();
      assert.equal(await page.evaluate(()=>window.calls.length),6);
      page.once('dialog',d=>d.accept());
      await controls.first().click();
      assert.match(await q('.spm-approval[data-id=a1] summary').innerText(),/Modelstap|Model step/i);
      await q('.spm-approval[data-id=a1] summary').click();
      await q('[data-act=deny]').click();
      assert.equal(await controls.count(),0);
      assert.deepEqual(await page.evaluate(()=>window.calls.slice(-2)),[
        {action:'approve',mission_id:'m1',approval_id:'a0'},
        {action:'deny',mission_id:'m1',approval_id:'a1'}
      ]);
      await q('.spm-child [data-act=target]').click();
      await q('[name=direction]').fill('Focus <script>');
      await page.evaluate(async()=>{window.missions[0].tasks[1].children[0].tool='source';await window.poll();});
      assert.equal(await q('[name=direction]').inputValue(),'Focus <script>');
      await q('[data-act=steer]').click();
      await q('.spm-card[data-id=t1] [data-act=target]').first().click();
      await q('[name=direction]').fill('Review again');
      await q('[data-act=steer]').click();
      assert.deepEqual(await page.evaluate(()=>window.calls.slice(-2)),[
        {action:'steer',mission_id:'m1',task_id:'t1',child_id:'child1',text:'Focus <script>'},
        {action:'steer',mission_id:'m1',task_id:'t1',text:'Review again'}
      ]);
      await page.evaluate(async()=>{window.missions[0].directives[0].delivered=true;await window.poll();});
      assert.equal(await q('.spm-direction').count(),2);
      assert.equal(await q('.spm-direction.is-delivered').count(),1);
      assert.equal(await q('script').count(),0);
      await q('.spm-child [data-act=target]').click();
      await q('[name=direction]').fill('Stop');
      await page.evaluate(async()=>{window.missions[0].tasks[1].children[0].status='done';await window.poll();});
      assert(await q('[data-act=steer]').isDisabled());
      assert(await page.evaluate(()=>document.querySelector('#swMissions').scrollWidth<=document.querySelector('#swMissions').clientWidth+1));
      page.once('dialog',d=>d.accept());
      await q('[data-act=cancel]').click();
      await page.waitForFunction(()=>window.calls.at(-1)?.action==='cancel');
      assert.equal(await q('[data-act=handoff]').count(),0);
      await page.evaluate(async()=>{
        window.missions.push({...structuredClone(window.missions[0]),id:'b'.repeat(32),goal:'Earlier run',status:'completed'});
        const original=window.api;
        let release;
        window.api=async(...args)=>{
          const response=await original(...args);
          await new Promise(resolve=>{release=resolve;});
          return response;
        };
        const oldPoll=window.poll();
        window.api=original;
        await SPMissions.select('b'.repeat(32));
        release();
        await oldPoll;
      });
      assert.equal(await page.evaluate(()=>window.lastQuery),'b'.repeat(32));
      assert.equal(await q('.spm-id').innerText(),'b'.repeat(32));
      assert.equal(await q('.spm-select').inputValue(),'b'.repeat(32));
      await page.evaluate(()=>window.poll());
      assert.equal(await q('.spm-select').inputValue(),'b'.repeat(32));
      await q('[data-act=handoff]').click();
      assert.equal(await page.evaluate(()=>window.handoff?.id),'b'.repeat(32));
      assert.equal(await page.evaluate(()=>window.handoff?.tasks.length),4);
      assert.equal(await page.evaluate(()=>window.calls.at(-1)?.action),'cancel');
      await page.evaluate(()=>SPMissions.select('missing'));
      assert.equal(await q('.spm-select').inputValue(),'b'.repeat(32));
      await q('.spm-select').selectOption('m1');
      await page.waitForFunction(()=>window.lastQuery==='m1');
      assert.equal(await q('.spm-id').innerText(),'m1');
      assert.equal(await q('[data-act=handoff]').count(),0);
      if(width===1440){
        await page.evaluate(async()=>{
          const m=window.missions[0];
          for(let i=0;i<240;i++)
            m.tasks.push({id:'i'+i,team:'Team '+i,goal:'Large board',engine:'hermes',status:'ready',parent_id:'t0',depth:1});
          await window.poll();
          const lane=document.querySelector('.spm-board section');
          lane.scrollTop=500;
          m.tasks[9].goal='poll update';
          await window.poll();
          if(document.querySelector('.spm-board section').scrollTop!==500)throw Error('lane scroll lost');
        });
        assert.equal(await q('[name=recipient] option').count(),245);
        await q('[name=filter]').fill('Team 239');
        assert.equal(await q('.spm-card:visible').count(),1);
        await q('[data-act=new]').click();
        await q('[name=goal]').fill('Large scheduled swarm');
        await page.evaluate(()=>{
          const add=document.querySelector('[data-act=add]');
          for(let i=0;i<258;i++)add.click();
          if(add.disabled)throw Error('artificial row limit');
          document.querySelectorAll('.spm-worker').forEach((row,i)=>{
            row.querySelector('[name=team]').value='Batch '+i;
            row.querySelector('[name=work]').value='Check '+i;
          });
        });
        assert.equal(await q('.spm-worker').count(),260);
        await q('[data-act=schedule]').click();
        const large=await page.evaluate(()=>window.planned);
        assert.equal(large.tasks.length,260);
        assert.equal(large.max_tasks,0);
        assert.equal(large.max_depth,-1);
        assert.equal(large.parallelism,0);
        await q('[data-act=create]').click();
        const posted=await page.evaluate(()=>window.calls.at(-1));
        assert.deepEqual(posted,{...large,action:'create',key:posted.key});
        assert.equal(await q('.spm-card').count(),261);
        assert.match(await q('.spm-limits').innerText(),/260/);
        assert.match(await q('.spm-limits').innerText(),/Onbeperkt|Unlimited/i);
        assert.match(await q('.spm-summary').innerText(),/Automatisch|Automatic/i);
        assert.doesNotMatch(await q('.spm-limits').innerText(),/\/ 0|-1/);
      }
      await page.evaluate(async()=>{
        const m=window.missions[0];
        m.approval_mode='approve';
        m.status='awaiting_approval';
        m.approvals=[{id:'plan',status:'pending',name:'mission_start',arguments:{goal:'Review <b>plan</b>'},created:1700000000}];
        await window.poll();
      });
      assert.match(await q('.spm-summary').innerText(),/Wacht op goedkeuring|Awaiting approval/i);
      assert(await q('[data-act=cancel]').isEnabled());
      assert.equal(await q('[data-act=pause]').count(),0);
      assert(!await q('[data-act=message]').isVisible());
      const plan=q('.spm-approval[data-id=plan]');
      assert.match(await plan.locator('summary').innerText(),/Missieplan|Mission plan/i);
      await plan.locator('summary').click();
      assert.equal(JSON.parse(await plan.locator('pre').textContent()).goal,'Review <b>plan</b>');
      assert.match(await plan.innerText(),/automati/i);
      await page.evaluate(async()=>{window.missions[0].approval_mode='bypass';await window.poll();});
      assert.match(await plan.innerText(),/bypass/i);
      let planQuestion='';
      page.once('dialog',d=>{planQuestion=d.message();d.accept();});
      await plan.locator('[data-act=approve]').click();
      assert.match(planQuestion,/bypass/i);
      assert(await q('[data-act=pause]').isEnabled());
      assert.equal(await page.evaluate(()=>window.calls.at(-1).approval_id),'plan');
      assert(await q('[data-act=message]').isVisible());
      await q('[data-act=new]').click();
      await q('[name=goal]').fill('Confirm bypass launch');
      for(const row of await q('[name=work]').all())await row.fill('Test');
      await q('[name=approval_mode][value=bypass]').check();
      page.once('dialog',d=>d.accept());
      await q('[data-act=create]').click();
      assert.equal(await page.evaluate(()=>window.calls.at(-1).approval_mode),'bypass');
      await page.evaluate(()=>{SPMissions.leave();window.enabled=false;SPMissions.load(document.getElementById('swMissions'));});
      assert.equal(await page.locator('#swMissions').isVisible(),false);
      await page.evaluate(async()=>{
        SPMissions.leave();
        window.enabled=true;window.online=false;window.missions=[];
        await SPMissions.load(document.getElementById('swMissions'));
      });
      assert(await q('[data-act=create]').isDisabled());
      await page.evaluate(async()=>{
        SPMissions.leave();
        const count=window.reads;
        await window.poll();
        if(count!==window.reads)throw Error('poll after leave');
        window.api=()=>new Promise(resolve=>{window.finish=resolve;});
        const later=SPMissions.load(document.getElementById('swMissions'));
        SPMissions.leave();
        window.finish({enabled:true,online:true,missions:[],engines:['hermes']});
        await later;
      });
      assert.equal(await q('input').count(),0);
      assert.deepEqual(errors,[]);
      console.log(width,'passed');
      await page.close();
    }
  } finally {await browser.close();}
})().catch(err=>{console.error(err);process.exitCode=1;});
