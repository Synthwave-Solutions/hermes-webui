/* One screen dock per chat, outside the transcript HTML cache. Only the
   local, authenticated viewer can be mounted; messages never supply HTML. */
(function(){
  'use strict';
  const byId=id=>document.getElementById(id);
  const viewerPath='/static/bot-screens.html';
  const sid=()=>typeof S==='undefined' ? null : S.session?.session_id;
  let owner=null, dismissed='', catalog=new Set();
  function currentBot(){
    if(typeof S==='undefined') return 'default';
    const active=window.groupRouting?.workingState?.(sid())?.bot;
    if(active) return active;
    const history=S.messages||[];
    for(let i=history.length-1;i>=0;i--){
      if(history[i]?.role==='assistant' && history[i].bot_profile) return history[i].bot_profile;
    }
    const session=S.session;
    return session?.default_bot || (session?.bot_participants?.length===1 && session.bot_participants[0])
      || session?.profile || S.activeProfile || 'default';
  }
  function frame(id,bot){
    const node=document.createElement('iframe');
    node.id=id;
    node.title='Bot Screen · '+bot;
    node.allowFullscreen=true;
    node.src=viewerPath+'?'+new URLSearchParams({embedded:'1',bot});
    return node;
  }
  function close(){
    const dock=byId('chatScreenDock');
    if(!dock) return;
    byId('chatScreenFrame')?.remove();
    dock.hidden=true;
    byId('chatScreenButton')?.setAttribute('aria-expanded','false');
  }
  function reset(){
    close();owner=null;dismissed='';
  }
  function sync(){
    if(owner!==sid()){ reset();owner=sid(); }
    const button=byId('chatScreenButton');
    if(button)button.hidden=!screens.available||!owner;
    const link=byId('btnBotScreens');
    if(link && screens.available){
      const target=viewerPath+'?'+new URLSearchParams({bot:currentBot()});
      if(link.getAttribute('href')!==target)link.href=target;
    }
  }
  function open(bot,automatic=false){
    sync();
    const dock=byId('chatScreenDock');
    if(!dock||!screens.available||!owner) return;
    if(automatic && !catalog.has(bot)) return;
    const existing=byId('chatScreenFrame');
    const selector=existing?.contentDocument?.getElementById('bot');
    const selected=selector?.value || existing?.dataset.bot;
    if(existing && selected!==bot){
      // A disabled selector indicates a private takeover or pending action.
      // Keep that session intact, including while its confirmation is open.
      if(selector?.disabled || existing.contentDocument?.body?.classList.contains('controlling')){
        dock.scrollIntoView({block:'end'});
        return;
      }
      close();
    }
    if(!existing || selected!==bot){
      const viewer=frame('chatScreenFrame',bot);
      viewer.dataset.bot=bot;
      dock.append(viewer);
    }
    dock.hidden=false;
    byId('chatScreenButton')?.setAttribute('aria-expanded','true');
    if(!automatic || (typeof _scrollPinned!=='undefined' && _scrollPinned)){
      dock.scrollIntoView({block:'end'});
    }
  }
  function decorate(){
    const inner=byId('msgInner');
    if(!inner||!sid()||typeof S==='undefined')return;
    if(typeof _loadingSessionId!=='undefined' && _loadingSessionId && _loadingSessionId!==sid()) return;
    sync();
    const messages=S.messages||[];
    for(const a of inner.querySelectorAll('.assistant-turn a[href*="bot-screens.html"]')){
      let url;
      try{url=new URL(a.href,location.href);}catch(_){continue;}
      if(url.origin!==location.origin || url.pathname!==viewerPath || a.closest('pre,code')) continue;
      const index=Number(a.closest('[data-msg-idx]')?.dataset.msgIdx);
      const message=messages[index];
      if(message?.role!=='assistant') continue;
      // The server stamps the actual responder on each group-chat turn.
      // An older reply must never inherit the last speaker of a newer turn.
      const session=S.session;
      const participants=session.bot_participants;
      const singleBot=participants?.length===1 ? participants[0] : !participants?.length && session.profile;
      const bot=message.bot_profile || singleBot || url.searchParams.get('bot') || session.profile;
      if(!/^[a-z0-9][a-z0-9_-]{0,63}$/.test(bot||'')) continue;
      const target=viewerPath+'?'+new URLSearchParams({bot});
      if(a.getAttribute('href')!==target)a.href=target;
      if(a.dataset.chatScreen!==bot)a.dataset.chatScreen=bot;
      const label=t('bot_screen_open')+' · '+bot;
      if(a.textContent!==label)a.textContent=label;
      const key=index+':'+bot;
      if(index===messages.length-1 && key!==dismissed && !S.busy){
        open(bot,true);
        if(catalog.has(bot)) dismissed=key;
      }
    }
  }
  const screens=window.SynthPulseBotScreens={
    available:false, sync, reset, decorate,
    mount(){
      const panel=byId('workspaceScreensPanel');
      if(!this.available||!panel||panel.firstElementChild)return;
      panel.append(frame('workspaceScreensFrame',currentBot()));
    }
  };
  document.addEventListener('click',e=>{
    const a=e.target.closest?.('#msgInner a[data-chat-screen]');
    if(!a||!screens.available||e.ctrlKey||e.metaKey||e.shiftKey||e.altKey) return;
    e.preventDefault();e.stopPropagation();open(a.dataset.chatScreen);
  },true);
  async function discover(){
    try{
      const r=await fetch('/api/bot-screen',{cache:'no-store'});
      const data=r.ok?await r.json():{};
      catalog=new Set((data.bots||[]).map(row=>row.id));
      screens.available=catalog.size>0;
      for(const id of ['btnBotScreens','workspaceScreensTab','chatScreenButton']){
        const node=byId(id);
        if(node){node.hidden=!screens.available;node.style.display=screens.available?'':'none';}
      }
      const button=byId('chatScreenButton');
      if(button)button.onclick=()=>byId('chatScreenDock').hidden?open(currentBot()):close();
      const hide=byId('chatScreenClose');
      if(hide)hide.onclick=close;
      if(!screens.available)reset();
      else{sync();decorate();}
      if(typeof syncWorkspacePanelUI==='function')syncWorkspacePanelUI();
    }catch(_){}
  }
  window.addEventListener('load',discover);
  window.addEventListener('synpulse:bot-updated',discover);
})();
