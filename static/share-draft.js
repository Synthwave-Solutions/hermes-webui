// Android's explicit "Open as draft" handoff. The fragment never enters HTTP
// query logs; this script treats the shared content as literal, unsent text.
(function(){
  if(typeof window==='undefined'||typeof document==='undefined'||window!==window.top)return;
  const initial=new URL(window.location.href);
  if(initial.searchParams.get('action')!=='new-chat'||initial.searchParams.has('session')||initial.searchParams.has('session_id')||initial.pathname.includes('/session/'))return;
  if(!initial.hash.startsWith('#share='))return;
  const encoded=initial.hash.slice(7);
  // Remove private shared content from the current history entry immediately.
  initial.hash='';window.history.replaceState(window.history.state,'',initial);
  let shared=null,invalid=false;
  try{
    shared=decodeURIComponent(encoded);
    invalid=!shared.trim()||shared.length>8000||encoded.includes('&')||['q','prompt','send','voice'].some(key=>initial.searchParams.has(key));
  }catch(_){invalid=true;}
  let consumed=false,exited=false;
  const localized=(nl,en)=>document.documentElement?.lang?.startsWith('nl')?nl:en;
  const notice=(nl,en)=>{if(typeof showToast==='function')showToast(localized(nl,en));};
  const sid=()=>typeof S!=='undefined'?S.session?.session_id:null;
  async function applySharedDraft(){
    window.removeEventListener('synpulse:boot-ready',applySharedDraft);
    if(consumed||exited)return;
    consumed=true;
    if(invalid){notice('De gedeelde tekst is leeg, ongeldig of langer dan 8000 tekens.','Shared text is empty, invalid or longer than 8000 characters.');shared=null;return;}
    const target=sid();
    if(!target){shared=null;return;}
    if(typeof switchPanel==='function')await switchPanel('chat');
    if(exited||sid()!==target){shared=null;return;}
    const input=document.getElementById('msg');
    const files=typeof S!=='undefined'&&Array.isArray(S.pendingFiles)?S.pendingFiles:[];
    if(!input||input.value||files.length){
      notice('Je bestaande concept is behouden; de gedeelde tekst is niet ingevoegd.','Your existing draft was kept; shared text was not inserted.');shared=null;return;
    }
    // Reuse the normal draft UI helper, without dispatching input/submit events.
    // Deliberately do not save a server draft or interpret commands/HTML here.
    if(typeof _applyComposerPrefillOnBoot==='function')await _applyComposerPrefillOnBoot({hasText:true,text:shared});
    else{
      input.value=shared;
      if(typeof autoResize==='function')autoResize();
      if(typeof updateSendBtn==='function')updateSendBtn();
      input.focus?.();
    }
    shared=null;
    notice('Als concept geopend. Controleer de tekst en verstuur zelf.','Opened as a draft. Review the text and send it yourself.');
  }
  window.addEventListener('pagehide',()=>{exited=true;shared=null;window.removeEventListener('synpulse:boot-ready',applySharedDraft);},{once:true});
  if(typeof S!=='undefined'&&S._bootReady)void applySharedDraft();
  else window.addEventListener('synpulse:boot-ready',applySharedDraft,{once:true});
})();
