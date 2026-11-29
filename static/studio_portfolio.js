/* Live use-case roadmap. Every render reads the viewer's current Studio projection. */
(function(){
  'use strict';
  const copy = {
    cases:['Use cases','Use cases'], matrix:['Alle matrixopties','All matrix options'], projection:['Tijdlijn','Timeline'],
    alternatives:['Ook de alternatieven uit iedere quickscan staan hier op impact en moeite. Hun weken zijn indicatief.','This view also schedules the alternatives from each quickscan by impact and effort. Their weeks are indicative.'],
    options:['items','items'], source_case:['Quickscan','Quickscan'], prepare_option:['Uitwerken als eigen use case','Prepare as a separate case'],
    share_individual:['Deze quickscan gaat over jouw eigen werk.','This quickscan covers your own work.'],
    share_team:['Teamleden kunnen de quickscan bekijken en aanvullen.','Team members can read and contribute to this quickscan.'],
    share_department:['Afdelingsleden kunnen de quickscan bekijken en aanvullen.','Department members can read and contribute to this quickscan.'],
    ask_individual:['Welk terugkerend werk kost jou tijd? Neem me mee in de laatste keer dat je dit deed.','Which recurring task takes up your time? Walk me through the last time you did it.'],
    ask_team:['Waar loopt jullie team telkens tegenaan? Neem me mee in een concreet voorbeeld.','Where does your team repeatedly get stuck? Walk me through a recent example.'],
    ask_department:['Bij welke overdracht tussen teams loopt het werk vast? Wat gebeurde er de laatste keer?','Which handover between teams slows work down? What happened the last time?'],
    roadmap:['Use-case roadmap','Use case roadmap'], individual:['Individueel','Individual'], person:['Persoon','Person'],
    department:['Afdeling','Department'], team:['Team','Team'], org:['Organisatie','Organisation'],
    audience:['Voor wie is de quickscan?','Who is this quickscan for?'], title:['Use case','Use case'],
    untitled:['Nieuwe quickscan','New quickscan'], stream:['Workstream','Workstream'], owner:['Verantwoordelijke','Responsible person'],
    scope:['Roadmap bekijken per','View roadmap by'], all:['Iedereen','Everyone'], start:['Startweek','Start week'],
    weeks:['weken','weeks'], duration:['Duur in weken','Duration in weeks'], save:['Planning opslaan','Save schedule'], close:['Sluiten','Close'],
    impact:['Impact','Impact'], effort:['Moeite','Effort'], scoring:['Nog te scoren','Awaiting assessment'],
    target:['Beoogd resultaat','Expected outcome'], question:['Te bepalen in de quickscan','To establish during the quickscan'],
    measure:['Succesmaatstaf','Success measure'], reason:['Knelpunt','Bottleneck'], next:['Kleinste experiment','Smallest experiment'],
    accepted:['Gekozen oplossing','Selected solution'], suggested:['Voorstel uit de matrix','Proposed from the matrix'],
    setup:['Planning aanpassen','Edit planning'], edit:['Open use case','Open use case'], pilot:['Pilotcriteria','Pilot criteria'],
    action:['Bouwplan met Super Agent','Prepare with Super Agent'], review:['Bouwplan bekijken','Review build plan'],
    none:['Nog geen use cases in deze weergave.','No use cases in this view yet.'], work:['Persoonlijk werk','Individual work'],
    today:['Deze week','This week'], earlier:['Vorige 12 weken','Previous 12 weeks'], later:['Volgende 12 weken','Next 12 weeks'],
    intro:['De matrix bepaalt de voorgestelde volgorde. Gestreepte balken zijn voorstellen, volle balken hebben een vaste startweek.',
           'Matrix scores set the proposed order. Dashed bars are proposals. Solid bars have a fixed start week.'],
    loading:['Roadmap ophalen…','Loading roadmap…'], retry:['Opnieuw laden','Reload'], automatic:['Automatisch','Automatic'],
    phase:['Fase','Phase'], discover:['Quickscan','Quickscan'], design:['Proces-deepdive','Process deep dive'], playbook:['Automationplan','Automation plan'], build:['Bouwen','Build'], measure_phase:['Meten','Measure'],
    num:['use cases','use cases'], group:['Gegroepeerd per workstream','Grouped by workstream'], planning:['Planning','Schedule'],
    self:['Mijn quickscan','My quickscan'], source:['Berekend uit impact en moeite','Estimated from impact and effort'],
    noTeam:['Zonder team','Unassigned team'], noDept:['Zonder afdeling','Unassigned department'], wait:['Bezig met opslaan…','Saving…'],
    autoHint:['Laat de startweek leeg voor matrixplanning.','Leave the start week empty for matrix scheduling.'],
    scopeChanged:['Deze use case is gewijzigd. Open het actuele ontwerp.','This use case changed. Open the current design.']
  };
  const t=k=>copy[k]?.[document.documentElement.lang?.startsWith('en') ? 1 : 0] || k;
  const h=v=>esc(String(v ?? ''));
  const person=v=>window.SPScope?.personName(v) || v;
  const name=r=>r.title || t('untitled');
  const stream=r=>r.workstream || r.team_name || r.department_name || t('work');
  function scanPicker(groups,selected='individual'){
    const opts=kind=>Object.entries(groups?.[kind] || {}).sort((a,b)=>a[1].localeCompare(b[1])).map(([k,n])=>{
      const value=kind+'|'+k;return `<option value="${h(value)}" ${value===selected?'selected':''}>${h(n)}</option>`;
    }).join('');
    return `<label class="ucp-field">${h(t('audience'))}<select class="om-select" data-st-audience>
      <option value="individual">${h(t('self'))}</option>${['team','department'].map(kind=>{const options=opts(kind);return options?`<optgroup label="${h(t(kind))}">${options}</optgroup>`:'';}).join('')}</select><small data-scope-hint>${h(t('share_'+scanPayload(selected).scan_scope))}</small></label>`;
  }
  function scanPayload(value){
    const [kind,key]=String(value || 'individual').split('|');
    return kind==='team' || kind==='department' ? {scan_scope:kind,[kind]:key} : {scan_scope:'individual'};
  }
  function opening(doc){return t('ask_'+(doc.scan_scope || (doc.team?'team':'individual')));}
  function updateHint(el){
    const hint=el.parentElement.querySelector('[data-scope-hint]');
    if(hint)hint.textContent=t('share_'+scanPayload(el.value).scan_scope);
  }
  let view='org',subject='',offset=0,matrix=false;
  function detail(host,r,trigger,reload){
    const dialog=document.createElement('dialog');
    dialog.className='ucp-dialog';dialog.setAttribute('aria-labelledby','ucp-detail-title');
    const fact=(k,v)=>v?`<div><dt>${h(t(k))}</dt><dd>${h(v)}</dd></div>`:'';
    const phase=t(r.uc_phase==='measure'?'measure_phase':r.uc_phase);
    const dates=r.plan ? r.plan.start+' · '+r.plan.weeks+' '+t('weeks') : t('scoring');
    dialog.innerHTML=`<header><div><span class="st-node-kind">${h(stream(r))}</span><h2 id="ucp-detail-title">${h(name(r))}</h2></div><button type="button" class="sm-btn" data-close aria-label="${h(t('close'))}">×</button></header>
      <div class="ucp-detail-body"><h3>${h(t('target'))}</h3><p>${h(r.outcome||t('question'))}</p><dl>
      ${fact('source_case',r.source_title)}${fact('measure',[r.kpi,r.target].filter(Boolean).join(' · '))}${fact('reason',r.pain)}${fact(r.chosen?'accepted':'suggested',r.solution)}
      ${r.how?`<div><dd>${h(r.how)}</dd></div>`:''}${fact('next',r.experiment)}
      ${fact('owner',person(r.assignee))}${fact('phase',phase)}${fact('planning',dates)}
      ${r.impact!=null?fact('impact',r.impact+'/5 · '+t('effort')+' '+r.effort+'/5'):''}</dl>
      ${r.criteria.length?`<h3>${h(t('pilot'))}</h3><ul>${r.criteria.map(x=>'<li>'+h(x)+'</li>').join('')}</ul>`:''}
      ${r.editable&&!r.alternative?`<details><summary>${h(t('setup'))}</summary><form>
      <label>${h(t('stream'))}<input name="workstream" maxlength="100" value="${h(r.workstream)}" placeholder="${h(stream(r))}"></label>
      <label>${h(t('owner'))}<input type="email" name="assignee" value="${h(r.assignee)}"></label>
      <label>${h(t('start'))}<input type="date" name="start" value="${h(r.start||'')}"></label>
      <label>${h(t('duration'))}<input type="number" min="1" max="52" name="weeks" value="${h(r.weeks||'')}" placeholder="${h(r.plan?.weeks||'')}"></label>
      <small>${h(t('autoHint'))}</small><button class="sm-btn" type="submit">${h(t('save'))}</button><span role="status"></span></form></details>`:''}</div>
      <footer><span role="status" data-result></span><button type="button" class="sm-btn" data-open>${h(t('edit'))}</button>
      ${r.editable&&r.solution_id?`<button type="button" class="sm-btn primary" data-agent>${h(t(r.alternative?'prepare_option':r.has_plan?'review':'action'))}</button>`:''}</footer>`;
    host.append(dialog);dialog.showModal();
    dialog.addEventListener('close',()=>{dialog.remove();if(trigger.isConnected)trigger.focus({preventScroll:true});},{once:true});
    dialog.querySelector('[data-close]').onclick=()=>dialog.close();
    dialog.querySelector('[data-open]').onclick=()=>{dialog.close();void SPStudio.openUseCase(r.source_case || r.id);};
    const agent=dialog.querySelector('[data-agent]');
    if(agent)agent.onclick=async()=>{
      agent.disabled=true;
      try {
        const target=r.alternative ? await api('/api/studio/usecase',{method:'POST',retries:0,
          body:JSON.stringify({from_matrix:r.source_case,solution_id:r.solution_id,revision:r.revision})}) : r;
        if(!dialog.open)return;
        dialog.close();await SPStudio.prepare(target.id,r.solution_id,target.updated_at || target.revision);
      }catch(e){dialog.querySelector('[data-result]').textContent=e.message;agent.disabled=false;}
    };
    const form=dialog.querySelector('form');
    if(form)form.onsubmit=async e=>{
      e.preventDefault();const button=form.querySelector('button'),status=form.querySelector('[role=status]');button.disabled=true;status.textContent=t('wait');
      try {await api('/api/studio/usecase',{method:'POST',retries:0,body:JSON.stringify({id:r.id,revision:r.revision,roadmap_settings:Object.fromEntries(new FormData(form))})});
        dialog.close();await reload();
      } catch(err){status.textContent=err.message;button.disabled=false;}
    };
  }
  async function render(container){
    const host=document.createElement('section');host.className='ucp';container.replaceChildren(host);
    host.innerHTML=`<p role="status">${h(t('loading'))}</p>`;
    let rows;
    try{rows=(await api('/api/studio/usecases?view=roadmap'+(matrix?'&matrix=all':''),{fresh:true})).items;}
    catch(e){if(host.isConnected){host.textContent=e.message;const retry=document.createElement('button');retry.className='sm-btn';retry.textContent=t('retry');retry.onclick=()=>render(container);host.append(retry);}return;}
    if(!host.isConnected)return;
    function paint(){
      const field={team:'team',department:'department',person:'assignee'}[view];
      const choices=new Map();if(field)for(const r of rows){
        const k=r[field]||'';choices.set(k,view==='person'?person(k):r[field+'_name']||t(view==='team'?'noTeam':'noDept'));
      }
      if(field&&!choices.has(subject)){const me=window.__GOV_ME__?.email;subject=view==='person'&&choices.has(me)?me:(choices.keys().next().value||'');}
      const list=field?rows.filter(r=>(r[field]||'')===subject):rows;
      const groups=new Map();for(const r of list){const k=stream(r);if(!groups.has(k))groups.set(k,[]);groups.get(k).push(r);}
      const gantt=window.SPRoadmap, ax=gantt.windowAxis(offset);
      host.innerHTML=`<div class="ucp-head"><p>${h(t(matrix?'alternatives':'intro'))}</p><div class="ucp-controls">
        <div class="om-seg" role="group" aria-label="${h(t('scope'))}">${['person','team','department','org'].map(k=>`<button type="button" data-ucp-view="${k}" aria-pressed="${view===k}">${h(t(k))}</button>`).join('')}</div>
        ${field&&choices.size?`<select data-ucp-filter aria-label="${h(t(view))}" class="om-select">${[...choices].sort((a,b)=>a[1].localeCompare(b[1])).map(([k,v])=>`<option value="${h(k)}" ${subject===k?'selected':''}>${h(v)}</option>`).join('')}</select>`:''}</div></div>
        <div class="ucp-axis"><div class="ucp-mode" role="group" aria-label="${h(t('projection'))}">${['cases','matrix'].map(k=>`<button type="button" data-ucp-mode="${k}" aria-pressed="${matrix===(k==='matrix')}">${h(t(k))}</button>`).join('')}<small>${list.length} ${h(t(matrix?'options':'num'))}</small></div><div><button type="button" class="sm-btn" data-shift="-12" aria-label="${h(t('earlier'))}">‹</button>
        <button type="button" class="sm-btn" data-shift="0">${h(t('today'))}</button><button type="button" class="sm-btn" data-shift="12" aria-label="${h(t('later'))}">›</button></div></div>
        ${!list.length?`<p class="om-empty">${h(t('none'))}</p>`:`<div class="rm rm-scroll" tabindex="0" aria-label="${h(t('group'))}"><div class="rm-chart" style="--rm-n:${ax.n}">${gantt.headHtml(ax)}
        ${[...groups.entries()].map(([k,items])=>`<section class="rm-group"><div class="rm-row rm-group-head"><div class="rm-left"><strong>${h(k)}</strong> <span class="om-side-count">${items.length}</span></div><div class="rm-track"></div></div>
        ${items.map(r=>`<div class="rm-row rm-item" data-ucp-row="${h(r.id)}"><div class="rm-left"><button type="button" class="rm-title" data-rm-edit="${h(r.id)}">${h(name(r))}</button>
        <span class="rm-sub">${h(person(r.assignee))}${r.impact!=null?' · '+h(t('impact'))+' '+r.impact+' / '+h(t('effort'))+' '+r.effort:''}</span></div>
        <div class="rm-track">${r.plan?gantt.barHtml(r,ax,false):`<button class="ucp-unscored" data-rm-edit="${h(r.id)}">${h(t('scoring'))}</button>`}</div></div>`).join('')}</section>`).join('')}</div></div>`}`;
    }
    paint();
    host.onchange=e=>{if(e.target.matches('[data-ucp-filter]')){subject=e.target.value;paint();host.querySelector('[data-ucp-filter]')?.focus();}};
    host.onclick=e=>{
      if(e.target.closest('dialog'))return;
      const b=e.target.closest('button');if(!b)return;
      if(b.dataset.ucpMode){matrix=b.dataset.ucpMode==='matrix';void render(container);return;}
      if(b.dataset.ucpView){view=b.dataset.ucpView;subject='';paint();host.querySelector('[data-ucp-view="'+view+'"]').focus();}
      else if(b.hasAttribute('data-shift')){const shift=Number(b.dataset.shift);offset=shift?offset+shift:0;paint();host.querySelector('[data-shift="'+shift+'"]').focus();}
      else if(b.dataset.rmEdit){const row=rows.find(r=>r.id===b.dataset.rmEdit);if(row)detail(host,row,b,()=>render(container));}
    };
  }
  window.SPPortfolio={render,scanPicker,scanPayload,opening,updateHint,t};
})();
