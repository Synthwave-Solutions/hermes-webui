// One call at a time, scoped to the launching module. The browser only edits
// drafts after review. It never executes provider tool calls.
(() => {
  'use strict';
  let current = null;
  const en = () => document.documentElement.lang?.startsWith('en');
  const tr = (nl, english) => en() ? english : nl;
  const panel = () => typeof _currentPanel === 'string' ? _currentPanel : '';
  const owner = () => JSON.stringify([window.__GOV_ME__?.email,typeof S!=='undefined' && S.activeProfile]);
  const post = (url, body, extra={}) => api(url,{method:'POST',body:JSON.stringify(body),retries:0,...extra});
  const label = {
    title:'Titel', summary:'Samenvatting', steps:'Stappen', text:'Instructie', actor:'Rol',
    name:'Naam', sector:'Sector', description:'Beschrijving', goals:'Doelen', goal:'Doel', kpi:'KPI',
    system_prompt:'Instructies', tools:'Hulpmiddelen', tasks:'Taken', opportunities:'AI-kansen',
    cadence:'Frequentie', minutes:'Minuten', systems:'Systemen', result:'Resultaat',
    nodes:'Playbooks', edges:'Verbindingen', from:'Van', to:'Naar', label:'Voorwaarde'
  };
  function format(obj, depth=0) {
    if (typeof obj !== 'object' || obj === null) return String(obj ?? '');
    return Object.entries(obj).map(([k,v]) => {
      const key = Array.isArray(obj) ? Number(k)+1+'.' : (en() ? k.replaceAll('_',' ') : label[k] || k);
      return '  '.repeat(depth)+key+' '+(typeof v==='object'?'\n':'')+format(v,depth+1);
    }).join('\n');
  }
  function focus(){
    if(!current)return;
    if(current.box.classList.contains('folded'))current.box.querySelector('[data-ml=fold]').click();
    current.box.focus();
  }
  function end(){
    const c=current;
    if(!c)return;
    current=null;
    clearInterval(c.guard);
    clearTimeout(c.nudge);
    c.voice?.stop();
    c.silent?.close().catch(()=>{});
    if(c.reading)window.speechSynthesis?.cancel();
    c.box.remove();
    if(c.anchor?.isConnected)c.anchor.focus({preventScroll:true});
  }
  function start({mode,title,context='',anchor,apply,listen=false}){
    if(current){
      if(current.listen && listen && (current.title!==title || current.context!==context))end();
      else {focus();return;}
    }
    if(window.synPulseVoice?.state && window.synPulseVoice.state!=='off'){
      showToast(tr('Beëindig eerst je huidige gesprek.','End the current call first.'));return;
    }
    const box=document.createElement('aside');
    box.className='sp-module-live';box.tabIndex=-1;
    box.setAttribute('aria-label','SynthPulse Live');
    box.innerHTML=`
      <header><span class="ml-signal" aria-hidden="true">▂▅▇▃</span><strong></strong>
        <button data-ml="fold" aria-expanded="true">−</button>
        <button data-ml="end">${tr('Stoppen','End')}</button></header>
      <div class="ml-info" role="status"></div>
      <div class="ml-body">
        <video playsinline muted hidden></video>
        <p class="ml-text"></p>
        <div class="ml-tools" hidden>
          <button data-ml="mic"></button><button data-ml="interrupt">${tr('Onderbreek','Interrupt')}</button>
          <button data-ml="camera"></button><button data-ml="screen"></button>
        </div>
        <button data-ml="sound" hidden>▶ ${tr('Geluid aan','Enable audio')}</button>
        <p class="ml-notice"></p>
        <div class="ml-work" aria-live="polite" hidden></div>
        <button data-ml="draft" hidden>${tr('Maak concept','Create draft')}</button>
        <details hidden><summary>${tr('Controleer concept','Review proposal')}</summary>
          <pre></pre><button data-ml="apply">${tr('Overnemen in editor','Apply in editor')}</button>
        </details>
        <small>${tr('GPT-Live 1.2 · Gedeeld beeld gaat ook bij een gedempte microfoon naar OpenAI.','GPT-Live 1.2 · Shared video goes to OpenAI even when muted.')}</small>
      </div>`;
    const q=s=>box.querySelector(s), btn=name=>q('[data-ml="'+name+'"]');
    for(const button of box.querySelectorAll('button'))button.type='button';
    q('strong').textContent=title || 'SynthPulse Live';
    const c=current={box,anchor,listen,title,context,owner:owner(),panel:panel()};
    const valid=()=>current===c && c.owner===owner() && panel()===c.panel && (!anchor||anchor.isConnected);
    const info=s=>q('.ml-info').textContent=s;
    const notice=s=>q('.ml-notice').textContent=s;
    const preview=q('video'), audio=document.createElement('audio');
    audio.autoplay=true;preview.muted=true;
    const play=()=>audio.play().then(()=>{btn('sound').hidden=true;}).catch(()=>{btn('sound').hidden=false;});
    btn('sound').onclick=play;
    btn('end').onclick=end;
    btn('fold').title=tr('Verkleinen of uitklappen','Minimize or expand');
    btn('fold').onclick=()=>{
      if(c.voice?.visual)return;
      const folded=box.classList.toggle('folded');
      btn('fold').textContent=folded?'+':'−';
      btn('fold').setAttribute('aria-expanded',String(!folded));
    };
    document.body.append(box);box.focus({preventScroll:true});
    info(tr('Verbinden…','Connecting…'));
    c.guard=setInterval(()=>{if(!valid()&&current===c)end();},300);
    let voice, proposal, started=false, heard=false;
    const media=()=>navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true}});
    const showProposal=p=>{
      if(!apply||!valid()||!p?.draft||p.id===proposal?.id)return;
      proposal=p;
      q('pre').textContent=format(p.draft);
      q('details').hidden=false;
      q('details').open=false;
      notice(tr('Je concept staat klaar voor controle. Er is nog niets opgeslagen.','Review the draft below. Nothing has been saved.'));
      if(box.classList.contains('folded'))btn('fold').click();
    };
    btn('apply').onclick=()=>{
      if(!valid()||!proposal)return;
      try{
        if(apply(proposal.draft)===false)throw Error(tr('De editor is veranderd. Start opnieuw.','Editor changed. Start again.'));
        end();
        showToast(tr('Concept overgenomen. Controleer het en sla zelf op.','Draft applied. Review and save it in the editor.'));
      }catch(e){notice(e.message);}
    };
    btn('draft').onclick=()=>{
      if(!voice?.liveReady)return;
      btn('draft').disabled=true;
      setTimeout(()=>{btn('draft').disabled=false;},5000);
      voice.emit({type:'response.item.create',event_id:crypto.randomUUID(),item:{
        type:'message',role:'user',content:[{type:'input_text',
          text:'Create the draft now using propose_draft. Use confirmed facts from this interview and demonstration. Leave unknown fields blank.'}]}});
      voice.emit({type:'response.create',event_id:crypto.randomUUID()});
      notice(tr('Concept aangevraagd. Je kunt ondertussen verder praten.','Draft requested. Keep talking while it is prepared.'));
    };
    const micOff=tr('Microfoon uit','Mic off'), micOn=tr('Microfoon aan','Mic on');
    function update(state,muted){
      if(!valid()||c.reading)return;
      if(state==='off'&&!started)return;
      if(state==='off'&&c.silent){c.silent.close().catch(()=>{});c.silent=null;}
      const ready=state!=='off'&&state!=='connecting';
      q('.ml-tools').hidden=!ready;
      btn('draft').hidden=!apply||!ready;
      btn('mic').textContent=muted?micOn:micOff;
      btn('mic').setAttribute('aria-pressed',String(!muted));
      const sharing=voice.visual?.kind;
      for(const name of ['camera','screen']){
        const b=btn(name);
        b.hidden=voice.video?.currentDirection!=='sendonly'||(name==='screen'&&!navigator.mediaDevices?.getDisplayMedia);
        b.textContent=t('voice_workspace_'+(sharing===name?'stop_':'')+name);
        b.setAttribute('aria-pressed',String(sharing===name));
      }
      const stateLabel=state==='off'?tr('Gesprek beëindigd','Call ended'):t('voice_workspace_'+state);
      info([stateLabel,ready&&muted&&state!=='muted'?micOff:'',sharing?tr('● Beeld delen','● Sharing video'):''].filter(Boolean).join(' · '));
      btn('fold').disabled=!!sharing;
      if(ready&&!started){
        started=true;
        c.nudge=setTimeout(()=>{
          if(valid()&&!heard&&!voice.modelSpeaking&&voice.liveReady)voice.emit({type:'session.instructions.append',
            event_id:crypto.randomUUID(),delegation_id:null,content:'Begin speaking now as instructed for this session.'});
        },6000);
      }
    }
    let workKey;
    function showWork(tasks){
      if(!valid()||mode!=='scout')return;
      const key=JSON.stringify(tasks);
      if(key===workKey)return;
      workKey=key;
      const list=q('.ml-work');
      list.hidden=!tasks.length;
      list.replaceChildren();
      for(const task of tasks){
        const row=document.createElement('section'), heading=document.createElement('b');
        const status=['starting','running','done','waiting_approval','waiting_input','error'].includes(task.status)?task.status:'unknown';
        heading.textContent='Super Agent · '+t('voice_workspace_task_'+status);
        const description=document.createElement('p');
        description.textContent=String(task.error||task.result||task.title||'').slice(0,350);
        row.append(heading,description);
        if(task.session_id && /^[a-zA-Z0-9_-]+$/.test(task.session_id)){
          const link=document.createElement('a');
          link.href=new URL('session/'+task.session_id,document.baseURI).href;
          link.target='_blank';link.rel='noopener';
          link.textContent=tr('Open werkchat ↗','Open work chat ↗');
          row.append(link);
        }
        list.append(row);
      }
    }
    function fallback(){
      if(!valid()||c.reading)return;
      if(c.silent){c.silent.close().catch(()=>{});c.silent=null;}
      if(!listen||heard||!window.speechSynthesis||!window.SpeechSynthesisUtterance){
        info(tr('Live is niet beschikbaar.','Live is unavailable.'));
        return;
      }
      const synth=window.speechSynthesis;
      const local=synth.getVoices().find(v=>v.localService&&v.lang.toLowerCase().startsWith(en()?'en':'nl'));
      if(!local){info(tr('Geen lokale voorleesstem beschikbaar.','No local reading voice available.'));return;}
      c.reading=true;
      voice?.stop();
      q('.ml-tools').hidden=true;q('small').hidden=true;
      info(tr('Lokaal voorlezen · gesprek niet beschikbaar','Local readout · conversation unavailable'));
      const parts=String(context).replace(/!?\[([^\]]*)\]\([^)]+\)/g,'$1').replace(/[*#`]/g,'').match(/[\s\S]{1,190}(?:\s|$)|[\s\S]{1,190}/g)||[];
      function next(){
        if(!valid())return;
        if(!parts.length){info(tr('Voorgelezen','Finished reading'));return;}
        const utterance=new SpeechSynthesisUtterance(parts.shift());
        utterance.voice=local;utterance.lang=local.lang;utterance.onend=next;
        utterance.onerror=()=>info(tr('Voorlezen gestopt','Readout stopped'));
        synth.speak(utterance);
      }
      next();
    }
    // A listener can join without granting microphone access. A silent track
    // negotiates two-way audio so the mic can be attached without reconnecting.
    async function initialMedia(){
      if(!listen)return media();
      const grant=await navigator.permissions?.query?.({name:'microphone'}).catch(()=>null);
      if(!valid())throw Error();
      if(grant?.state==='granted'){
        try{return await media();}catch{/* use listen-only mode */}
      }
      c.silent=new AudioContext();
      const output=c.silent.createMediaStreamDestination();
      const silence=c.silent.createConstantSource();
      silence.offset.value=0;silence.connect(output);silence.start();
      return output.stream;
    }
    btn('mic').onclick=async()=>{
      if(!valid()||!voice.liveReady)return;
      if(!c.silent){voice.mic(voice.muted);return;}
      const button=btn('mic');button.disabled=true;
      let stream;
      try{
        stream=await media();
        if(!valid()||!voice.liveReady)throw Error();
        const sender=voice.pc.getSenders().find(s=>s.track?.kind==='audio');
        await sender.replaceTrack(stream.getAudioTracks()[0]);
        if(!valid()||!voice.liveReady)throw Error();
        voice.media.getTracks().forEach(t=>t.stop());
        voice.media=stream;
        c.silent.close().catch(()=>{});c.silent=null;
        voice.mic(true);notice('');
      }catch{
        stream?.getTracks().forEach(t=>t.stop());
        notice(tr('Geen microfoontoegang. Je kunt blijven luisteren.','No microphone access. You can keep listening.'));
      }finally{button.disabled=false;}
    };
    btn('interrupt').onclick=()=>{clearTimeout(c.nudge);voice.interrupt();};
    for(const kind of ['camera','screen'])btn(kind).onclick=()=>voice.share(kind);
    async function connect(){
      try{
        const cap=await api('/api/voice/realtime/capability',{retries:0,timeoutToast:false});
        if(!valid())return;
        if(!cap.live_model||(apply&&!cap.studio_live)||!window.RTCPeerConnection||!window.isSecureContext)return fallback();
        const reference=String(title||'').slice(0,200)+'\n'+String(context);
        if(reference.length>40000){
          if(mode==='scout')return fallback();
          notice(tr('Alleen het eerste deel van de context past in dit gesprek.','Only the first part of the context fits in this call.'));
        }
        const data=await post('/api/session/new',{});
        if(!valid())return;
        const sid=data.session?.session_id;
        if(!sid)throw Error();
        voice=c.voice=new SynPulseVoice({
          current:()=>valid()?sid:null,listenOnly:()=>!!c.silent,media:initialMedia,peer:()=>new RTCPeerConnection(),
          connect:(_,sdp)=>post('/api/voice/realtime/call',{session_id:sid,sdp,model:cap.live_model,
            surface:'module',mode,context:reference.slice(0,40000),language:en()?'en':'nl'}),
          snapshot:id=>api('/api/voice/realtime/status?voice_id='+encodeURIComponent(id),{retries:0,timeoutToast:false}),
          end:voice_id=>post('/api/voice/realtime/end',{voice_id},{keepalive:true,timeoutToast:false}),
          status:update,proposal:showProposal,tasks:showWork,
          error:()=>{if(!started)fallback();else notice(tr('Verbinding onderbroken.','Connection interrupted.'));},
          transcript:entries=>{
            if(!entries.length)return;
            heard=true;q('.ml-text').textContent=entries.at(-1).text.slice(-360);
          },
          audio:stream=>{audio.srcObject=stream;void play();},silence(){},
          release:()=>{audio.pause();audio.srcObject=null;},
          capture:kind=>kind==='screen'?navigator.mediaDevices.getDisplayMedia({video:true,audio:false}):
            navigator.mediaDevices.getUserMedia({video:{width:{ideal:1280}},audio:false}),
          preview:stream=>{preview.hidden=false;preview.srcObject=stream;return preview.play();},
          clearPreview:()=>{preview.pause();preview.srcObject=null;preview.hidden=true;},
          visualError:key=>notice(t('voice_workspace_'+key))
        });
        await voice.start(sid,{live:true,listen:true});
        if(valid()&&c.silent){
          voice.mic(false);
          notice(tr('Zet je microfoon aan om mee te praten.','Turn on your microphone to join in.'));
        }
      }catch{fallback();}
    }
    return connect();
  }
  function progress(anchor, text){
    if(current?.anchor===anchor && current?.voice?.liveReady)current.voice.liveContext(text);
  }
  window.SPLive={start,focus,end,progress,get active(){return !!current;}};
  window.addEventListener('pagehide',end);
})();
