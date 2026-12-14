// My connections (Settings > My connections): which of the caller's own
// connections exist and whether each one works right now. The server runs the
// install's probes for the signed-in user only (GET /api/connections/status).
(function(){
  'use strict';
  const STATUS_KEYS={ok:'connections_status_ok',fail:'connections_status_fail',not_configured:'connections_status_not_configured',timeout:'connections_status_timeout'};
  let loading=false;

  function tr(key,...args){return typeof t==='function'?t(key,...args):key;}
  function escHtml(value){
    return String(value==null?'':value).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  }
  function uiLang(){
    const code=(typeof _localeCode==='string'&&_localeCode)||document.documentElement.lang||'nl';
    return String(code).toLowerCase().startsWith('en')?'en':'nl';
  }
  function checkedAt(seconds){
    if(!seconds)return '';
    try{return new Date(seconds*1000).toLocaleTimeString(uiLang()==='en'?'en-GB':'nl-NL',{hour:'2-digit',minute:'2-digit',second:'2-digit'});}
    catch(_){return '';}
  }

  function renderItems(data){
    const items=Array.isArray(data&&data.items)?data.items:[];
    if(!items.length)return `<p class="conn-status-empty">${escHtml(tr('connections_empty'))}</p>`;
    return '<ul class="conn-status-list">'+items.map(item=>{
      const status=STATUS_KEYS[item.status]?item.status:'fail';
      const reason=item.reason?`<div class="conn-status-reason">${escHtml(item.reason)}</div>`:'';
      const hint=item.fix_hint?`<div class="conn-status-hint">${escHtml(item.fix_hint)}</div>`:'';
      return `<li class="conn-status-row" data-status="${status}">
        <span class="conn-status-dot" aria-hidden="true"></span>
        <div class="conn-status-body">
          <div class="conn-status-head"><span class="conn-status-label">${escHtml(item.label||item.id)}</span>
          <span class="conn-status-text">${escHtml(tr(STATUS_KEYS[status]))}</span></div>
          ${reason}${hint}
        </div>
      </li>`;
    }).join('')+'</ul>';
  }

  async function loadConnectionStatus(refresh){
    const box=document.getElementById('connectionStatusList');
    const summary=document.getElementById('connectionStatusSummary');
    const btn=document.getElementById('btnConnectionStatusRefresh');
    if(!box||loading)return;
    loading=true;
    if(btn)btn.disabled=true;
    box.setAttribute('aria-busy','true');
    if(summary)summary.textContent=tr('connections_checking');
    try{
      const query='lang='+uiLang()+(refresh?'&refresh=1':'');
      const data=await api('/api/connections/status?'+query,{timeoutMs:90000});
      box.innerHTML=renderItems(data);
      if(summary){
        const at=checkedAt(data&&data.checked_at);
        const parts=[];
        if(at&&(data.items||[]).length)parts.push(tr('connections_checked_at',at));
        if(data&&data.refresh_limited)parts.push(tr('connections_refresh_limited'));
        summary.textContent=parts.join(' ');
      }
    }catch(e){
      box.innerHTML=`<p class="conn-status-empty conn-status-error">${escHtml(tr('connections_load_failed')+(e&&e.message?e.message:String(e)))}</p>`;
      if(summary)summary.textContent='';
    }finally{
      box.removeAttribute('aria-busy');
      if(btn)btn.disabled=false;
      loading=false;
    }
  }

  window.loadConnectionStatus=loadConnectionStatus;
})();
