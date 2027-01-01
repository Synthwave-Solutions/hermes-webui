/* Private mission board. All state belongs to one mounted Swarms pane. */
window.SPMissions = (() => {
  'use strict';
  const endpoint = '/api/swarms/missions';
  const tr = (nl,en) => document.documentElement.lang.startsWith('nl') ? nl : en;
  const h = value => String(value ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]);
  const engineName = e => ({hermes:'Hermes',opencode:'OpenCode',deerflow:'DeerFlow'})[e] || e;
  const time = stamp => stamp ? new Date(stamp*1000).toLocaleString(document.documentElement.lang || 'en',{dateStyle:'short',timeStyle:'short'}) : '';
  const status = s => ({
    awaiting_approval:tr('Wacht op goedkeuring','Awaiting approval'),
    active:tr('Actief','Active'),paused:tr('Gepauzeerd','Paused'),completed:tr('Afgerond','Completed'),
    cancelled:tr('Gestopt','Cancelled'),blocked:tr('Geblokkeerd','Blocked'),waiting:tr('Wacht','Waiting'),
    joining:tr('Wacht op subtaken','Waiting for subtasks'),pending:tr('Te beoordelen','Pending'),
    approved:tr('Goedgekeurd','Approved'),denied:tr('Geweigerd','Denied'),expired:tr('Verlopen','Expired'),
    stopping:tr('Wordt gestopt','Stopping'),
    failed:tr('Mislukt','Failed'),error:tr('Fout','Error'),queued:tr('In wachtrij','Queued'),
    ready:tr('In wachtrij','Queued'),running:tr('Actief','Running'),done:tr('Klaar','Done')
  })[s] || tr('Onbekend','Unknown');
  const money = cents => (Number(cents||0)/100).toLocaleString(document.documentElement.lang || 'en',{style:'currency',currency:'USD'});
  const closed = m => !m||['cancelled','completed'].includes(m.status);
  const running = task => task?.status==='running';
  const approvalModes = () => [
    ['auto',tr('Automatisch','Automatic'),tr('Veilige stappen direct. Andere tools vragen akkoord per actie.','Safe steps run immediately. Other tools need approval for each exact action.')],
    ['approve',tr('Eerst het plan','Plan first'),tr('Beoordeel het missieplan voor de start. Daarna geldt Automatisch.','Review the mission plan before launch. Automatic mode applies after approval.')],
    ['each',tr('Elke stap','Every step'),tr('Keur elke modelstap en elke tool apart goed, ook bij lezen.','Approve each model step and each tool separately, including reads.')],
    ['bypass',tr('Bypass','Bypass'),tr('Geen extra swarmbevestigingen. Verplichte controles blijven gelden.','No additional swarm confirmations. Mandatory checks still apply.')]
  ];
  const requestLabel = name => name==='mission_start'?tr('Missieplan','Mission plan'):
    name==='model_step'?tr('Modelstap','Model step'):name;
  function approvalHint(mission,request){
    if(request.name==='mission_start'){
      return mission.approval_mode==='bypass'
        ?tr('Goedkeuren start deze missie met Bypass. Alleen verplichte controles blijven gelden. Weigeren annuleert de missie.','Approval starts this mission in Bypass mode. Mandatory checks still apply. Denial cancels the mission.')
        :tr('Goedkeuren start deze missie in de automatische stand. Weigeren annuleert de missie.','Approval starts this mission in automatic mode. Denial cancels the mission.');
    }
    if(request.name==='model_step')return tr('Dit akkoord geldt voor één modelstap.','Approval covers this model step only.');
    return tr('Controleer alle argumenten. Goedkeuren geeft toestemming om deze actie uit te voeren.','Check all arguments. Approval authorizes this exact action.');
  }
  function approvalChoices(){
    return '<fieldset class="spm-modes"><legend>'+tr('Goedkeuring','Approval mode')+'</legend><div>'+
      approvalModes().map(([mode,label,help])=>'<label><input type="radio" name="approval_mode" value="'+mode+'" '+(mode==='auto'?'checked':'')+'>'+
        '<span><b>'+label+'</b><small>'+help+'</small></span></label>').join('')+'</div></fieldset>';
  }
  const button = (action,name,options='') => '<button type="button" data-act="'+action+'" '+options+'>'+name+'</button>';
  const uuid = () => Array.from(crypto.getRandomValues(new Uint8Array(16)),n=>n.toString(16).padStart(2,'0')).join('');
  let active;
  function leave(){
    const view=active;
    active=null;
    if(!view)return;
    clearTimeout(view.timer);
    view.controller.abort();
    view.root.replaceChildren();
    view.root.hidden=true;
    view.root.classList.remove('spm');
  }
  function load(root){
    if(!root || active?.root===root)return;
    leave();
    const view=active={root,controller:new AbortController()};
    root.hidden=true;
    root.classList.add('spm');
    const $=s=>root.querySelector(s);
    const all=s=>[...root.querySelectorAll(s)];
    let missions=[],selected='',online=false,engines=[],pending,busy=false,revision=0;
    let detail=null,budgetSupported=false,target=null;
    const taskFor=id=>detail?.tasks.find(t=>t.id===id);
    const taskName=t=>t?.team==='Synthesis'?tr('Eindresultaat','Synthesis'):t?.team;
    function canSteer(task,childId){
      return !closed(detail)&&running(task)&&(!childId||running(task.children?.find(c=>c.id===childId)));
    }
    const summary=({id,goal,status,updated})=>({id,goal,status,updated});
    const note=msg=>{$('.spm-note').textContent=msg;};
    const unavailable=tr('Kies een beschikbare engine of wacht tot de gekozen engine terug is.','Choose an available engine or wait for the selected engine to return.');
    function engineOptions(value){
      return engines.map(e=>'<option value="'+h(e)+'" '+(e===value?'selected':'')+'>'+h(engineName(e))+'</option>').join('');
    }
    function updateRowCount(added){
      const rows=$('.spm-rows').children;
      const count=rows.length;
      // Adding to a large mission only changes the last number.
      if(added)added.querySelector('span').textContent=String(count).padStart(2,'0');
      else Array.from(rows).forEach((row,i)=>{row.querySelector('span').textContent=String(i+1).padStart(2,'0');});
      rows[0].querySelector('[data-act=remove]').disabled=count===1;
      $('[name=max_tasks]').min=count;
      $('.spm-count').textContent=count;
    }
    function sync(){
      const budget=$('[name=budget]');
      const lost=!budgetSupported&&Number(budget.value)>0;
      budget.disabled=!budgetSupported;
      $('.spm-budget').hidden=!budgetSupported;
      $('.spm-unpriced').hidden=budgetSupported;
      $('[data-act=drop-budget]').hidden=!lost;
      $('[data-act=create]').disabled=busy||!online||!engines.length||lost;
      const schedule=$('[data-act=schedule]');
      schedule.hidden=typeof window.SPSwarms?.scheduleMission!=='function';
      schedule.disabled=busy||!engines.length||lost;
      $('.spm-editor fieldset').disabled=busy;
      $('.spm-select').disabled=busy;
      for(const el of all('.spm-live button,.spm-inbox button,.spm-steering button'))el.disabled=busy;
      const steering=$('.spm-steering');
      steering.hidden=!target;
      if(target){
        const valid=canSteer(taskFor(target.task_id),target.child_id);
        $('[data-act=steer]').disabled=busy||!valid;
        $('.spm-destination').textContent=target.label;
        $('.spm-delivery').textContent=valid?
          tr('Bij de volgende modelstap of als vervolgopdracht.','Delivered at the next model step or as a follow-up.'):
          tr('Deze agent is niet meer actief. Je concept blijft hier staan.','This agent is no longer active. Your draft is preserved.');
      }
    }
    function addRow(team=''){
      const item=document.createElement('div');
      item.className='spm-worker';
      item.innerHTML='<span></span><input name="team" aria-label="Team" maxlength="80" placeholder="Team" value="'+h(team)+'" required>'+
        '<textarea rows="1" name="work" aria-label="'+tr('Deeltaak','Task')+'" maxlength="8000" required placeholder="'+tr('Wat levert deze agent op?','What should this agent deliver?')+'"></textarea>'+
        '<select name="engine" aria-label="Engine">'+engineOptions()+'</select>'+
        button('remove','×','aria-label="'+tr('Agent verwijderen','Remove agent')+'"');
      $('.spm-rows').append(item);
      updateRowCount(item);
      return item;
    }
    function mount(){
      root.innerHTML='<div class="spm-bar"><div class="spm-heading"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="3"/><path d="M8 8v8m4-8v4m4-4v6"/></svg>'+
        tr('Missies','Missions')+'</div><span class="spm-signal"></span><select class="spm-select" aria-label="'+tr('Kies missie','Select mission')+'"></select>'+
        button('new',tr('+ Nieuwe missie','+ New mission'))+'</div>'+
        '<small class="spm-scope">'+tr('Standaard alleen onderzoek en analyse. Met extra tools kun je aanvragen hier beoordelen en goedkeuren.','Read-only research by default. With extra tools, review approval requests here.')+
        '<span class="spm-deerflow" hidden>'+tr(' Zonder ingestelde limieten kan DeerFlow ook interne subagents inzetten.',' Without explicit limits, DeerFlow can also use internal subagents.')+'</span></small>'+
        '<div class="spm-note" role="status"></div>'+
        '<form class="spm-editor"><fieldset><label>'+tr('Gezamenlijk doel','Shared goal')+
        '<textarea required rows="2" name="goal" maxlength="8000" placeholder="'+tr('Welk resultaat wil je bereiken?','What outcome do you want?')+'"></textarea></label>'+
        '<div class="spm-row-head"><b>'+tr('Teams en deeltaken','Teams and tasks')+' <small class="spm-count"></small></b>'+button('add',tr('+ Agent','+ Agent'))+'</div>'+
        '<div class="spm-rows"></div><div class="spm-settings">'+
        '<label>'+tr('Max. tegelijk','Max. parallel tasks')+'<input type="number" name="parallelism" min="1" step="1" placeholder="'+tr('Automatisch','Automatic')+'"></label>'+
        '<label>'+tr('Delegatiediepte','Delegation depth')+'<input type="number" name="max_depth" min="0" step="1" placeholder="'+tr('Onbeperkt','Unlimited')+'"></label>'+
        '<label>'+tr('Taaklimiet','Task limit')+'<input type="number" name="max_tasks" min="1" step="1" placeholder="'+tr('Onbeperkt','Unlimited')+'"></label>'+
        '<label class="spm-budget">'+tr('Modelbudget in USD','Model budget in USD')+'<input type="number" name="budget" min="0" max="1000" step="0.01" placeholder="'+tr('Geen limiet','Unlimited')+'"></label></div>'+
        '<small class="spm-hint">'+tr('Laat velden leeg voor onbeperkte taken en diepte. Alleen beschikbare workers draaien tegelijk. Extra taken komen in de wachtrij.','Leave fields blank for unlimited tasks and depth. Only available workers run in parallel. Extra tasks are queued.')+'</small>'+
        '<small class="spm-hint">'+tr('Diepte 0 schakelt delegeren uit. Met een eigen maximum maken agents alleen beheerde subtaken. De taaklimiet telt starttaken en subtaken, zonder eindsynthese.','Set depth to 0 to disable delegation. With explicit limits, agents can only create managed subtasks. The task limit counts initial tasks and subtasks, excluding final synthesis.')+'</small>'+
        '<small class="spm-tariff">'+tr('Interne modelreservering per aanroep vanaf $0,31 plus $15 per miljoen invoerbytes. Ook voor subtaken en herhalingen. Externe diensten vallen erbuiten. 0 betekent onbeperkt.','Internal model reservation per call from $0.31 plus $15 per million input bytes. Includes child tasks and retries. External services excluded. 0 means unlimited.')+'</small>'+
        '<div class="spm-unpriced"><small>'+tr('Geen dollarbudget beschikbaar. Deze worker kan geen harde kostenlimiet garanderen.','A USD budget is unavailable because this worker cannot enforce a hard cost limit.')+'</small>'+
        button('drop-budget',tr('Opgeslagen limiet verwijderen','Remove saved limit'))+'</div>'+
        approvalChoices()+
        '<div class="spm-foot"><label class="spm-opt"><input name="capabilities" type="checkbox">'+tr('Extra tools toestaan binnen je rechten','Enable additional tools within your permissions')+'</label>'+
        '<div class="spm-actions"><button type="submit" class="spm-primary" data-act="create">'+tr('Start missie','Launch mission')+' →</button>'+
        '<button type="submit" data-act="schedule">'+tr('Inplannen','Schedule')+'</button></div></div></fieldset></form>'+
        '<form class="spm-steering" hidden><div class="spm-row-head"><b class="spm-destination"></b>'+button('dismiss',tr('Sluiten','Close'))+'</div>'+
        '<div class="spm-row-head"><textarea name="direction" rows="2" required maxlength="4000" aria-label="'+tr('Instructie','Instruction')+'" placeholder="'+tr('Wat moet deze agent anders doen?','What should this agent change?')+'"></textarea>'+
        '<button type="submit" class="spm-primary" data-act="steer">'+tr('Stuur instructie','Send instruction')+'</button></div><small class="spm-delivery"></small></form>'+
        '<input type="search" hidden name="filter" aria-label="'+tr('Zoek in taken','Search tasks')+'" placeholder="'+tr('Zoek op team, taak, agent of tool…','Find a team, task, agent or tool…')+'">'+
        '<div class="spm-live"></div><div class="spm-inbox" hidden><div class="spm-row-head"><b>'+tr('Teamberichten','Team messages')+'</b></div>'+
        '<div class="spm-log" role="log"></div><form><select name="recipient" aria-label="'+tr('Ontvanger','Recipient')+'"></select>'+
        '<textarea rows="1" maxlength="4000" required name="message" aria-label="'+tr('Bericht','Message')+'" placeholder="'+tr('Deel informatie met dit team…','Share information with this team…')+'"></textarea>'+
        '<button data-act="message" type="submit">'+tr('Verstuur','Send')+'</button></form></div>';
      addRow(tr('Onderzoek','Research'));
      addRow(tr('Controle','Review'));
      $('.spm-editor').hidden=!!missions.length;
      $('.spm-editor').onsubmit=create;
      $('[name=filter]').oninput=filterCards;
      $('.spm-steering').onsubmit=e=>{
        e.preventDefault();
        const text=$('[name=direction]').value.trim();
        if(text&&target&&canSteer(taskFor(target.task_id),target.child_id)){
          post({action:'steer',mission_id:selected,task_id:target.task_id,child_id:target.child_id,text});
        }
      };
      $('.spm-inbox form').onsubmit=message;
      $('.spm-select').onchange=e=>view.select(e.target.value);
    }
    function filterCards(){
      const query=$('[name=filter]').value.trim().toLowerCase();
      const tasks=new Map(detail?.tasks.map(t=>[t.id,t]));
      for(const lane of all('.spm-board section')){
        let count=0;
        for(const node of lane.querySelectorAll('.spm-card')){
          const task=tasks.get(node.dataset.id);
          const terms=[task.team,task.goal,task.id,task.engine,...(task.children||[]).flatMap(c=>[c.id,c.tool])];
          node.hidden=!!query&&!terms.join(' ').toLowerCase().includes(query);
          if(!node.hidden)count++;
        }
        lane.querySelector('.spm-lane span').textContent=count;
      }
    }
    function card(task){
      const parent=taskFor(task.parent_id);
      const details=(field,title)=>!task[field]?'':'<details data-part="'+field+'"><summary>'+title+'</summary><pre>'+h(task[field])+'</pre></details>';
      const steer=id=>!canSteer(task,id)?'':button('target',tr('Bijsturen','Steer'),id?'data-child="'+h(id)+'"':'');
      const children=(task.children||[]).map(c=>'<div class="spm-child"><div class="spm-row-head"><b>'+h(c.tool||tr('Subagent','Subagent'))+'</b>'+steer(c.id)+'</div>'+
        '<small>'+h(status(c.status))+(c.updated?' · '+h(time(c.updated)):'')+'</small><code>'+h(c.id)+'</code></div>').join('');
      return '<article class="spm-card" data-id="'+h(task.id)+'" tabindex="-1">'+
        (parent?button('parent','↳ '+h(taskName(parent))+' · '+tr('Niveau ','Level ')+Number(task.depth),'class="spm-parent"'):'')+
        '<div class="spm-row-head"><b>'+h(taskName(task))+'</b><small>'+h(engineName(task.engine))+'</small></div>'+
        '<div class="spm-task">'+h(task.goal)+'</div><small>'+h(status(task.status))+(task.updated?' · '+h(time(task.updated)):'')+
        (task.attempts>1?' · '+tr('poging ','attempt ')+Number(task.attempts):'')+'</small>'+steer()+
        (children?'<div class="spm-children"><small>'+tr('Interne agents','Internal agents')+'</small>'+children+'</div>':'')+
        details('checkpoint',tr('Tussenstand','Checkpoint'))+details('result',tr('Resultaat','Result'))+
        (task.error?'<div class="spm-error">'+h(task.error)+'</div>':'')+
        (task.status==='blocked'&&!closed(detail)?button('retry',tr('Opnieuw','Retry')):'')+'</article>';
    }
    function approvals(m){
      if(!m.approvals?.length)return '';
      const pending=a=>a.status==='pending'&&!closed(m);
      const rows=[...m.approvals].sort((a,b)=>Number(pending(b))-Number(pending(a)));
      return '<section class="spm-approvals"><b>'+tr('Goedkeuringen','Approvals')+'</b>'+
        rows.map(a=>'<article class="spm-approval" data-id="'+h(a.id)+'"><details data-part="args"><summary>'+
          '<strong>'+h(status(a.status))+'</strong> · '+h(requestLabel(a.name))+(a.task_id?' · '+h(taskName(taskFor(a.task_id))||a.task_id):'')+(a.child_id?' → '+h(a.child_id):'')+' · '+h(time(a.created))+'</summary>'+
          '<pre>'+h(JSON.stringify(a.arguments,null,2))+'</pre>'+
          (pending(a)?'<small>'+approvalHint(m,a)+'</small>'+
          '<div class="spm-actions">'+button('approve',tr('Goedkeuren','Approve'))+button('deny',tr('Weigeren','Deny'))+'</div>':'')+
          '</details></article>').join('')+'</section>';
    }
    function directions(m){
      if(!m.directives?.length)return '';
      return '<section class="spm-directions"><b>'+tr('Instructies','Instructions')+'</b>'+
        [...m.directives].reverse().map(d=>'<div class="spm-direction'+(d.delivered?' is-delivered':'')+'"><small>'+
          (d.delivered?tr('Afgeleverd','Delivered'):tr('Nog niet afgeleverd','Not delivered yet'))+' · '+
          (d.source?tr('Teambericht · ','Team message · '):'')+h(taskName(taskFor(d.task_id))||d.task_id)+(d.child_id?' → '+h(d.child_id):'')+' · '+h(time(d.created))+'</small>'+
          '<div>'+h(d.text)+'</div></div>').join('')+'</section>';
    }
    function limits(m){
      const count=m.tasks.filter(t=>t.team!=='Synthesis').length;
      const unlimited=tr('Onbeperkt','Unlimited');
      const depth=Number(m.max_depth??-1);
      const maximum=Number(m.max_tasks||0);
      const mode=approvalModes().find(([id])=>id===(m.approval_mode||'auto'));
      return '<div class="spm-limits"><span>'+tr('Taken','Tasks')+' · '+count+' / '+(maximum||unlimited)+'</span>'+
        '<span>'+tr('Delegatiediepte','Delegation depth')+' · '+(depth<0?unlimited:depth||tr('Uit','Off'))+'</span>'+
        '<span class="spm-mode" title="'+h(mode?.[2])+'">'+tr('Goedkeuring','Approval')+' · '+h(mode?.[1]||m.approval_mode)+'</span>'+
        '<span>'+(m.capabilities?tr('Extra tools aan','Extra tools on'):tr('Alleen lezen','Read only'))+'</span>'+
        (m.budget_cents||m.spent_cents?'<span class="spm-cost">'+tr('Interne reserveringen','Internal reservations')+' · '+
          h(money(m.spent_cents))+(m.budget_cents?' / '+h(money(m.budget_cents)):'')+'</span>':'')+'</div>';
    }
    function activity(m){
      if(!m.activity?.length)return '';
      return '<details class="spm-directions" data-part="activity"><summary>'+tr('Recente aanroepen','Recent calls')+' · '+m.activity.length+'</summary>'+
        m.activity.map(a=>'<div class="spm-call"><small>'+h(time(a.created))+' · '+h(taskName(taskFor(a.task_id))||a.task_id)+
          (a.child_id?' → '+h(a.child_id):'')+'</small><b>'+h(a.operation)+'</b>'+(a.cents?' · '+h(money(a.cents)):'')+'</div>').join('')+'</details>';
    }
    function board(m){
      const done=m.tasks.filter(task=>task.status==='done').length;
      const handoff=m.status==='completed'&&typeof window.SPSwarms?.handoffMission==='function'
        ?button('handoff',tr('Voorbereiden in chat','Prepare in chat'),'class="spm-primary"'):'';
      const actions=button('cancel',tr('Stoppen','Cancel'))+(m.status==='paused'?button('resume',tr('Hervatten','Resume')):
        m.status==='active'?button('pause',tr('Pauzeren','Pause')):'');
      const lanes=[
        [tr('Gepland','Planned'),['waiting','ready']],
        [tr('In uitvoering','In progress'),['running','joining']],
        [tr('Aandacht','Attention'),['blocked','cancelled']],
        [tr('Klaar','Done'),['done']]
      ];
      return '<div class="spm-summary"><div><b>'+h(m.goal)+'</b><small>'+h(status(m.status))+' · '+done+' / '+m.tasks.length+' '+tr('stappen klaar','steps complete')+
        ' · '+(m.parallelism?tr('max. ','max ')+Number(m.parallelism)+' '+tr('tegelijk','parallel'):tr('Automatisch volgens capaciteit','Automatic by capacity'))+'</small>'+
        '<small class="spm-capacity">'+tr('Beschikbare workers bepalen hoeveel taken tegelijk draaien. Extra werk wacht in de rij.','Available workers determine concurrency. Additional tasks wait in the queue.')+'</small>'+
        '<code class="spm-id">'+h(m.id)+'</code></div>'+
        (['completed','cancelled'].includes(m.status)?handoff:actions)+'</div>'+
        '<progress max="'+m.tasks.length+'" value="'+done+'" aria-label="'+tr('Voortgang','Progress')+'"></progress>'+
        limits(m)+approvals(m)+activity(m)+
        '<div class="spm-board">'+lanes.map(([title,states])=>{
          const tasks=m.tasks.filter(task=>states.includes(task.status));
          return '<section><div class="spm-lane">'+title+' <span>'+tasks.length+'</span></div>'+tasks.map(card).join('')+'</section>';
        }).join('')+'</div>'+directions(m);
    }
    function render(){
      $('.spm-deerflow').hidden=!engines.includes('deerflow');
      const m=detail;
      const changed=selected!==m?.id||$('.spm-live').dataset.id!==(m?.id||'');
      selected=m?.id||'';
      const picker=$('.spm-select');
      picker.hidden=!m;
      const choices=missions.map(x=>'<option value="'+h(x.id)+'">'+h(status(x.status))+' · '+h(x.goal.slice(0,90))+'</option>').join('');
      if(picker.dataset.signature!==choices){picker.innerHTML=choices;picker.dataset.signature=choices;}
      picker.value=selected;
      $('[data-act=new]').hidden=!m;
      $('[data-act=new]').textContent=$('.spm-editor').hidden?tr('+ Nieuwe missie','+ New mission'):tr('Sluit formulier','Close form');
      $('.spm-signal').textContent=online?tr('Online','Online'):tr('Uitvoerder offline','Worker offline');
      $('.spm-signal').classList.toggle('is-online',online);
      const live=$('.spm-live');
      $('[name=filter]').hidden=!m;
      if(changed){
        target=null;
        $('[name=direction]').value='';
        $('[name=filter]').value='';
      }
      const markup=m?board(m):'';
      if(changed||live._markup!==markup){
        const key=d=>JSON.stringify([d.closest('article')?.dataset.id||'',d.dataset.part]);
        const scroller=d=>d.querySelector('pre')||d;
        const open=new Map(changed?[]:all('.spm-live details[open]').map(d=>[key(d),scroller(d).scrollTop]));
        const scroll=changed?[]:all('.spm-live .spm-board section').map(l=>l.scrollTop);
        live.innerHTML=markup;
        live._markup=markup;
        live.dataset.id=selected;
        for(const d of all('.spm-live details')){
          if(open.has(key(d))){d.open=true;scroller(d).scrollTop=open.get(key(d));}
        }
        filterCards();
        all('.spm-board section').forEach((l,i)=>{l.scrollTop=scroll[i]||0;});
      }
      $('.spm-inbox').hidden=!m;
      if(changed){
        $('[name=message]').value='';
        $('[name=recipient]').innerHTML='';
        $('.spm-log').replaceChildren();
      }
      if(m){
        const log=$('.spm-log');
        const messages=(m.messages||[]).map(msg=>{
          const sender=msg.sender==='owner'?tr('Jij','You'):m.tasks.find(t=>t.id===msg.sender)?.team||msg.sender;
          return '<div><small>'+h(sender)+' → '+h(msg.team==='*'?tr('Alle teams','All teams'):msg.team)+' · '+h(time(msg.created))+'</small>'+h(msg.text)+'</div>';
        }).join('');
        if(changed||log._html!==messages){log.innerHTML=messages;log._html=messages;log.scrollTop=log.scrollHeight;}
        $('.spm-inbox form').hidden=closed(m)||m.status==='awaiting_approval';
        const teams=new Set(m.tasks.map(t=>t.team));
        const select=$('[name=recipient]');
        const recipients='<option value="*">'+tr('Alle teams','All teams')+'</option>'+
          [...teams].map(team=>'<option value="'+h(team)+'">'+h(team)+'</option>').join('');
        if(changed||select._options!==recipients){
          const previous=select.value;
          select.innerHTML=select._options=recipients;
          if(previous)select.value=previous;
        }
      }
      sync();
    }
    async function post(body){
      if(busy||view!==active)return;
      busy=true;revision++;sync();note(tr('Bezig…','Working…'));
      try{
        const {mission}=await api(endpoint,{method:'POST',retries:0,body:JSON.stringify(body),signal:view.controller.signal});
        if(view!==active)return;
        if(!mission?.id)throw Error();
        detail=mission;
        missions=[summary(mission),...missions.filter(x=>x.id!==mission.id)];
        if(body.action==='create'){
          pending=null;
          $('.spm-editor').hidden=true;
          $('.spm-editor').reset();
          $('.spm-rows').replaceChildren();
          addRow(tr('Onderzoek','Research'));addRow(tr('Controle','Review'));
        }
        if(body.action==='steer'&&$('[name=direction]').value.trim()===body.text){
          target=null;
          $('[name=direction]').value='';
        }
        if(body.action==='message'&&$('[name=message]').value.trim()===body.text)$('[name=message]').value='';
        note('');render();
      }catch(e){
        if(view===active&&[401,403].includes(e?.status)){leave();return;}
        if(view===active)note(tr('Actie niet bevestigd. Controleer de status voor je opnieuw probeert.','Action unconfirmed. Check the status before retrying.'));
      }finally{
        if(view===active){busy=false;sync();schedulePoll();}
      }
    }
    function create(e){
      e.preventDefault();
      const scheduling=e.submitter?.dataset.act==='schedule';
      if(busy||(!online&&!scheduling)||!engines.length)return;
      const goal=$('[name=goal]').value.trim();
      const tasks=all('.spm-worker').map(r=>({team:r.querySelector('[name=team]').value.trim(),goal:r.querySelector('textarea').value.trim(),engine:r.querySelector('select').value}));
      if(tasks.some(t=>!engines.includes(t.engine))){note(unavailable);return;}
      if(!goal||tasks.some(t=>!t.team||!t.goal||['synthesis','*'].includes(t.team.toLowerCase()))){
        note(tr('Vul het doel en alle taken in. Kies een eigen teamnaam.','Fill in the goal and all tasks. Choose a custom team name.'));return;
      }
      const limits={parallelism:0,max_depth:-1,max_tasks:0};
      for(const field of Object.keys(limits)){
        const input=$('[name='+field+']');
        if(!input.value)continue;
        if(!Number.isSafeInteger(input.valueAsNumber)||input.valueAsNumber<Number(input.min)){
          note(tr('Kies een geldig geheel getal of laat het veld leeg.','Choose a valid integer or leave the field blank.'));
          input.focus();
          return;
        }
        limits[field]=input.valueAsNumber;
      }
      const spec={
        goal,tasks,...limits,approval_mode:$('[name=approval_mode]:checked').value,
        capabilities:$('[name=capabilities]').checked,
        budget_cents:Math.round(Number($('[name=budget]').value)*100)
      };
      if(!budgetSupported&&spec.budget_cents)return;
      if(spec.approval_mode==='bypass'){
        const question=scheduling?
          tr('Inplannen met Bypass? Keur het plan bij elke geplande uitvoering eerst goed.','Schedule with Bypass? Each scheduled run requires plan approval before it starts.'):
          tr('Deze missie starten met Bypass?','Start this mission in Bypass mode?');
        if(!confirm(question+'\n\n'+tr('Toegestane acties kunnen zonder extra swarmbevestiging worden uitgevoerd. Verplichte controles blijven gelden.','Allowed actions may run without further swarm confirmation. Mandatory checks still apply.')))return;
      }
      if(scheduling){
        if(typeof window.SPSwarms?.scheduleMission==='function'){
          Promise.resolve().then(()=>window.SPSwarms.scheduleMission(spec)).catch(()=>{
            if(active===view)note(tr('Kan de planner niet openen.','Could not open the scheduler.'));
          });
        }
        return;
      }
      const payload={action:'create',...spec};
      const fingerprint=JSON.stringify(payload);
      if(pending?.fingerprint!==fingerprint)pending={fingerprint,key:uuid()};
      post({...payload,key:pending.key});
    }
    function message(e){
      e.preventDefault();
      const text=$('[name=message]').value.trim();
      if(text&&selected)post({action:'message',mission_id:selected,team:$('[name=recipient]').value,text});
    }
    root.addEventListener('click',e=>{
      const btn=e.target.closest('button[data-act]');
      if(!btn||busy)return;
      const action=btn.dataset.act;
      if(action==='new'){
        const editor=$('.spm-editor');
        editor.hidden=!editor.hidden;
        if(!editor.hidden)$('[name=goal]').focus();
        render();
      }else if(action==='add')addRow()?.querySelector('input').focus();
      else if(action==='remove'&&$('.spm-rows').childElementCount>1){btn.closest('.spm-worker').remove();updateRowCount();}
      else if(action==='drop-budget'){
        $('[name=budget]').value='';sync();
      }else if(action==='parent'){
        const id=taskFor(btn.closest('article').dataset.id)?.parent_id;
        $('[name=filter]').value='';filterCards();
        const parent=all('.spm-card').find(el=>el.dataset.id===id);
        parent?.focus();parent?.scrollIntoView({block:'nearest'});
      }else if(action==='dismiss'){
        target=null;$('[name=direction]').value='';sync();
      }else if(action==='target'){
        const task=taskFor(btn.closest('article').dataset.id);
        const child_id=btn.dataset.child;
        if(!canSteer(task,child_id))return;
        if(target&&(target.task_id!==task.id||target.child_id!==child_id)&&$('[name=direction]').value.trim()){
          if(!confirm(tr('Concept verwijderen en een andere agent kiezen?','Discard this draft and select a different agent?')))return;
          $('[name=direction]').value='';
        }
        target={task_id:task.id,child_id,label:taskName(task)+' · '+task.id+(child_id?' → '+child_id:'')};
        sync();$('[name=direction]').focus();
      }else if(['approve','deny'].includes(action)){
        const id=btn.closest('article').dataset.id;
        const request=detail?.approvals?.find(a=>a.id===id);
        if(closed(detail)||request?.status!=='pending')return;
        if(action==='approve'&&!confirm(requestLabel(request.name)+'\n'+approvalHint(detail,request)+'\n\n'+JSON.stringify(request.arguments,null,2)))return;
        post({action,mission_id:selected,approval_id:id});
      }
      else if(action==='handoff'&&detail?.status==='completed'){
        const mission=detail;
        Promise.resolve().then(()=>window.SPSwarms.handoffMission(mission)).catch(()=>{
          if(view===active&&detail?.id===mission.id)note(tr('Kan de chat niet voorbereiden.','Could not prepare the chat.'));
        });
      }
      else if(['retry','cancel','resume','pause'].includes(action)&&selected){
        if(action==='cancel'&&!confirm(tr('Deze missie stoppen?','Cancel this mission?')))return;
        post({action,mission_id:selected,task_id:btn.closest('article')?.dataset.id});
      }
    },{signal:view.controller.signal});
    function schedulePoll(){
      clearTimeout(view.timer);
      view.timer=setTimeout(refresh,detail?.tasks?.some(t=>t.status==="running")?1800:7000);
    }
    view.select=id=>id?refresh(id):undefined;
    async function refresh(requested){
      if(active!==view||busy)return;
      clearTimeout(view.timer);
      const seq=++revision;
      const id=requested||selected;
      if(requested){
        busy=true;
        if($('.spm-editor')){sync();note(tr('Missie laden…','Loading mission…'));}
      }
      try{
        if(!requested&&document.hidden)return;
        const url=id?endpoint+'?mission_id='+encodeURIComponent(id):endpoint;
        const data=await api(url,{cache:'no-store',signal:view.controller.signal});
        if(active!==view||seq!==revision)return;
        if(!data?.enabled){
          root.hidden=true;root.replaceChildren();missions=[];detail=null;pending=null;selected='';return;
        }
        if(requested&&data.detail?.id!==requested)throw Error('Mission unavailable');
        detail=data.detail||null;
        missions=data.missions||[];
        if(detail&&!missions.some(m=>m.id===detail.id))missions.unshift(summary(detail));
        online=!!data.online;
        budgetSupported=data.budget_supported===true;
        const changed=JSON.stringify(engines)!==JSON.stringify(data.engines);
        engines=data.engines||[];
        if(!$('.spm-editor'))mount();
        else if(changed){
          // Keep the intended engine across outages. A browser otherwise selects the first option.
          for(const el of all('[name=engine]')){
            const previous=el.value||el.dataset.intended;
            el.innerHTML=engineOptions(previous);
            if(previous&&!engines.includes(previous)){
              el.dataset.intended=previous;
              el.selectedIndex=-1;
            }else delete el.dataset.intended;
          }
          if(all('[name=engine][data-intended]').length)note(unavailable);
          else if($('.spm-note').textContent===unavailable)note('');
        }
        render();
        root.hidden=false;
        if(requested){
          note('');
          $('.spm-summary').scrollIntoView({block:'nearest'});
        }
      }catch(e){
        if(view===active&&seq===revision){
          if($('.spm-editor')&&![401,403].includes(e?.status)){
            if(requested){
              $('.spm-select').value=selected;
              note(tr('Kan de gekozen missie niet laden.','Could not load the selected mission.'));
              return;
            }
            online=false;
            $('.spm-signal').textContent=tr('Geen verbinding','Disconnected');
            $('.spm-signal').classList.remove('is-online');
            sync();
          }else{
            root.hidden=true;root.replaceChildren();missions=[];detail=null;selected='';pending=null;
          }
        }
      }finally{
        if(active===view&&seq===revision){
          busy=false;
          if(requested&&$('.spm-editor'))sync();
          schedulePoll();
        }
      }
    }
    return refresh();
  }
  return {load,leave,select:id=>active?.select(id)};
})();
