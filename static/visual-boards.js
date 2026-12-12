// Fixed local renderers in a sandbox. Only the displayed projection is sent.
(function(){
  'use strict';
  const t=(nl,en)=>document.documentElement.lang?.startsWith('en')?en:nl;
  const text=v=>typeof v==='string'?v.trim().slice(0,600):'';
  const join=(...args)=>args.map(text).filter(Boolean).join(' · ');
  const frames=new WeakMap();
  const types=new Set(['chart','table','checklist','kpis','stat','progress','steps','timeline','calculator','callout','text','heading','flow','heatmap','form','actions','bar','badge','divider']);
  const fences=new Set(['genui','archify','visualize']);
  function parse(kind,source){
    if(!fences.has(kind)||source.length>96000)return null;
    try{
      const data=JSON.parse(source);
      if(kind==='genui'){
        const blocks=Array.isArray(data)?data:data.blocks;
        if(!Array.isArray(blocks)||!blocks.length||blocks.length>32||blocks.some(b=>!types.has(b?.type)))return null;
        return {blocks,title:text(data.title)};
      }
      if(kind==='archify'){
        if(data.diagram_type!=='workflow'||!Array.isArray(data.nodes)||!Array.isArray(data.edges)||!Array.isArray(data.lanes))return null;
        return {workflow:data,title:text(data.meta?.title)};
      }
      const items=data.steps.slice(0,80).map(it=>({title:text(it.title),text:text(it.text)})).filter(it=>it.title);
      return items.length?{title:text(data.title),views:[{label:text(data.title)||t('Uitleg','Explanation'),items,process:true}]}:null;
    }catch(_){return null;}
  }
  function el(tag,cls,label){
    const node=document.createElement(tag);node.className=cls||'';
    if(label)node.textContent=label;
    return node;
  }
  // Keep only checkbox indices, per actor, tab, transcript location and exact board.
  function tickStore(host,spec){
    const actor=window.__GOV_ME__?.email;
    const session=typeof S!=='undefined'&&S.session?.session_id;
    if(!actor||!session||!spec.blocks?.some(b=>b.type==='checklist'))return '';
    let hash=2166136261;
    const pos=host.closest('[data-msg-idx]')?.dataset.msgIdx;
    const block=host.closest('.iui-block');
    const order=Array.from(host.closest('.assistant-turn')?.querySelectorAll('.iui-block')||[]).indexOf(block);
    for(const c of JSON.stringify([actor,session,pos,order,spec]))hash=Math.imul(hash^c.charCodeAt(0),16777619);
    const key='sp-checklist-'+(hash>>>0);
    try{spec.ticks=JSON.parse(sessionStorage.getItem(key))||{};}catch(_){spec.ticks={};}
    return key;
  }
  function mount(host,spec,chat){
    const frame=el('iframe','sp-vis-frame');
    frame.title=spec.title||t('Interactieve weergave','Interactive view');
    frame.sandbox='allow-scripts';
    frame.referrerPolicy='no-referrer';
    frame.loading='lazy';
    frame.src='/static/visual-board.html';
    const bar=el('div','sp-vis-bar');
    const expand=el('button','sm-btn',t('Vergroten','Expand'));
    expand.type='button';
    expand.onclick=()=>host.requestFullscreen?.().catch(()=>{});
    bar.append(el('strong','',frame.title),expand);
    host.append(bar,frame);
    frames.set(frame,{host,chat,store:chat&&tickStore(host,spec),spec});
    frame.onload=()=>{
      // Never replay the board to a subsequent navigation.
      frame.onload=null;
      if(!frame.isConnected)return;
      const dark=document.documentElement.classList.contains('dark')||document.documentElement.dataset.theme==='dark';
      frame.contentWindow.postMessage({channel:'sp-draw',spec,dark,lang:t('nl','en')},'*');
    };
  }
  window.addEventListener('message',e=>{
    if(e.origin!=='null'||e.data?.channel!=='sp-visual')return;
    const frame=Array.from(document.querySelectorAll('iframe.sp-vis-frame')).find(node=>node.contentWindow===e.source);
    const entry=frames.get(frame);
    if(!entry)return;
    const {host,chat}=entry,{key,value}=e.data;
    if(key==='height'&&Number.isFinite(value)&&value>0){
      const messages=chat&&document.getElementById('messages');
      const pinned=messages&&messages.scrollHeight-messages.clientHeight-messages.scrollTop<35;
      frame.style.height=Math.max(100,Math.min(720,Math.ceil(value)+2))+'px';
      if(pinned&&typeof _setMessageScrollToBottom==='function')_setMessageScrollToBottom();
    }
    if(key==='ticks'&&entry.store&&typeof value?.path==='string'&&value.path.length<32&&
        /^[0-9.]+$/.test(value.path)&&Array.isArray(value.next)&&value.next.length<=256&&value.next.every(Number.isInteger)){
      entry.spec.ticks[value.path]=value.next;
      try{sessionStorage.setItem(entry.store,JSON.stringify(entry.spec.ticks));}catch(_){}
    }
    if(key!=='draft'||!chat||!text(value))return;
    // User review is outside the frame. Never send or replace an existing draft.
    host.querySelector('.sp-vis-draft')?.remove();
    const row=el('div','sp-vis-draft');
    const use=el('button','sm-btn',t('Als concept invoegen','Insert draft'));
    use.type='button';
    use.onclick=()=>{
      const box=document.getElementById('msg');
      if(!box||box.value.trim()){use.textContent=t('Maak het invoerveld eerst leeg','Clear the composer first');return;}
      box.value=text(value);box.dispatchEvent(new Event('input',{bubbles:true}));box.focus();row.remove();
    };
    row.append(el('span','',text(value)),use);host.append(row);
  });
  function renderChat(block,kind){
    const spec=parse(kind,block.textContent||'');
    if(!spec||!block.closest('.assistant-turn,.msg-row[data-role="assistant"]'))return false;
    const card=el('section','sp-vis');block.replaceChildren(card);
    mount(card,spec,true);return true;
  }
  function studio(anchor,title,views){
    const available=views.filter(v=>v.items.length);
    if(!anchor||!available.length)return;
    const panel=el('details','sp-vis');
    const summary=el('summary','',title);
    panel.append(summary);
    panel.ontoggle=()=>{
      if(!panel.open||panel.querySelector('iframe'))return;
      mount(panel,{title,views:available},false);
    };
    anchor.before(panel);
  }
  function useCase(host,doc){
    const anchor=host?.firstElementChild;
    const phase=doc.phase||'discover';
    if(phase==='discover'){
      const opts=doc.opportunities||[];
      const items=opts.flatMap(o=>(o.solutions||[]).map(s=>({title:text(s.title),group:text(o.title),
        text:join(s.how,s.test),impact:s.impact,effort:s.effort})));
      studio(anchor,t('Quickscan verkennen','Explore quick scan'),[
        {label:t('Oplossingen','Solutions'),items},
        {label:t('Knelpunten','Bottlenecks'),items:opts.map(o=>({title:text(o.title),text:join(o.evidence,o.cause),group:text(o.goal)}))}]);
    }else if(phase==='design'){
      const lane=(label,steps)=>({label,process:true,items:(steps||[]).map(s=>({title:text(s.step),
        group:join(s.actor,s.minutes!=null?s.minutes+' min':''),text:join(s.pain,s.note,(s.tools||[]).join(', '))}))});
      studio(anchor,t('Proces stap voor stap','Walk through the process'),[
        lane(t('Huidig','Current'),doc.process?.as_is),lane(t('Voorgesteld','Proposed'),doc.process?.to_be)]);
    }
  }
  function list(anchor,rows,roadmap,group){
    const title=roadmap?t('Roadmap verkennen','Explore roadmap'):t('Prioriteiten vergelijken','Compare priorities');
    studio(anchor,title,[{label:title,roadmap,items:rows.map(r=>({
      title:text(r.title),text:join(r.pain||r.why,r.how),group:text(group(r)),impact:r.impact,effort:r.effort,
      start:text(r.plan?.start||r.start),end:text(r.plan?.end||r.end)
    }))}]);
  }
  window.SPVisualBoards={useCase,list,renderChat,accepts:(k,c)=>!!parse(k,c)};
})();
