/* One projection for chat workers and scheduled swarms. */
window.SPSwarms = (() => {
  'use strict';
  let generation=0, timer, rows=[], selected='', filters={};
  const text=(nl,en)=>document.documentElement.lang.startsWith('nl')?nl:en;
  const labels=()=>({
    running:text('Actief','Running'), queued:text('Wachtrij','Queued'), completed:text('Agents klaar','Agents finished'),
    paused:text('Gepauzeerd','Paused'), failed:text('Mislukt','Failed'), cancelled:text('Gestopt','Cancelled'),
    stale:text('Geen recent signaal','No recent signal'),scheduled:text('Gepland','Scheduled'),
    blocked:text('Geblokkeerd','Blocked'),history:text('Historie','History'),mission:text('Missie','Mission'),board:'PlainBoard',opencode:'OpenCode',deerflow:'DeerFlow',waiting:text('Wacht op jou','Needs attention'),unknown:text('Onbekend','Unknown'),stopping:text('Stop aangevraagd','Stopping'),chat:'Chat',job:text('Geplande taak','Scheduled task')
  });
  const stamp=v=>v?new Date(typeof v==='number'?v*1000:v).toLocaleString(document.documentElement.lang||'en',{dateStyle:'short',timeStyle:'short'}):'—';
  const title=r=>r.title||text('Afgeschermde opdracht','Restricted task');
  const label=v=>esc(labels()[v]||v||'—');
  const empty=text('Niet ingedeeld','Unassigned');
  function toggleJob(on){
    _cronSelectedSkills=_cronSelectedSkills.filter(s=>s!=='swarm-start');
    if(on){
      _cronSelectedSkills=_cronSelectedSkills.filter(s=>s!=='swarm-mission');
      _cronSelectedSkills.push('swarm-start');
    }
    _renderCronSkillTags();
  }
  async function start(job){
    const goal=$('swGoal').value.trim();
    if(!goal){$('swGoal').focus();return;}
    if(job){
      if(!await switchPanel('tasks') || _currentPanel!=='tasks')return;
      openCronCreate();
      toggleJob(true);
      $('cronFormPrompt').value=text('Start een swarm met dit doel. ','Start a swarm with this goal. ')+goal;
    }else{
      if(!await switchPanel('chat') || _currentPanel!=='chat')return;
      const msg=$('msg');
      if(msg.value.trim()){
        showToast(text('Je concept is bewaard. Open Swarms na het afronden van je bericht.','Draft preserved. Finish your message before starting a swarm.'));
        return;
      }
      msg.value=text('Gebruik de skill swarm-start. Start een swarm met dit doel. ','Use the swarm-start skill. Start a swarm with this goal. ')+goal;
      msg.dispatchEvent(new Event('input',{bubbles:true}));
      msg.focus();
    }
  }
  let pending=null;
  async function deer(action,button,key){
    const seq=generation;
    const goal=$('swGoal').value.trim();
    if(action==='start'){
      if(!goal){$('swGoal').focus();return;}
      if(pending?.goal!==goal)pending={goal,key:crypto.randomUUID().replaceAll('-','')};
      key=pending.key;
    }
    if(action==='cancel'&&!confirm(text('Deze DeerFlow-uitvoering stoppen?','Stop this DeerFlow run?')))return;
    button.disabled=true;
    try{
      const data=await api('/api/swarms/deerflow',{method:'POST',body:JSON.stringify({action,key,goal:action==='start'?goal:undefined})});
      if(seq!==generation)return;
      if(action==='result'){
        if(selected===key)$('swResult').textContent=data.text;
        return;
      }
      if(action==='start'){pending=null;filters={};selected=key;}
      clearTimeout(timer);
      await refresh(++generation);
    }catch(e){if(seq===generation)showToast(text('DeerFlow kon de actie niet bevestigen','DeerFlow could not confirm the action'));}
    finally{button.disabled=false;}
  }
  let office=null,opened=false;
  function room(list){
    const groups=list.filter(r=>r.workers?.length);
    const btn=$('swOfficeBtn');
    btn.hidden=!groups.length;
    btn.setAttribute('aria-pressed',String(opened));
    $('swOffice').hidden=!opened||!groups.length;
    if($('swOffice').hidden){
      office?.close();office=null;return;
    }
    try{
      office ??= window.createSwarmOffice({text,labels,title,inspect(row,index){
        selected=row.key;render();
        $('swDetail').querySelectorAll('.swWorker')[index]?.focus();
      }});
      office.update(groups);
    }catch{
      office?.close();office=null;opened=false;
      $('swOffice').hidden=true;btn.setAttribute('aria-pressed','false');
      showToast(text('3D-weergave niet beschikbaar','3D view unavailable'));
    }
  }
  function render(){
    const fields={department:text('Alle afdelingen','All departments'),team:text('Alle teams','All teams'),source:text('Alle bronnen','All sources'),state:text('Alle statussen','All states')};
    const options=Object.entries(fields).map(([field,heading])=>{
      const choices=[...new Set(rows.filter(r=>field!=='team'||!filters.department||(r.department||empty)===filters.department).map(r=>r[field]||empty))].sort();
      if(!choices.includes(filters[field]))filters[field]='';
      return '<select class="om-select" aria-label="'+heading+'" data-filter="'+field+'"><option value="">'+heading+'</option>'+choices.map((v,i)=>'<option value="'+i+'" '+(filters[field]===v?'selected':'')+'>'+label(v)+'</option>').join('')+'</select>';
    }).join('');
    for(const node of [$('swFilters'),$('swInline')]){
      if(!node.contains(document.activeElement))node.innerHTML=options;
      node.querySelectorAll('select').forEach(el=>{
        el.onchange=()=>{
          const key=el.dataset.filter;
          const values=[...new Set(rows.filter(r=>key!=='team'||!filters.department||(r.department||empty)===filters.department).map(r=>r[key]||empty))].sort();
          filters[key]=values[Number.parseInt(el.value,10)]||'';
          if(key==='department')filters.team='';
          el.blur();render();
        };
      });
    }
    const query=$('swSearch').value.trim().toLowerCase();
    const list=rows.filter(r=>!query||[r.title,r.profile,r.team,...(r.workers||[]).flatMap(w=>[w.task,w.team,w.engine,w.bot_profile,w.profile,office?.name(r,w)])].join(' ').toLowerCase().includes(query)).filter(r=>Object.entries(filters).every(([k,v])=>!v||(r[k]||empty)===v));
    const pick=list.find(r=>r.key===selected)||list[0];
    selected=pick?.key||'';
    $('swCount').textContent=list.length+' '+text('groepen','groups')+' · '+list.filter(r=>r.state==='running').length+' '+text('actief','running');
    const markup=list.map((r,i)=>'<button data-row="'+i+'" aria-pressed="'+(pick===r)+'"><span class="swTag sw-'+r.state+'">'+label(r.state)+'</span><b>'+esc(title(r))+'</b><small>'+label(r.source)+' · '+esc(r.team||empty)+' · '+r.count+' agents</small><small>'+stamp(r.updated||r.next)+'</small></button>').join('');
    const listEl=$('swList');
    if(listEl.innerHTML!==markup)listEl.innerHTML=markup;
    listEl.querySelectorAll('button').forEach(el=>el.onclick=()=>{
      selected=list[Number(el.dataset.row)].key;render();
      if(matchMedia('(max-width:760px)').matches)$('swDetail').scrollIntoView({block:'nearest'});
    });
    const details=$('swDetail');
    room(list);
    if(!pick){
      details.textContent=text('Geen swarms in deze selectie. Begin met een doel of pas de filters aan.','No swarms in this selection. Enter a goal or change the filters.');
      return;
    }
    const previous=$('swResult')?.dataset.run===pick.key?$('swResult').textContent:'';
    details.innerHTML='<small>'+esc(pick.department||empty)+' / '+esc(pick.team||empty)+'</small><h3>'+esc(title(pick))+'</h3>'+
      (pick.history?'<small>'+text('Eerdere delegaties in deze chat','Earlier delegations in this chat')+'</small>':'')+
      (pick.source==='job'?'<p>'+text('Volgende start','Next start')+' · '+stamp(pick.next)+'<br>'+text('Laatste jobstatus','Last job status')+' · '+label(pick.last)+'</p>':'')+
      (pick.workers||[]).map((w,i)=>'<div class="swWorker" tabindex="-1"><span class="swTag sw-'+w.status+'">'+label(w.status)+'</span><b>'+esc(w.task||'Agent '+(i+1))+'</b><small>'+esc(w.tool||(pick.source==='chat'||pick.source==='job'?'Hermes':labels()[pick.source]))+(w.calls==null?'':' · '+Number(w.calls)+' tools')+' · '+stamp(w.updated)+'</small></div>').join('')+
      (pick.session?'<button id="swOpen">'+text('Open bronchat','Open source chat')+' →</button>':'');
    if(pick.source==='mission' && pick.mission_id && window.SPMissions){
      const button=document.createElement('button');
      button.textContent=text('Open missiebord','Open mission board')+' →';
      button.onclick=()=>window.SPMissions.select(pick.mission_id);
      details.prepend(button);
    }
    if(pick.source==='deerflow'){
      const action=pick.state==='completed'?'result':'cancel';
      if(!['failed','cancelled','stopping'].includes(pick.state)){
        const button=document.createElement('button');
        button.textContent=action==='result'?text('Bekijk resultaat','View result'):text('Stoppen','Stop');
        button.onclick=()=>deer(action,button,pick.key);
        const box=document.createElement('div');
        box.id='swResult';box.dataset.run=pick.key;box.textContent=previous;
        details.append(button,box);
      }
    }
    if($('swOpen'))$('swOpen').onclick=async()=>{if(await switchPanel('chat')&&_currentPanel==='chat')await loadSession(pick.session);};
  }
  async function refresh(seq){
    if(seq!==generation)return;
    try{
      const data=await api('/api/swarms',{cache:'no-store'});
      if(seq!==generation)return;
      $('swDeer').hidden=!data.deerflow;
      rows=data.rows;
      $('swTime').textContent=data.unavailable.length?text('Onbereikbaar · ','Unavailable · ')+data.unavailable.join(', '):new Date().toLocaleTimeString();
      render();
    }catch(e){
      if(seq===generation){
        rows=[];render();
        $('swTime').textContent=text('Gegevens niet beschikbaar','Data unavailable');
      }
    }finally{
      if(seq===generation)timer=setTimeout(()=>refresh(seq),12000);
    }
  }
  // Keep the draft in a detached node. No inactive panel in the flex layout,
  // even when an older base stylesheet or a skin shows every .main-view.
  let panel=null;
  function leave(){
    window.SPMissions?.leave();
    panel?.remove();
    office?.close();office=null;opened=false;
    if(panel)panel.querySelector('#swOffice').hidden=true;
    clearTimeout(timer);generation++;rows=[];filters={};selected='';
    $('swFilters')?.replaceChildren();
    for(const id of ['swList','swDetail','swCount','swInline','swTime'])panel?.querySelector('#'+id)?.replaceChildren();
    if(panel)panel.querySelector('#swSearch').value='';
  }
  function load(){
    leave();
    const main=document.querySelector('main.main.showing-swarms');
    if(!main)return;
    panel ??= $('mainSwarms') || $('swarmViewTemplate').content.firstElementChild.cloneNode(true);
    main.appendChild(panel);
    if(!$('swGoal')){
      $('swHome').innerHTML='<div id="swInline"></div><div id="swTools"><h3 id="swCount"></h3><input id="swSearch" type="search" aria-label="Filter" placeholder="'+text('Zoek opdracht of agent','Search tasks or agents')+'"><button id="swOfficeBtn" hidden>3D Office</button></div><div id="swOffice" hidden><div id="swOfficeRoom" class="vw-office"></div><div id="swRoster"></div></div><div class="swLaunch"><b>'+text('Wat wil je bereiken?','What is your goal?')+'</b><textarea id="swGoal" rows="2" aria-label="Swarm" placeholder="'+text('Bijvoorbeeld een marktvergelijking met broncontrole','For example a market comparison with source checks')+'"></textarea><div><button id="swStart">'+text('Voorbereiden in chat','Prepare in chat')+' →</button> <button id="swPlan">'+text('Inplannen','Schedule')+'</button> <button id="swDeer" hidden>DeerFlow →</button></div></div><div id="swMissions"></div><div class="swGrid"><div id="swList"></div><div id="swDetail"></div></div>';
      $('swSearch').oninput=render;
      $('swOfficeBtn').onclick=async()=>{
        const seq=generation;
        try{
          if(!window.SwarmOffice)await import('./easelbot/office.js');
          if(seq===generation){
            opened=!opened;render();
            if(opened)$('swTools').scrollIntoView({block:'start'});
          }
        }catch(e){opened=false;showToast(text('3D-weergave niet beschikbaar','3D view unavailable'));}
      };
      $('swStart').onclick=()=>start(false);
      $('swPlan').onclick=()=>start(true);
      $('swDeer').onclick=()=>deer('start',$('swDeer'));
    }
    window.SPMissions?.load($('swMissions'));
    $('swDeer').hidden=true;
    $('swTime').textContent=text('Laden…','Loading…');
    refresh(generation);
  }
  async function scheduleMission({goal,tasks,parallelism,max_depth,max_tasks,budget_cents,capabilities,approval_mode}){
    if(!await switchPanel('tasks') || _currentPanel!=='tasks')return;
    openCronCreate();
    _cronSelectedSkills=['swarm-mission'];
    _renderCronSkillTags();
    $('cronFormPrompt').value=text(
      'Start bij elke geplande uitvoering één achtergrondmissie via swarm_mission met deze specificatie. ',
      'Start one background mission per scheduled run via swarm_mission with this specification. '
    )+JSON.stringify({goal,tasks,parallelism,max_depth,max_tasks,budget_cents,capabilities,approval_mode});
  }
  async function handoffMission(mission){
    if(!/^[a-f0-9]{32}$/.test(mission?.id))return;
    if(!await switchPanel('chat') || _currentPanel!=='chat')return;
    const msg=$('msg');
    if(msg.value.trim()){
      showToast(text('Je concept is bewaard. Rond dit eerst af.','Draft preserved. Finish your current message first.'));
      return;
    }
    msg.value=text(
      'Bekijk in mijn privéchat via swarm_mission de uitkomst van missie ',
      'In my private chat, use swarm_mission to review the result of mission '
    )+mission.id+text(
      '. Controleer de bronnen en stel vervolgstappen voor. Vraag toestemming voor wijzigingen of verzending.',
      '. Check sources and propose follow-up steps. Ask before making changes or sending anything.'
    );
    msg.dispatchEvent(new Event('input',{bubbles:true}));
    msg.focus();
  }
  return {load,leave,toggleJob,scheduleMission,handoffMission};
})();
