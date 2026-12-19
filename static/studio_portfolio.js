/* Live use-case roadmap. Every render reads the viewer's current Studio projection. */
(function(){
  'use strict';
  const copy = {
    cases:['Use cases','Use cases'], matrix:['Alle matrixopties','All matrix options'], projection:['Tijdlijn','Timeline'],
    alternatives:['Ook de alternatieven uit iedere quickscan staan hier op impact en moeite. Je kunt hun startweek vastzetten.','This view also schedules the alternatives from each quickscan by impact and effort. You can pin their start weeks.'],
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
    today:['Deze week','This week'], earlier:['Vorige periode','Previous period'], later:['Volgende periode','Next period'],
    mine:['Ik','Me'], window:['Tijdvenster','Time window'], saved:['Startweek opgeslagen','Start week saved'],
    moveHint:['Sleep een balk naar een andere week. Met het toetsenbord gebruik je ← en →, Enter om op te slaan en Esc om te annuleren.',
              'Drag a bar to another week. On a keyboard, use ← and →, Enter to save and Esc to cancel.'],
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
  let view='auto',subject='',offset=0,span=12,matrix=false;
  function scheduleBody(row,settings){
    return row.alternative
      ? {id:row.source_case, revision:row.revision, option_schedule:{id:row.id,start:settings.start}}
      : {id:row.id, revision:row.revision, roadmap_settings:settings};
  }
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
      ${r.editable?`<details><summary>${h(t('setup'))}</summary><form>
      ${!r.alternative?`<label>${h(t('stream'))}<input name="workstream" maxlength="100" value="${h(r.workstream)}" placeholder="${h(stream(r))}"></label>
      <label>${h(t('owner'))}<input type="email" name="assignee" value="${h(r.assignee)}"></label>`:''}
      <label>${h(t('start'))}<input type="date" name="start" value="${h(r.start||'')}"></label>
      ${!r.alternative?`<label>${h(t('duration'))}<input type="number" min="1" max="52" name="weeks" value="${h(r.weeks||'')}" placeholder="${h(r.plan?.weeks||'')}"></label>`:''}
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
      try {await api('/api/studio/usecase',{method:'POST',retries:0,body:JSON.stringify(scheduleBody(r,Object.fromEntries(new FormData(form))))});
        dialog.close();await reload();
      } catch(err){status.textContent=err.message;button.disabled=false;}
    };
  }
  // A click opens the case. Only a horizontal gesture or the arrow keys starts a move.
  function bindMoves(host,rows,getAxis,save){
    const cal=window.SPRoadmap;
    let move=null, suppressClick=null, frame=0;
    function begin(bar,pointer){
      const row=rows.find(r=>r.id===bar.dataset.rmEdit);
      const track=bar.parentElement, scroll=bar.closest('.rm-scroll');
      const axis=getAxis();
      return {bar,row,track,scroll,axis,pointer,delta:0,active:false,
        origin:cal.weeksBetween(axis.first,cal.day(row.plan.start)),
        column:bar.style.gridColumn, caption:bar.firstElementChild.textContent};
    }
    function preview(delta){
      const m=move, width=m.row.plan.weeks;
      m.delta=Math.max(1-width-m.origin,Math.min(m.axis.n-1-m.origin,delta));
      const from=Math.max(0,m.origin+m.delta), end=Math.min(m.axis.n,m.origin+m.delta+width);
      m.date=cal.addWeeks(cal.day(m.row.plan.start),m.delta);
      m.bar.style.gridColumn=(from+1)+' / span '+(end-from);
      m.bar.classList.add('ucp-moving');
      m.bar.firstElementChild.textContent=cal.short(m.date);
      host.querySelector('[data-ucp-status]').textContent=t('start')+' · '+cal.short(m.date)+' '+m.date.getUTCFullYear();
    }
    function finish(commit){
      if(!move)return;
      const m=move;move=null;cancelAnimationFrame(frame);
      if(m.pointer!=null && m.bar.hasPointerCapture(m.pointer))m.bar.releasePointerCapture(m.pointer);
      m.bar.classList.remove('ucp-moving');m.bar.style.gridColumn=m.column;
      m.bar.firstElementChild.textContent=m.caption;
      host.querySelector('[data-ucp-status]').textContent='';
      if(commit && m.delta)void save(m.row,cal.iso(m.date));
    }
    function pointerWeek(){
      const m=move;
      const relative=m.x-m.track.getBoundingClientRect().left;
      return Math.round((relative-m.grab)/(m.track.getBoundingClientRect().width/m.axis.n));
    }
    function edgeScroll(){
      if(!move?.active || !host.isConnected || !move.bar.isConnected)return;
      const m=move, box=m.scroll.getBoundingClientRect();
      const left=Math.max(box.left,m.track.previousElementSibling.getBoundingClientRect().right);
      const step=m.x>box.right-24?8:m.x<left+18?-8:0;
      if(!step)return;
      const before=m.scroll.scrollLeft;m.scroll.scrollLeft+=step;
      if(m.scroll.scrollLeft===before)return;
      preview(pointerWeek());frame=requestAnimationFrame(edgeScroll);
    }
    host.onpointerdown=e=>{
      suppressClick=null;
      const bar=e.target.closest('[data-ucp-move]');
      if(!bar || !e.isPrimary || e.button!==0 || host.inert)return;
      finish(false);move=begin(bar,e.pointerId);
      move.x=move.startX=e.clientX;move.startY=e.clientY;
      move.grab=move.x-move.track.getBoundingClientRect().left;
      bar.setPointerCapture(e.pointerId);
    };
    host.onpointermove=e=>{
      if(!move || move.pointer!==e.pointerId)return;
      move.x=e.clientX;
      if(!move.active){
        const dx=Math.abs(e.clientX-move.startX),dy=Math.abs(e.clientY-move.startY);
        if(dy>6 && dy>dx){finish(false);return;}
        if(dx<6)return;
        move.active=true;
      }
      preview(pointerWeek());cancelAnimationFrame(frame);edgeScroll();
    };
    host.onpointerup=e=>{
      if(!move || e.pointerId!==move.pointer)return;
      if(move.active){suppressClick=move.bar;move.x=e.clientX;preview(pointerWeek());}
      finish(move.active);
    };
    host.onlostpointercapture=host.onpointercancel=e=>{
      if(move && move.pointer===e.pointerId)finish(false);
    };
    host.addEventListener('click',e=>{
      if(suppressClick && e.target.closest('button')===suppressClick){
        e.preventDefault();e.stopImmediatePropagation();
      }
      suppressClick=null;
    },true);
    host.onkeydown=e=>{
      const bar=e.target.closest('[data-ucp-move]');
      if(!bar || host.inert)return;
      if(e.key==='Escape' && move){e.preventDefault();if(move.pointer!=null)suppressClick=move.bar;finish(false);return;}
      if(move?.pointer!=null)return;
      if(e.key==='Enter' && move){e.preventDefault();finish(true);return;}
      if(!['ArrowRight','ArrowLeft'].includes(e.key))return;
      e.preventDefault();move=move || begin(bar,null);move.active=true;
      preview(move.delta+(e.key==='ArrowRight'?1:-1));
    };
    host.onfocusout=e=>{if(move?.pointer===null && e.target===move.bar)finish(false);};
  }
  async function render(container,restore={}){
    const host=document.createElement('section');host.className='ucp';
    // Keep the scroll anchor while refreshing a long portfolio after a drop.
    const previous=container.querySelector(':scope > .ucp');
    if(previous)host.style.minHeight=previous.offsetHeight+'px';
    container.replaceChildren(host);
    host.innerHTML=`<p role="status">${h(t('loading'))}</p>`;
    const query=new URLSearchParams({view:'roadmap',level:view});
    if(subject)query.set('target',subject);
    if(matrix)query.set('matrix','all');
    let projection;
    try{projection=await api('/api/studio/usecases?'+query,{fresh:true});}
    catch(e){
      if(!host.isConnected)return;
      if(e.status===403 && view!=='auto'){view='auto';subject='';return render(container);}
      host.style.minHeight='';host.textContent=e.message;const retry=document.createElement('button');retry.className='sm-btn';
      retry.textContent=t('retry');retry.onclick=()=>render(container);host.append(retry);return;
    }
    if(!host.isConnected || !projection)return;
    const {items:rows,levels,me}=projection;
    view=projection.level;subject=projection.target;
    const currentAxis=()=>window.SPRoadmap.windowAxis(offset,span);
    function paint(){
      const choices=Object.entries(levels[view]).map(([k,v])=>[k,
        view==='person'?(k===me?t('mine')+' · ':'')+person(k):v]);
      const groups=new Map();for(const r of rows){const k=stream(r);if(!groups.has(k))groups.set(k,[]);groups.get(k).push(r);}
      const gantt=window.SPRoadmap, ax=currentAxis();
      host.innerHTML=`<div class="ucp-head"><p>${h(t(matrix?'alternatives':'intro'))}</p><div class="ucp-controls">
        <div class="om-seg" role="group" aria-label="${h(t('scope'))}">${Object.keys(levels).map(k=>`<button type="button" data-ucp-view="${k}" aria-pressed="${view===k}">${h(t(k))}</button>`).join('')}</div>
        ${choices.length?`<select data-ucp-filter aria-label="${h(t(view))}" class="om-select">${[...choices].sort((a,b)=>a[1].localeCompare(b[1])).map(([k,v])=>`<option value="${h(k)}" ${subject===k?'selected':''}>${h(v)}</option>`).join('')}</select>`:''}</div></div>
        <div class="ucp-axis"><div class="ucp-mode" role="group" aria-label="${h(t('projection'))}">${['cases','matrix'].map(k=>`<button type="button" data-ucp-mode="${k}" aria-pressed="${matrix===(k==='matrix')}">${h(t(k))}</button>`).join('')}<small>${rows.length} ${h(t(matrix?'options':'num'))}</small></div><div><select class="om-select" data-ucp-span aria-label="${h(t('window'))}">${[6,12,26].map(n=>`<option value="${n}" ${span===n?'selected':''}>${n} ${h(t('weeks'))}</option>`).join('')}</select><button type="button" class="sm-btn" data-shift="${-span}" aria-label="${h(t('earlier'))}">‹</button>
        <button type="button" class="sm-btn" data-shift="0">${h(t('today'))}</button><button type="button" class="sm-btn" data-shift="${span}" aria-label="${h(t('later'))}">›</button></div></div>
        <div class="ucp-move-guide"><small id="ucp-move-hint">${rows.some(r=>r.plan&&r.editable)?h(t('moveHint')):''}</small><output data-ucp-status role="status"></output></div>
        ${!rows.length?`<p class="om-empty">${h(t('none'))}</p>`:`<div class="rm rm-scroll" tabindex="0" aria-label="${h(t('group'))}"><div class="rm-chart" style="--rm-n:${ax.n}">${gantt.headHtml(ax)}
        ${[...groups.entries()].map(([k,items])=>`<section class="rm-group"><div class="rm-row rm-group-head"><div class="rm-left"><strong>${h(k)}</strong> <span class="om-side-count">${items.length}</span></div><div class="rm-track"></div></div>
        ${items.map(r=>`<div class="rm-row rm-item" data-ucp-row="${h(r.id)}"><div class="rm-left"><button type="button" class="rm-title" data-rm-edit="${h(r.id)}">${h(name(r))}</button>
        <span class="rm-sub">${h(person(r.assignee))}${r.impact!=null?' · '+h(t('impact'))+' '+r.impact+' / '+h(t('effort'))+' '+r.effort:''}</span></div>
        <div class="rm-track">${r.plan?gantt.barHtml(r,ax,false):`<button class="ucp-unscored" data-rm-edit="${h(r.id)}">${h(t('scoring'))}</button>`}</div></div>`).join('')}</section>`).join('')}</div></div>`}`;

      gantt.liveButton?.(host.querySelector('.ucp-controls'),rows,name);
      window.SPVisualBoards?.list(host.querySelector('.rm-scroll'),rows,true,stream);
    }
    async function saveMove(row,start){
      if(host.inert)return;
      host.inert=true;
      const scroll=host.querySelector('.rm-scroll').scrollLeft;
      const status=host.querySelector('[data-ucp-status]');status.textContent=t('wait');
      let message;
      try {
        await api('/api/studio/usecase',{method:'POST',retries:0,body:JSON.stringify(scheduleBody(row,{start}))});
        message=t('saved')+' · '+start;
      } catch(e){message=e.message;}
      if(host.isConnected)await render(container,{row:row.id,scroll,message});
    }
    function showChart(){
      paint();
      host.querySelector('.rm-scroll')?.scrollTo(restore.scroll||0,0);
      if(restore.row){
        const row=host.querySelector('[data-ucp-row="'+CSS.escape(restore.row)+'"]');
        (row?.querySelector('.rm-bar,.rm-off')||row?.querySelector('.rm-title'))?.focus({preventScroll:true});
      }
      if(restore.message)host.querySelector('[data-ucp-status]').textContent=restore.message;
      if(restore.focus)host.querySelector(restore.focus)?.focus({preventScroll:true});
    }
    showChart();host.style.minHeight='';
    bindMoves(host,rows,currentAxis,saveMove);
    host.onchange=e=>{
      if(e.target.matches('[data-ucp-filter]')){
        subject=e.target.value;void render(container,{focus:'[data-ucp-filter]'});
      }else if(e.target.matches('[data-ucp-span]')){
        span=Number(e.target.value);paint();host.querySelector('[data-ucp-span]').focus();
      }
    };
    host.onclick=e=>{
      if(e.target.closest('dialog'))return;
      const b=e.target.closest('button');if(!b)return;
      if(b.dataset.ucpMode){matrix=b.dataset.ucpMode==='matrix';void render(container);return;}
      if(b.dataset.ucpView){view=b.dataset.ucpView;subject='';void render(container,{focus:'[data-ucp-view="'+view+'"]'});}
      else if(b.hasAttribute('data-shift')){const shift=Number(b.dataset.shift);offset=shift?offset+shift:0;paint();host.querySelector('[data-shift="'+shift+'"]').focus();}
      else if(b.dataset.rmEdit){const row=rows.find(r=>r.id===b.dataset.rmEdit);if(row)detail(host,row,b,()=>render(container));}
    };
  }
  window.SPPortfolio={render,scanPicker,scanPayload,opening,updateHint,t};
})();
