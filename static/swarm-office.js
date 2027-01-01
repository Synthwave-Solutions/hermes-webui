'use strict';
/* Adapt visible Swarms rows to Easelbot rooms. No identities inferred from tasks. */
window.createSwarmOffice = function({text,labels,title,inspect}) {
  const root=$('swOffice'), stage=$('swOfficeRoom'), roster=$('swRoster');
  const attention=new Set(['blocked','waiting','failed','stale','awaiting_approval']);
  const rank=s=>s==='running'?0:attention.has(s)?1:s==='queued'?2:3;
  const state=s=>({completed:text('Klaar','Done'),joining:text('Wacht op subtaken','Joining'),
    awaiting_approval:text('Wacht op akkoord','Awaiting approval')})[s]||labels()[s]||s;
  const el=(tag,cls,value)=>{
    const node=document.createElement(tag);
    node.className=cls;
    if(value!=null)node.textContent=value;
    return node;
  };
  let scene,groups=[],focus='',page=0,mode='all',catalog=new Map(),closed=false,loading=false,expires=0;
  root.innerHTML='<header><strong>3D Office</strong><div id="swOfficeModes"></div>'+
    '<select id="swRoomSelect" class="om-select" aria-label="Swarm"></select></header>'+
    '<div class="swFloor"></div><footer><span id="swCaption"></span>'+
    '<button id="swOfficePrev">‹</button><span id="swPage"></span><button id="swOfficeNext">›</button></footer>';
  root.querySelector('.swFloor').append(stage,roster);
  const selector=$('swRoomSelect'),prev=$('swOfficePrev'),next=$('swOfficeNext');
  prev.setAttribute('aria-label',text('Vorige pagina','Previous page'));
  next.setAttribute('aria-label',text('Volgende pagina','Next page'));
  prev.onclick=()=>{page--;roster.scrollTop=0;draw();};
  next.onclick=()=>{page++;roster.scrollTop=0;draw();};
  function zoom(key){focus=key;page=0;roster.scrollTop=0;draw();}
  selector.onchange=()=>zoom(selector.value);
  const modes={all:text('Alle','All'),active:text('Actief','Running'),attention:text('Aandacht','Attention')};
  for(const key of Object.keys(modes)){
    const btn=el('button','');
    btn.dataset.mode=key;
    btn.onclick=()=>{mode=key;zoom('');};
    $('swOfficeModes').append(btn);
  }

  async function profiles(){
    if(loading||Date.now()<expires)return;
    loading=true;
    const fresh=new Map();
    try{
      const data=await api('/api/profiles?fast=1&counts=0',{timeoutToast:false,cache:'no-store'});
      for(const p of data.profiles||[]){
        if(!p.name)continue;
        const path=p.bot_avatar_url||'';
        const url=path.startsWith('/api/profile/avatar?')?new URL(path,location.origin):null;
        const avatar=url?.searchParams.get('profile')===p.name?path:'';
        fresh.set(p.name,{name:p.bot?.title||p.name,avatar});
      }
    }catch{fresh.clear();}
    if(closed)return;
    expires=Date.now()+60000;loading=false;catalog=fresh;draw();
  }
  function person(row,w,index){
    const engine=({opencode:'OpenCode',deerflow:'DeerFlow',board:'PlainBoard'})[w.engine||row.source]||'Hermes';
    const profile=w.bot_profile||w.profile||row.profile;
    const bot=engine==='Hermes'?catalog.get(profile):null;
    const name=String(bot?.name||w.team||engine);
    const prefix=w.team+' · ';
    const task=String(w.task||'').replace(/\s+/g,' ').trim();
    const line=(w.team&&task.startsWith(prefix)?task.slice(prefix.length):task)||title(row);
    const status=state(w.status);
    const label=name+(row.workers.length>1&&!w.team&&!w.bot_profile?' · '+(index+1):'');
    const delegated=bot&&!w.bot_profile;
    const info=[delegated?'via '+label:label,engine,status,line].join(' · ');
    const tool=String(w.tool||'');
    const kind=/search|browse/.test(tool)?'web':/read|fetch/.test(tool)?'read':/write|edit/.test(tool)?'file':/terminal|execute/.test(tool)?'run':'tool';
    const id=row.key+'-'+index;
    return {id,row,index,w,line,label,info,engine,delegated,avatar:bot?.avatar,
      title:title(row),updated:row.updated,team:[],
      statusText:status,
      asks:['waiting','awaiting_approval'].includes(w.status)?[{title:status}]:[],
      live:{line,steps:[{card:'c'}]},
      turns:[{who:{name:label,id:bot?'bot-'+profile:id},trail:[{id:'c',kind}]}],
      status:w.status==='running'?'working':attention.has(w.status)?'failed':w.status==='completed'?'done':'stopped'};
  }
  function portrait(b){
    const icon=el('span','swPortrait',b.label.split(' · ')[0].slice(0,2).toUpperCase());
    icon.setAttribute('aria-hidden','true');
    icon.dataset.tone=b.engine;
    icon.dataset.state=rank(b.w.status);
    if(b.avatar){
      const img=el('img','');
      img.alt='';img.onerror=()=>img.remove();img.src=b.avatar;
      icon.append(img);
    }
    return icon;
  }
  let boards=new Map();
  function decorate(){
    for(const node of stage.querySelectorAll('.of-p')){
      const b=boards.get(node.dataset.target||node.board);
      if(!b)continue;
      const key=JSON.stringify([b.avatar,b.label,b.engine,b.w.status]);
      if(node.dataset.person!==key||!node.querySelector('.swPortrait')){
        node.querySelector('.swPortrait')?.remove();
        node.firstChild.after(portrait(b));
        node.dataset.person=key;
      }
      if(node.title!==b.info)node.title=b.info;
      node.setAttribute('aria-label',b.info);
    }
  }
  // Easelbot rebuilds tags on viewport changes and WebGL context loss.
  const observer=new MutationObserver(decorate);
  observer.observe(stage,{childList:true,subtree:true});
  function teamList(row,people,total,single){
    const section=el('section','');
    const header=el('button','swRoomLink');
    const count=people.length<total?people.length+' / '+total:String(total);
    header.append(el('b','',title(row)),el('span','',count+(single?'':' ↗')));
    header.onclick=()=>single?inspect(row,people[0].index):zoom(row.key);
    section.append(header);
    for(const b of people){
      const btn=el('button','swPerson');
      btn.dataset.person=b.id;btn.title=b.info;
      const lines=el('span','swLines');
      const name=el('b','',b.delegated?'via '+b.label:b.label);
      const meta=[b.statusText];
      if(b.label!==b.engine&&!b.label.startsWith(b.engine+' · '))meta.push(b.engine);
      if(b.w.child_count)meta.push(b.w.child_count+(b.w.child_count===1?' subagent':' subagents'));
      lines.append(name,el('span','swTask',b.line),el('small','',meta.join(' · ')));
      btn.append(portrait(b),lines);
      btn.onclick=()=>inspect(row,b.index);
      section.append(btn);
    }
    return section;
  }
  function draw(){
    const counts={all:0,active:0,attention:0};
    const available=groups.map(row=>{
      const people=[];
      row.workers.forEach((w,index)=>{
        const priority=rank(w.status);
        counts.all++;if(priority===0)counts.active++;if(priority===1)counts.attention++;
        if(mode==='all'||priority===(mode==='active'?0:1))people.push({w,index,priority});
      });
      return {row,people:people.sort((a,b)=>a.priority-b.priority)};
    }).filter(g=>g.people.length).sort((a,b)=>a.people[0].priority-b.people[0].priority);
    for(const btn of $('swOfficeModes').children){
      const k=btn.dataset.mode;
      btn.textContent=modes[k]+' '+counts[k];
      btn.setAttribute('aria-pressed',String(mode===k));
    }
    if(!available.some(g=>g.row.key===focus))focus='';
    const single=!!focus||available.length===1;
    const current=available.find(g=>g.row.key===focus)||available[0];
    const total=single?current.people.length:available.length;
    const size=single?8:2, pages=Math.max(1,Math.ceil(total/size));
    page=Math.max(0,Math.min(pages-1,page));
    const start=page*size;
    const shown=single?[current]:available.slice(start,start+size);
    selector.replaceChildren(new Option(text('Alle swarms','All swarms'),''),...available.map(g=>new Option(title(g.row),g.row.key)));
    selector.value=focus;
    selector.hidden=available.length<2;
    prev.disabled=!page;next.disabled=page+1>=pages;
    prev.hidden=next.hidden=$('swPage').hidden=pages===1;
    $('swPage').textContent=(page+1)+' / '+pages;
    $('swCaption').textContent=total?(start+1)+'–'+Math.min(start+size,total)+' / '+total+(single?' agents':' swarms')+
      ' · '+(single?text('Klik op een agent voor details','Select an agent for details'):text('Kies een ruimte om in te zoomen','Select a room to zoom in')):
      text('Geen agents met deze status','No agents with this status');
    const scroll=roster.scrollTop,previous=roster.contains(document.activeElement)?document.activeElement.dataset.person:null;
    roster.replaceChildren();
    boards=new Map();
    const list=[];
    for(const {row,people} of shown){
      const part=single?people.slice(start,start+size):people.slice(0,4);
      const room=part.map(({w,index})=>person(row,w,index));
      for(const b of room)boards.set(b.id,b);
      const lead=room[0];
      lead.team=room.slice(1).map(b=>({id:b.id,name:b.label,board:b.id,at:1,state:({working:'run',failed:'failed',done:'in'})[b.status]||'idle'}));
      list.push(lead);
      roster.append(teamList(row,room,people.length,single));
    }
    root.classList.toggle('swPods',shown.length>1);
    root.querySelector('.swFloor').hidden=!list.length;
    if(!list.length){scene?.close();scene=null;return;}
    if(previous)Array.from(roster.querySelectorAll('.swPerson')).find(n=>n.dataset.person===previous)?.focus({preventScroll:true});
    roster.scrollTop=scroll;
    const cfg={b:single?list[0]:null,list,boards,dark:document.documentElement.matches('.dark,[data-theme="dark"]'),
      go:id=>{const b=boards.get(id);if(b)single?inspect(b.row,b.index):zoom(b.row.key);}};
    if(scene)scene.update(cfg);else scene=window.SwarmOffice.open(stage,cfg);
    decorate();
  }
  return {
    name(row,w){return catalog.get(w.bot_profile||w.profile||row.profile)?.name;},
    update(list){groups=list;draw();profiles();},
    close(){closed=true;observer.disconnect();scene?.close();roster.replaceChildren();stage.replaceChildren();
      root.replaceChildren(stage,roster);root.hidden=true;}
  };
};
