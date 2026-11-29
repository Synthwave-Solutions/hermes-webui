/* Personal watch overview. Reading positions and shortcuts belong to this account on this device. */
function bindWatchCenter({api, show, view, sid, run, library, composeDecision, composePin}) {
  const el = id => document.getElementById(id);
  const feedback = msg => { el('feedback').textContent = msg; };
  const key = el('face').dataset.reader;
  const validKey = /^[a-f0-9]{64}$/.test(key);
  const read = (name, fallback) => {
    try { return validKey ? JSON.parse(localStorage.getItem('watch-'+name+':'+key)) ?? fallback : fallback; }
    catch { return fallback; }
  };
  function store(name, value) {
    if (!validKey) return false;
    try { localStorage.setItem('watch-'+name+':'+key,JSON.stringify(value)); return true; }
    catch { return false; }
  }
  function button(label, click) {
    const node = document.createElement('button');
    node.textContent = label; node.onclick = click; return node;
  }
  function card(title, detail, click) {
    const node = button('', click); node.className = 'row';
    const name = document.createElement('strong'), sub = document.createElement('small');
    name.textContent = title; sub.textContent = detail; node.append(name, sub); return node;
  }
  const empty = (list, text) => { if (!list.childElementCount) list.textContent = text; };
  const jump = href => { location.assign(href); };
  let refreshId=0, waiting=[], activeDecision=null, rule=null, ruleEpoch=0, selectedPin=null;
  const defaultPins = [
    {id:'agenda',name:'Volgende afspraak',prompt:'Brief me voor mijn volgende afspraak in mijn agenda.'},
    {id:'blocked',name:'Wat blokkeert?',prompt:'Welke taken wachten vandaag op mijn besluit? Vat kort samen.'}
  ];
  const pins = () => read('shortcuts', defaultPins);
  const reads = () => read('reads', {});
  function seen(id, count) {
    if (!id || !Number.isSafeInteger(count) || document.hidden) return;
    const marks=reads();
    if (!Object.hasOwn(marks,id) || marks[id]<count) { marks[id]=count; store('reads',marks); }
  }
  function plan(id,origin,tasks) {
    if(!id || !origin || document.hidden || !Array.isArray(tasks) || !['thread','work'].includes(view()))return;
    const snapshots=read('plans',{});
    const done=tasks.filter(t=>t.state==='completed').map(t=>t.label);
    if(snapshots[id]?.origin===origin && JSON.stringify(snapshots[id].done)===JSON.stringify(done))return;
    snapshots[id]={origin,done,time:Date.now()};
    const recent=Object.entries(snapshots).sort((a,b)=>b[1].time-a[1].time).slice(0,8);
    store('plans',Object.fromEntries(recent));
  }
  async function planUpdates(changed,history,marks,stamp) {
    const known=read('plans',{});
    await Promise.all(Object.entries(known).filter(([,p])=>Date.now()-p.time<86400000).map(async([id,p])=>{
      const chat=history.sessions.find(c=>c.session_id===id && !c.archived);
      if(!chat)return;
      try{
        const key=encodeURIComponent(id);
        const state=await api('session/status?session_id='+key+'&watch_run='+encodeURIComponent(p.origin));
        let tasks=state.watch_tasks;
        if(!tasks && state.progress?.run_id===state.watch_run?.run_id && state.watch_run?.state==='settled'){
          const data=await api('session?session_id='+key+'&messages=1&msg_limit=8&resolve_model=0');
          tasks=data.session.todo_state?.todos?.map(t=>({state:t.status,label:t.content}));
        }
        const extras=(tasks||[]).filter(t=>t.state==='completed' && !p.done.includes(t.label)).length;
        if(!extras || stamp!==refreshId)return;
        let row=changed.find(c=>c.id===id);
        if(!row){row={id,from:marks[id]||0,title:chat.title||'Gesprek'};changed.push(row);}
        row.detail=extras+(extras===1?' stap afgerond':' stappen afgerond');
      }catch{/* The transcript remains available when task state is unavailable. */}
    }));
  }
  function unreadUrl(id, from) {
    const url=new URL(library.threadUrl(id)); url.searchParams.set('from',String(from)); return url.href;
  }
  async function refresh(first=false, target='', resumed=false) {
    const page=view(), ticket=++refreshId;
    if (!['home','brief','attention'].includes(page) || document.hidden) return;
    try {
      const centerRequest=api('me/watch-center');
      const historyRequest=page==='attention' ? null : api('sessions?exclude_hidden=1&personal=1&surface=watch').catch(()=>null);
      const center=await centerRequest;
      if (ticket!==refreshId || view()!==page || document.hidden) return;
      waiting=Array.isArray(center.waiting)?center.waiting:[];
      if (page==='attention') {
        const list=el('waitingList');
        list.replaceChildren(...waiting.map(q=>card(q.title,q.question,()=>decision(q))));
        empty(list,'Alles is beantwoord.');
        if (first && waiting.length) {const q=target?waiting.find(q=>q.sid===target):waiting[0];if(q)decision(q);}
        return;
      }
      const overview=el('briefOpen');
      const labelOverview=changed=>{
        const label=waiting.length?'Wacht op jou · '+waiting.length:changed?changed+' bijgewerkt':'Overzicht';
        overview.textContent=label+' ›';overview.setAttribute('aria-label','Open mijn overzicht. '+label);
        overview.dataset.waiting=String(waiting.length>0);
      };
      el('attentionOpen').textContent='Wacht op jou · '+waiting.length;
      labelOverview(0);
      const history=await historyRequest;
      if(ticket!==refreshId || view()!==page || document.hidden || !history)return;
      const initial=!read('ready',false), marks=reads(), list=el('unreadList');
      const changed=[];
      for (const chat of history?.sessions || []) {
        if (!chat.session_id || chat.archived || !Number.isSafeInteger(chat.message_count)) continue;
        const id=chat.session_id, count=chat.message_count;
        if (!Object.hasOwn(marks,id)) marks[id]=initial?count:0;
        if (count<marks[id]) marks[id]=count;
        if (count>marks[id]) changed.push({id,from:marks[id],title:chat.title || 'Gesprek'});
      }
      store('reads',marks);store('ready',true);
      labelOverview(changed.length);
      if(resumed && page==='home' && (changed.length || waiting.length)){openBrief();return;}
      if(page==='brief')await planUpdates(changed,history,marks,ticket);
      if(ticket!==refreshId || view()!==page)return;
      list.replaceChildren(...changed.map(chat=>card(chat.title,[chat.detail,waiting.some(w=>w.sid===chat.id)?'Keuze nodig':'','Lees verder →'].filter(Boolean).join(' · '),()=>jump(unreadUrl(chat.id,chat.from)))));
      empty(list,initial?'Je leesplek is opgeslagen.':'Je bent bij.');
    } catch { if (ticket===refreshId && page===view() && page!=='home') feedback('Ophalen mislukt. Probeer opnieuw.'); }
  }
  function openBrief(){ show('brief');refresh(); }
  function openAttention(first=false,target=''){show('attention');refresh(first,target); }
  function decision(q) {
    activeDecision=q; show('decision'); el('decisionChat').textContent=q.title;
    el('question').textContent=q.question;
    el('choices').replaceChildren(...(q.choices||[]).map(c=>button(c,()=>answer(q,c))));
    el('freeAnswer').hidden=q.kind!=='question'; el('reviewApproval').hidden=q.kind!=='approval';
    const full=new URL(library.threadUrl(q.sid));full.searchParams.set('watch','0');el('reviewApproval').href=full.href;
  }
  let sending=false;
  async function answer(q,text) {
    if (sending || !text.trim() || q!==activeDecision) return false;
    sending=true;
    try {
      await api('me/watch-answer',{body:{session_id:q.sid,clarify_id:q.id,response:text.trim()}});
      activeDecision=null;openAttention();feedback('Antwoord doorgegeven.');return true;
    } catch(e) {
      if (e.status===409) {activeDecision=null;openAttention();feedback('Deze vraag is inmiddels gesloten.');}
      else feedback('Versturen mislukt. Probeer opnieuw.');
      return false;
    } finally {sending=false;}
  }
  el('freeAnswer').onclick=()=>composeDecision(activeDecision);
  el('decisionBack').onclick=()=>openAttention();
  el('briefOpen').onclick=openBrief;el('attentionOpen').onclick=()=>openAttention();
  for (const b of document.querySelectorAll('.toBrief')) b.onclick=openBrief;

  function shortcuts() {
    show('shortcuts');
    const list=el('pinList');
    list.replaceChildren(...pins().map(pin=>{
      const row=document.createElement('div');row.className='pin-row';
      const launch=card(pin.name,pin.chatName || 'Nieuwe chat',()=>{
        const url=pin.sid?new URL(library.threadUrl(pin.sid)):new URL('watch?fresh=1',document.baseURI);
        url.searchParams.set('shortcut',pin.id);jump(url.href);
      });
      const edit=button('···',()=>editPin(pin));edit.setAttribute('aria-label','Bewerk '+pin.name);
      row.append(launch,edit);return row;
    }));
    empty(list,'Nog geen snelopdrachten.');
  }
  function editPin(pin) {
    selectedPin=pin;show('pinEdit');el('pinName').value=pin.name || '';el('pinPrompt').value=pin.prompt || '';el('pinSource').value=pin.source || '';
    el('pinContext').textContent=pin.chatName || 'Opent een nieuwe chat.';
    el('removePin').hidden=!pin.id;
  }
  el('savePin').onclick=()=>{
    const name=el('pinName').value.trim(), prompt=el('pinPrompt').value.trim(), data=pins();
    if(!name || !prompt){feedback('Vul een naam en opdracht in.');return;}
    if(!selectedPin.id && data.length>=12){feedback('Je hebt al 12 snelopdrachten.');return;}
    const item={...selectedPin,name,prompt,source:el('pinSource').value.trim(),id:selectedPin.id || crypto.randomUUID()};
    const index=data.findIndex(p=>p.id===item.id);
    if(index>=0)data[index]=item;else data.push(item);
    if(store('shortcuts',data))shortcuts();else feedback('Opslaan op dit apparaat is niet gelukt.');
  };
  el('removePin').onclick=()=>{if(store('shortcuts',pins().filter(p=>p.id!==selectedPin.id)))shortcuts();};
  el('openShortcuts').onclick=el('briefShortcuts').onclick=el('pinBack').onclick=shortcuts;
  el('addPin').onclick=()=>editPin({});
  el('pinChat').onclick=()=>editPin({sid:sid(),chatName:el('threadName').textContent});
  function launchPin(id) {
    const item=pins().find(pin=>pin.id===id && (pin.sid||'')===(sid()||''));
    if(!item){openBrief();feedback('Deze snelopdracht is niet beschikbaar.');return;}
    composePin(item.source ? item.prompt+'\n\nBron: '+item.source : item.prompt);
  }
  let currentLive='', scout='';
  function options(){show('threadOptions');el('followOpen').hidden=!run()&&!currentLive;}
  el('threadMore').onclick=options;el('optsBack').onclick=()=>library.thread();
  function ruleBack(){ if(rule?.kind==='price')show('finding');else if(rule?.source==='work')show('work');else options(); }
  async function openRule(kind,id,origin='') {
    const selected={kind,id,origin,source:view()};rule=selected;const epoch=++ruleEpoch;
    show('watchRule');el('ruleTitle').textContent=kind==='price'?'Prijsfilter':'Volg opdracht';
    const group=el('ruleModes');group.replaceChildren();
    el('priceSave').hidden=el('priceLabel').hidden=true;
    try {
      const pref=await api('me/watch-center?sid='+encodeURIComponent(id)+(kind==='price'?'&scout=1':''));
      if(epoch!==ruleEpoch || view()!=='watchRule')return;
      if(kind==='price'){
        el('priceInput').value=pref.ceiling??'';el('priceSave').hidden=el('priceLabel').hidden=false;
        group.append(button('Alle prijzen',()=>saveRule(selected,{ceiling:null})));
      }else{
        const mode=pref.run===origin?pref.mode:'off';
        for (const [value,label] of Object.entries({result:'Meld bij resultaat',attention:'Alleen als ik nodig ben',off:'Uit'})){
          const b=button(label,()=>saveRule(selected,{mode:value,run:origin}));
          b.setAttribute('aria-pressed',String(mode===value));group.append(b);
        }
      }
    } catch {if(view()==='watchRule')feedback('Voorkeur ophalen mislukt.');}
  }
  async function saveRule(selected,values) {
    if(rule!==selected || view()!=='watchRule')return;
    const nodes=[...el('watchRule').querySelectorAll('button')];nodes.forEach(b=>b.disabled=true);
    try {
      await api('me/watch-center',{body:{action:selected.kind,sid:selected.id,...values}});
      if(rule===selected && view()==='watchRule'){ruleBack();feedback('Voorkeur opgeslagen.');}
    } catch(e){feedback(e.status===409?'Deze opdracht is al gewijzigd.':'Opslaan mislukt.');}
    finally{nodes.forEach(b=>b.disabled=false);}
  }
  el('workFollow').onclick=el('followOpen').onclick=()=>openRule('follow',sid(),run()||currentLive);
  el('priceOpen').onclick=()=>openRule('price',scout);
  el('priceSave').onclick=()=>{
    const n=Number(el('priceInput').value);
    if(!Number.isInteger(n)||n<1||n>10000000){feedback('Vul een bedrag in hele euro’s in.');return;}
    saveRule(rule,{ceiling:n});
  };
  el('rulePush').onclick=()=>{
    library.inbox();
    el('inboxPreferences').open = true;
  };
  el('ruleBack').onclick=ruleBack;
  el('followNotices').onclick=async()=>{
    show('followUpdates');const list=el('noticeList');list.textContent='Ophalen…';
    try {
      const data=await api('me/watch-center?notices=1');
      if(view()!=='followUpdates')return;
      list.replaceChildren(...data.notices.map(n=>card(n.title,
        ({result:'Resultaat klaar',attention:'Je aandacht is gevraagd',stopped:'Opdracht gestopt'})[n.kind],
        ()=>n.kind==='attention'?openAttention():jump(library.threadUrl(n.sid)))));
      empty(list,'Nog geen updates voor gevolgde opdrachten.');
    }catch{list.textContent='Updates ophalen mislukt.';}
  };
  el('noticesBack').onclick=()=>library.inbox();
  el('faceSetup').onclick=async()=>{
    show('pairFace');el('pairLink').hidden=el('downloadWear').hidden=true;el('pairLink').removeAttribute('href');
    try {const data=await api('me/watch-center?install=1');el('downloadWear').hidden=!data.apk;}catch{feedback('Downloadstatus niet beschikbaar.');}
  };
  el('makePair').onclick=async()=>{
    el('makePair').disabled=true;
    try{
      const data=await api('me/watch-center',{body:{action:'pair'}});if(view()!=='pairFace')return;
      const base=encodeURIComponent(new URL('./',document.baseURI).href);
      el('pairLink').href='intent://pair?base='+base+'&key='+encodeURIComponent(data.key)+'#Intent;scheme=synthpulse-watch;package=solutions.synthwave.watch;end';
      el('pairLink').hidden=false;
    }catch{feedback('Koppelen mislukt.');}finally{el('makePair').disabled=false;}
  };
  el('revokePair').onclick=async()=>{
    try {await api('me/watch-center',{body:{action:'unpair'}});el('pairLink').hidden=true;el('pairLink').removeAttribute('href');feedback('Ontkoppeld.');}
    catch{feedback('Ontkoppelen mislukt.');}
  };
  let hiddenAt=0;
  document.addEventListener('visibilitychange',()=>{
    if(document.hidden){hiddenAt=Date.now();return;}
    const resumed=hiddenAt>0 && Date.now()-hiddenAt>10000;hiddenAt=0;
    refresh(false,'',resumed);
  });
  setInterval(()=>{if(!document.hidden&&['brief','attention'].includes(view()))refresh();},20000);
  return {refresh,openBrief,openAttention,answer,decision,seen,launchPin,plan,
    live:id=>{currentLive=id||'';},finding:f=>{scout=f.session_id;el('priceOpen').hidden=f.kind!=='scout';}};
}
