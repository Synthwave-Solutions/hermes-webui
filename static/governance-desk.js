/* Private admin surface. No chat messages are sent to a model or replayed as approvals. */
const GovernanceDesk = (() => {
  let root, version, list, target, info, draft, tab, sequence = 0, prompt, lastMessage, project, bot, catalog;
  const modes = {legacy:'Bestaande rollen',whitelist:'Whitelist',blacklist:'Oude Blacklist · breed',role_blacklist:'Blacklist binnen rol'};
  const effects = {deny:'Blokkeren',ask:'Eenmalig akkoord vragen',grant:'Toestaan binnen rol',inherit:'Persoonlijke regel verwijderen'};
  const states = {draft:'Concept',waiting:'Tweede beheerder nodig',stored:'Opgeslagen · sync niet gestart',syncing:'Synchronisatie bezig',synced:'Profiel gesynchroniseerd',failed:'Synchronisatie controleren',applying:'Verwerking controleren',uncertain:'Uitkomst controleren'};
  const reasons = {project_required:'Alleen in het gekozen gedeelde project met de juiste bot',tool_deny:'Tool geblokkeerd',connector_deny:'Connector uitgesloten',action_deny:'Actie uitgesloten',explicit_deny:'Persoonlijke blokkade',connector_missing:'Connector ontbreekt binnen de toegangsgrens',action_missing:'Actie ontbreekt binnen de toegangsgrens',mandatory_review:'Verplicht akkoord',expired:'Eindtijd bereikt',wildcard:'Brede toekenning',named:'Expliciete toekenning'};
  const esc = x => String(x ?? '').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;');
  const el = key => root.querySelector('#gd-'+key);
  const date = n => new Date(n*1000).toLocaleString('nl-NL',{dateStyle:'medium',timeStyle:'short',timeZone:'Europe/Amsterdam'});
  const pill = text => '<span class="gd-label">'+esc(text)+'</span>';
  const opts = (labels,selected) => Object.entries(labels).map(([v,label])=>'<option value="'+esc(v)+'" '+(v===selected?'selected':'')+'>'+esc(label)+'</option>').join('');
  const choices = values => values.map(v=>'<option value="'+esc(v)+'"></option>').join('');
  const button = (cmd,label,css='',value='') => '<button type="button" class="'+css+'" data-cmd="'+cmd+'" data-value="'+esc(value)+'">'+esc(label)+'</button>';
  function text(v){
    if(v==null)return 'Geen';
    if(Array.isArray(v))return v.map(text).join(' · ')||'Geen';
    if(typeof v==='object'){
      if(v.server&&v.tool&&v.effect)return v.server+' / '+v.tool+' · '+effects[v.effect]+
        (v.until?' · tot '+date(v.until)+' Amsterdam':v.effect==='grant'?' · blijvend':'')+
        (v.project?' · '+(info.projects[v.project]?.name||v.project)+' / '+v.bot:v.effect==='grant'?' · alle toegestane projecten':'');
      return Object.entries(v).map(([k,val])=>k+' · '+text(val)).join(' · ');
    }
    return String(v);
  }
  const fields = {approval:'Beoordeling',action_rules:'Connectorregels',access_mode:'Toegangsmodus',rules:'Actieregels',permissions:'Rechten',profiles:'Profielen','mcp.servers':'Connectoren','approval.mode':'Beoordeling','approval.prompt':'Regels voor de beoordelaar','approval.allowed_skills':'Automatisch toe te kennen skills'};
  function diff(changes){
    return changes.map(d=>'<div class="gd-line"><b>'+esc(fields[d.field]||d.field.replace(/^mcp[.]tools[.]/,'Acties · '))+'</b><div class="gd-split">'+[d.before,d.after].map((v,i)=>'<div class="gd-diff"><small>'+(i?'Straks':'Nu')+'</small>'+esc(d.field==='access_mode'?(modes[v]||'Bestaande rollen'):text(v))+'</div>').join('')+'</div></div>').join('') || '<p>Geen verandering in berekende rechten.</p>';
  }
  async function call(data,expected=version) {
    return api('/api/governance/changes',{method:'POST',retries:0,redirect401:false,headers:{
      'Content-Type':'application/json','If-Match':expected||'','X-Governance-Intent':'interactive'},body:JSON.stringify(data)});
  }
  function message(value,error=false) {
    const n=el('notice'); n.setAttribute('role',error?'alert':'status'); n.textContent=value;
    if(value)n.scrollIntoView({block:'nearest'});
  }
  function close(){
    sequence++; if(root){ root.onclick=null;root.onchange=null;root.oninput=null;root.onsubmit=null;root.replaceChildren(); }
    root=list=info=draft=target=version=prompt=lastMessage=project=bot=catalog=null;
  }
  async function task(fn) {
    const id=++sequence, current=()=>id===sequence&&root;
    root.setAttribute('aria-busy','true');
    const targetControl=el('target');if(targetControl)targetControl.disabled=true;
    const control=el('controls'); if(control)control.disabled=true;
    try{await fn(current);}
    catch(e){
      if(!current())return;
      let reason=e.message;
      try{reason=JSON.parse(e.body).message||reason;}catch{}
      if(el('target'))el('target').value=target;
      if(e.status===401||e.status===403||!el('notice'))root.innerHTML='<div id="gd-notice" class="gd-notice"></div>'+button('reload','Opnieuw laden');
      message(reason||'Niet beschikbaar',true);
    }finally{
      if(current()){root.setAttribute('aria-busy','false');if(control)control.disabled=false;if(targetControl)targetControl.disabled=false;}
    }
  }
  async function load(current,notice='',selected=''){
    const snapshot=await call({op:'list'}); if(!current())return;
    if(selected&&!snapshot.users.includes(selected))throw Error('Gebruiker niet meer beschikbaar. Open de gebruikerslijst opnieuw.');
    const next=selected||snapshot.users[0];
    const state=next?await call({op:'inspect',target:next},snapshot.etag):null;
    if(!current())return;
    list=snapshot;version=snapshot.etag;target=next;
    info=state; draft=prompt=lastMessage=null;
    project=bot='';
    if(!catalog){
      catalog={};
      api('/api/mcp/tools',{timeoutMs:8000,timeoutToast:false,redirect401:false,retries:0}).then(result=>{
        if(!current())return;
        const pairs=Object.create(null);
        for(const entry of result.tools||[]){
          if(!entry.server||!entry.name)continue;
          const safe=entry.server.replace(/[^a-zA-Z0-9_]/g,'_');
          const prefix=['mcp__'+safe+'__','mcp_'+safe+'_','mcp_'+entry.server+'_'].find(x=>entry.name.startsWith(x));
          (pairs[entry.server]||=[]).push(prefix?entry.name.slice(prefix.length):entry.name);
        }
        catalog=pairs;
        if(el('servers'))el('servers').innerHTML=choices(servers());
        if(el('catalog'))el('catalog').innerHTML=inventory();
        if(el('server'))input({target:el('server')});
      }).catch(()=>{});
    }
    render();message(notice);
  }
  function open(selected){
    close();root=document.getElementById('govPaneDesk');tab='form';
    root.onclick=click;root.onchange=change;root.oninput=input;
    root.onsubmit=e=>{e.preventDefault();if(e.target.id==='gd-chat')submitChat();};
    root.innerHTML='<p role="status">Rechten ophalen…</p>';
    return task(current=>load(current,'',selected));
  }
  function servers(){
    return [...new Set([...Object.keys(info.tools),...Object.keys(catalog||{})])].sort();
  }
  function scope(){
    const projects=Object.entries(info.projects||{}).filter(([,v])=>v.bots.length);
    if(!projects.length)return '';
    return '<div class="gd-split"><label>Bereik bij toekennen<select id="gd-project"><option value="">Alle toegestane projecten</option>'+projects.map(([id,p])=>'<option value="'+esc(id)+'" '+(id===project?'selected':'')+'>'+esc(p.name)+'</option>').join('')+'</select></label><label>Projectbot<select id="gd-bot" '+(project?'':'disabled')+'>'+botOptions()+'</select></label></div>';
  }
  function botOptions(){
    return (info.projects[project]?.bots||[]).map(b=>'<option '+(b===bot?'selected':'')+'>'+esc(b)+'</option>').join('')||'<option>Alle toegestane bots</option>';
  }
  function form(){
    return '<label>Onderdeel<select id="gd-kind">'+opts({rule:'Connectoractie',mode:'Toegangsmodus',approval:'Aanvragen beoordelen'})+'</select></label><div id="gd-settings"></div>'+
      button('prepare','Bekijk wijziging','gd-primary');
  }
  function settings(){
    const kind=el('kind').value;
    if(kind==='mode')el('settings').innerHTML='<label>Nieuwe modus<select id="gd-mode"><option value="">Kies een modus</option>'+opts({whitelist:modes.whitelist,role_blacklist:modes.role_blacklist})+'</select></label><p class="gd-note">Whitelist vereist een persoonlijke toekenning. Blacklist binnen rol gebruikt de rollen en groepen, min blokkades. Alleen benoemde connectoracties tellen mee.</p>';
    else if(kind==='approval'){
      el('settings').innerHTML='<label>Wie beoordeelt aanvullende toegang?<select id="gd-review">'+opts({manual:'Beheerder',automatic:'AI met beheerdersregels'},info.approval)+'</select></label><label>Regels voor de beoordelaar<textarea id="gd-prompt" rows="6" maxlength="8000">'+esc(info.prompt)+'</textarea></label><label>Skill toevoegen<select id="gd-addskill"><option value="">Kies uit geïnstalleerde skills</option></select></label><label>Skills die AI mag toekennen<input id="gd-skills" value="'+esc((info.skills||[]).join(', '))+'" placeholder="Komma tussen skillnamen"></label><p class="gd-note">Leeg betekent dat een beheerder alle toekenningen beoordeelt. Andere verzoeken blijven bij een beheerder. Geldt alleen voor nieuwe toegangsaanvragen. Stel verplichte bevestiging per actie apart in.</p>';
      const picker=el('addskill');
      api('/api/skills',{redirect401:false,timeoutToast:false,retries:0}).then(result=>{
        if(!picker.isConnected)return;
        const names=(result.skills||[]).map(s=>s.name).filter(s=>s&&s!=='*').sort();
        for(const name of new Set(names))picker.add(new Option(name,name));
        if(!names.length)picker.parentElement.hidden=true;
      }).catch(()=>{picker.parentElement.hidden=true;});
    }
    else el('settings').innerHTML='<div class="gd-split"><label>Connector<input id="gd-server" list="gd-servers" placeholder="Bijv. agenda" autocomplete="off"></label><label>Actie<input id="gd-tool" list="gd-tools" placeholder="Bijv. read" autocomplete="off"></label></div><datalist id="gd-servers">'+choices(servers())+'</datalist><datalist id="gd-tools"></datalist>'+scope()+button('check','Controleer huidige toegang','gd-quick')+
      '<label>Persoonlijke regel<select id="gd-effect">'+opts(effects,'ask')+'</select></label><div id="gd-valid"></div><p class="gd-note">Een blokkade of bevestiging geldt overal voor deze connectoractie. Alleen een toekenning kan tot een project worden beperkt. Tijdelijke en projectrechten vereisen een al gekoppelde connector.</p>';
  }
  function chat(){
    const server=servers().find(key=>info.tools[key]?.length||catalog[key]?.length);
    const example=server?server+'/'+(info.tools[server]?.[0]||catalog[server]?.[0]):'agenda/read';
    const examples=['Wat mag deze gebruiker?', 'Controleer '+example,'Geef '+example+' voor 2 uur','Blokkeer '+example,'Vraag akkoord voor '+example,'Zet aanvragen op handmatig','Blacklist binnen rol'];
    return '<h3>Privé met beheer</h3><p class="gd-note">Kies een voorbeeld en pas de namen aan. De opdracht geldt alleen voor de geselecteerde persoon. De chat gebruikt vaste opdrachten en bewaart geen gesprek.</p><div class="gd-row">'+examples.map(v=>button('example',v,'gd-quick',v)).join('')+'</div>'+
      (lastMessage?'<div class="gd-human">'+esc(lastMessage)+'</div>':'')+
      scope()+'<form id="gd-chat"><label>Opdracht<textarea id="gd-msg" maxlength="500" rows="3" required placeholder="Vraag akkoord voor gmail/send">'+esc(prompt)+'</textarea></label><button class="gd-primary">Opdracht bekijken</button></form>';
  }
  function proposal(){
    const dual=draft.state==='waiting';
    const ownWaiting=dual&&draft.actor===list.actor;
    return '<h3>Wijziging controleren</h3><p>Voor '+esc(draft.target)+' · door '+esc(draft.actor)+'</p><p class="gd-note">Geldig tot '+date(draft.created+600)+' (Amsterdam). '+(dual?'Een tweede beheerder moet dit voorstel beoordelen.':draft.dual?'Na bevestiging is een tweede beheerder nodig.':'Bevestig alleen als de gevolgen kloppen.')+'</p>'+
      diff(draft.changes)+'<details open><summary>Gevolgen voor gebruikersrechten</summary>'+diff(draft.effective.filter(d=>d.field!=='rules'))+'</details><div class="gd-row gd-buttons">'+(ownWaiting?'':button('confirm',dual?'Als tweede goedkeuren':draft.dual?'Ter beoordeling indienen':'Bevestigen','gd-primary'))+button('cancel',dual&&!ownWaiting?'Afwijzen':'Annuleren')+'</div>';
  }
  function inventory(){
    return servers().map(server=>{
      const names=[...new Set([info.tools,catalog].flatMap(source=>Array.isArray(source?.[server])?source[server]:[]))].sort();
      return '<details class="gd-line"><summary>'+esc(server)+' ('+names.length+')</summary><div class="gd-row">'+names.map(tool=>button('pick',tool,'gd-quick',JSON.stringify([server,tool]))).join('')+'</div></details>';
    }).join('')||'<small>Geen acties gevonden. Vul de exacte namen in.</small>';
  }
  function effective(){
    return '<h3>Geldende gebruikersrechten</h3><div class="gd-row">'+pill(modes[info.mode]||info.mode)+pill(info.level==='legacy'?'Niveau uit rollen':info.level)+pill(info.approval==='automatic'?'AI beoordeelt aanvragen':'Handmatige aanvragen')+'</div>'+
      (info.mode==='blacklist'?'<div class="gd-notice">Oude Blacklist geeft brede toegang buiten rollen, ook tot nieuwe connectoren.</div>':'')+
      '<p class="gd-line"><small>Rollen en groepen</small>'+esc([...info.roles,...info.groups].join(' · ')||'Geen')+'</p>'+
      '<details><summary>Herkomst en rechten</summary><p>'+esc(info.sources.join(' · '))+'</p><small>'+esc(info.permissions.join(' · '))+'</small></details>'+
      '<details><summary>Kies een connectoractie</summary><p class="gd-note">Selecteer een actie om de toepassing van het beleid te controleren.</p><div id="gd-catalog">'+inventory()+'</div></details><details open><summary>Persoonlijke acties ('+info.rules.length+')</summary>'+info.rules.map((r,i)=>'<div class="gd-line gd-row gd-between"><div>'+esc(r.server+' / '+r.tool)+'<small>'+esc(effects[r.effect])+(r.until?' · '+(r.until<=Date.now()/1000?'Verlopen ':'Tot ')+date(r.until):'')+(r.project?' · '+esc(info.projects[r.project]?.name||r.project)+' / '+esc(r.bot):'')+'</small></div>'+button('edit','Wijzigen','gd-quick',i)+'</div>').join('')+'</details><p class="gd-note">Botlimieten, het gekoppelde account en actiebeleid kunnen dit verder beperken. Tijden in Amsterdam.</p>';
  }
  function history(){
    return '<details class="gd-card" id="gd-history"><summary>Voorstellen en wijzigingen ('+list.history.length+')</summary>'+list.history.map(r=>{
      const op=['waiting','draft'].includes(r.state)?button('detail','Bekijken','gd-quick',r.id):['stored','synced','failed','syncing'].includes(r.state)?
       (['stored','failed','syncing'].includes(r.state)&&r.revision===version?button('retry','Opnieuw synchroniseren','gd-quick',r.id):'')+button('undo','Herstel voorbereiden','gd-quick',r.id):'';
      return '<div class="gd-line gd-row gd-between"><div>'+esc(r.target)+' · '+esc(states[r.state]||r.state)+'<small>'+date(r.created)+' · '+esc(r.actor)+' · '+esc(r.channel)+'</small></div><div class="gd-row">'+op+'</div></div>';
    }).join('')+'</details>';
  }
  function render(){
    root.innerHTML='<div class="gd-row gd-between"><div><h2>Toegang beheren</h2><small>Beleid · '+esc(list.mode)+' · '+esc(version.slice(0,8))+'</small></div><label class="gd-top">Gebruiker<select id="gd-target">'+list.users.map(u=>'<option '+(u===target?'selected':'')+'>'+esc(u)+'</option>').join('')+'</select></label>'+button('reload','Vernieuwen')+'</div><div id="gd-notice" role="status" class="gd-notice"></div>'+
      (info?'<div class="gd-grid"><div class="gd-card"><div class="gd-row gd-buttons"><button data-cmd="form" aria-pressed="'+(tab==='form')+'">Instellen</button><button data-cmd="chat" aria-pressed="'+(tab==='chat')+'">Adminchat</button></div><fieldset id="gd-controls">'+(draft?(tab==='chat'&&lastMessage?'<div class="gd-human">'+esc(lastMessage)+'</div>':'')+proposal():tab==='chat'?chat():form())+'</fieldset></div><aside class="gd-card">'+effective()+'</aside></div>':'<p>Geen beheerde gebruikers.</p>')+history();
    if(el('kind'))settings();
  }
  function input(e){
    if(e.target===el('server'))el('tools').innerHTML=choices([...new Set([info.tools,catalog].flatMap(source=>Array.isArray(source?.[e.target.value])?source[e.target.value]:[]))].sort());
    if(e.target===el('msg'))prompt=e.target.value;
  }
  function change(e){
    if(e.target===el('target')){const next=e.target.value;task(current=>load(current,'',next));}
    if(e.target===el('project')){
      project=e.target.value;bot=info.projects[project]?.bots[0]||'';
      el('bot').disabled=!project;el('bot').innerHTML=botOptions();
    }
    if(e.target===el('bot'))bot=e.target.value;
    if(e.target===el('kind'))settings();
    if(e.target===el('addskill')&&e.target.value){
      const names=el('skills').value.split(',').map(s=>s.trim()).filter(Boolean);
      el('skills').value=[...new Set([...names,e.target.value])].join(', ');
      e.target.value='';
    }
    if(e.target===el('server'))el('tool').value='';
    if(e.target===el('effect'))el('valid').innerHTML=e.target.value==='grant'?'<label>Duur<select id="gd-hours">'+opts({'1':'1 uur','4':'4 uur','24':'24 uur','168':'7 dagen','0':'Blijvend'},'4')+'</select></label>':'';
  }
  function submitChat(){
    if(!el('msg')||!el('msg').value.trim())return;
    lastMessage=el('msg').value.trim();prompt='';submit({op:'chat',target,message:lastMessage});
  }
  function submit(body){
    return task(async current=>{
      if(project&&['chat','check','prepare'].includes(body.op)){body.project=project;body.bot=bot;}
      const data=await call(body);if(!current())return;
      if(data.sync||data.cancelled||data.waiting){
        await load(current,data.waiting?'Ingediend voor een tweede beheerder.':data.cancelled?'Voorstel gesloten.':states[data.status]+'. Bekijk de voortgang bij voorstellen en wijzigingen.',target);return;
      }
      if(data.outcome){
        if(tab==='chat')render();
        message(data.server+' / '+data.tool+' · '+({deny:'Geen toegang',ask:'Akkoord vereist',allow:'Toegestaan op gebruikersniveau'})[data.outcome]+' · '+(reasons[data.reason]||data.reason));return;
      }
      if(data.id){
        if(data.target!==target){const next=await call({op:'inspect',target:data.target});if(!current())return;target=data.target;info=next;project=bot='';}
        if(body.op==='detail')lastMessage=prompt=null;
        if(!list.history.some(row=>row.id===data.id)){
          const {id,target:person,actor,state,created}=data;
          list.history.unshift({id,target:person,actor,state,created,channel:body.op==='prepare'?'ui':body.op});
          list.history.length=Math.min(60,list.history.length);
        }
        draft=data;render();el('controls').scrollIntoView({block:'nearest'});return;
      }
      info=data;render();message('Rechten voor '+target+' · '+modes[info.mode]+' · '+info.rules.length+' persoonlijke actieregels.');
    });
  }
  function click(e){
    const b=e.target.closest('button[data-cmd]');if(!b||root.getAttribute('aria-busy')==='true')return;
    const cmd=b.dataset.cmd,v=b.dataset.value;
    if(cmd==='reload')return task(current=>load(current,'',target));
    if(['chat','form'].includes(cmd)){tab=cmd;render();return;}
    if(cmd==='example'){el('msg').value=prompt=v;el('msg').focus();return;}
    if(['confirm','cancel'].includes(cmd))return submit({op:cmd,id:draft.id});
    if(['detail','undo','retry'].includes(cmd))return submit({op:cmd,id:v});
    if(cmd==='pick'){
      const [server,tool]=JSON.parse(v);
      tab='form';draft=null;render();
      el('server').value=server;input({target:el('server')});el('tool').value=tool;
      return submit({op:'check',target,server,tool});
    }
    if(cmd==='edit'){
      const r=info.rules[Number(v)];tab='form';draft=null;project=r.project||'';bot=r.bot||'';render();
      el('server').value=r.server;el('tool').value=r.tool;el('effect').value='inherit';el('effect').focus();return;
    }
    const kind=el('kind').value;
    const data={op:cmd,target,kind};
    if(kind==='rule'){
      data.server=el('server').value.trim();data.tool=el('tool').value.trim();data.value=el('effect').value;
      if(data.value==='grant'&&Number(el('hours').value))data.until=Math.floor(Date.now()/1000)+3600*Number(el('hours').value);
    }else if(kind==='approval'){data.value=el('review').value;data.prompt=el('prompt').value;data.skills=el('skills').value.split(',').map(s=>s.trim()).filter(Boolean);}
    else data.value=el('mode').value;
    submit(data);
  }
  return {open,close};
})();
