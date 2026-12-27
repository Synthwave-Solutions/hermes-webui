(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  document.querySelector('base').href = document.baseURI;
  const url = new URL(location.href);
  const routeSid = location.pathname.match(/\/session\/([^/]+)\/?$/)?.[1];
  const get = key => {try {return localStorage.getItem(key);} catch {return null;}};
  const save = (key,val) => {try {if(val)localStorage.setItem(key,val);else localStorage.removeItem(key);} catch {}};
  const shortcut=url.searchParams.get('shortcut');
  let sid = routeSid || '';
  let center, editingDecision=null, previousDraft='';
  let run = sid && get('watch-run:'+sid) || '', readyText = '';
  let view = 'home', busy = false, capture = null, captureSeq = 0, audioSeq = 0;
  let audio = null, utter = null, audioUrl = '', timer = null, recordingTimer = null, generation = 0;
  let selectedApp=null, editingVoice=false, composeFrom='home';
  let threadStreaming=false;
  let polling = false, serverStt = null, preferBrowser = false, recognitionFailed = false;
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  const isRecording = () => !!capture;
  $('autoRead').checked = get('watch-auto-read') !== 'off';
  function show(name) {
    if (view === name && !$(name).hidden) return;
    if(view==='finding' && name!=='finding')stopAudio();
    $('doneMark').classList.remove('fresh');
    if(view==='compose' && editingDecision && name!=='compose'){editingDecision=null;$('draft').value=previousDraft;}
    view=name;
    if(!['work','thread'].includes(name))closeFeed();
    $('face').dataset.view=name;
    $(name).dataset.enter = 'true';
    for(const section of document.querySelectorAll('#face > section')) section.hidden=section.id!==name;
    $('feedback').textContent=''; $('face').scrollTop=0;
    if(name==='home' && center)center.refresh();
    if(name==='thread') later(0);
    else if(!run) clearTimeout(timer);
    if(selectedApp&&['home','compose'].includes(name))$('feedback').textContent=selectedApp.name;
  }
  function work(title,note='',answer='') {
    const active = title === 'Aan het werk' && !!run;
    $('workDecision').hidden=title!=='Actie nodig';
    $('taskPanel').hidden = !active; $('workFollow').hidden=!active;
    if(!active) renderTasks([]);
    if(view==='home') setMic(busy ? 'Versturen…' : 'Spreek');
    $('doneMark').hidden=title!=='Klaar';
    $('state').textContent=title; $('note').textContent=note;
    const visibleAnswer=answer || (active && feedText) || '';
    $('answer').textContent=visibleAnswer; $('answer').hidden=!visibleAnswer;
    $('read').hidden=!answer; $('again').hidden=!!run || busy;
    $('openChat').hidden=!sid; if(sid)$('openChat').href=title==='Actie nodig'?fullUrl():library.threadUrl(sid); $('newChat').disabled=busy;
  }
  let lastTasks = '';
  function renderTasks(rows) {
    const sig=JSON.stringify(rows);
    if(sig===lastTasks) return;
    lastTasks=sig;
    const list=$('taskRows');
    list.replaceChildren();
    const marks={running:'●',completed:'✓',queued:'○',failed:'×',cancelled:'–'};
    const states={running:'Bezig',completed:'Klaar',queued:'Wacht',failed:'Mislukt',cancelled:'Gestopt'};
    const names={web_search:'Web doorzoeken',web_extract:'Pagina lezen',read_file:'Bestand lezen',
      write_file:'Bestand schrijven',terminal:'Terminal',todo:'Plan bijwerken',todo_list:'Plan bijwerken'};
    for(const task of rows){
      if(!marks[task.state] || !task.label)continue;
      const li=document.createElement('li'), symbol=document.createElement('span');
      const label=names[task.label] || task.label;
      li.className='task-'+task.state;li.setAttribute('aria-label',states[task.state]+'. '+label);
      symbol.className='mark';symbol.textContent=marks[task.state];symbol.setAttribute('aria-hidden','true');
      li.append(symbol,document.createTextNode(label));list.append(li);
    }
  }
  function fullUrl() {
    const u=new URL(sid?'session/'+encodeURIComponent(sid):'./', document.baseURI);u.searchParams.set('watch','0');return u.href;
  }
  function keepSession(id) {
    sid=id;save('hermes-webui-session',id);
    const u=new URL('session/'+encodeURIComponent(id),document.baseURI);u.searchParams.set('watch','1');
    history.replaceState(null,'',u);
  }
  async function api(path,{body,form,blob=false,keepalive=false,signal,headers:extra={}}={}) {
    const headers={'Accept':blob?'audio/*':'application/json',...extra};
    const init={credentials:'same-origin',cache:'no-store',headers,keepalive,signal};
    if(body || form) {
      init.method='POST'; headers['X-CSRF-Token']=window.watchCsrf;
      if(form) init.body=form;
      else {headers['Content-Type']='application/json';init.body=JSON.stringify(body);}
    }
    const res=await fetch(new URL('api/'+path,document.baseURI),init);
    if(!res.ok || res.redirected){
      const data=await res.json().catch(()=>({}));
      throw Object.assign(new Error(data.error || 'Verbinding mislukt'),{status:res.status,body:data});
    }
    return blob?res.blob():res.json();
  }
  const cloudVoice = $('face').dataset.cloudVoice === '1';
  let ttsAbort;
  function stopAudio() {
    ttsAbort?.abort();ttsAbort=null;
    $('findingLive').textContent='Luister & bespreek';
    audioSeq++; if(utter)window.speechSynthesis?.cancel();utter=null;
    if(audio){audio.pause();audio.removeAttribute('src');audio.load();audio=null;}
    if(audioUrl)URL.revokeObjectURL(audioUrl);audioUrl='';$('read').textContent='Luister';
  }
  function speak(text) {
    stopAudio();const seq=audioSeq;
    const plain=text.replace(/\[([^\]]+)\]\(https?:\/\/[^)]+\)/g,'$1').replace(/[*_`#]/g,'').trim();
    const phrases=typeof Intl.Segmenter==='function'
      ? Array.from(new Intl.Segmenter('nl',{granularity:'sentence'}).segment(plain), part=>part.segment)
      : (plain.match(/[\s\S]+?(?:[.!?](?=\s|$)|\n|$)/g)||[]);
    const chunks=[];
    for(const phrase of phrases){
      for(const part of phrase.trim().match(/[\s\S]{1,600}(?:\s+|$)|[\s\S]{1,600}/g)||[]){
        if(chunks.length>1 && chunks.at(-1).length+part.length<550)chunks[chunks.length-1]+=' '+part.trim();
        else chunks.push(part.trim());
      }
    }
    if(!chunks.length)return;
    $('read').textContent='Stop audio';
    const voice=window.speechSynthesis?.getVoices().find(v=>/^nl(?:-|$)/i.test(v.lang));
    const controller=ttsAbort=new AbortController();
    const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));
    let buffered=null,nextRequestAt=0;
    async function synth(i) {
      for(let tries=0;;tries++){
        const delay=nextRequestAt-Date.now();if(delay>0)await wait(delay);
        if(controller.signal.aborted)throw new Error('Stopped');
        nextRequestAt=Date.now()+2050;
        try{return await api('tts',{body:{text:chunks[i],engine:'watch-nl'},blob:true,signal:controller.signal});}
        catch(e){if(e.status!==429 || tries>=2)throw e;await wait(2050);}
      }
    }
    function onDevice(i,serverTried){
      if(seq!==audioSeq)return;
      utter=new SpeechSynthesisUtterance(chunks[i]);utter.lang='nl-NL';utter.voice=voice;
      utter.onend=()=>next(i+1);
      utter.onerror=()=>serverTried?failed():next(i,true);
      window.speechSynthesis.speak(utter);
    }
    async function next(i,serverOnly=false) {
      if(seq!==audioSeq)return;
      if(!chunks[i]){stopAudio();return;}
      if(!cloudVoice && voice && !serverOnly && window.SpeechSynthesisUtterance) {
        onDevice(i,false);return;
      }
      try {
        const data=await (buffered||synth(i));
        buffered=null;if(seq!==audioSeq)return;
        if(audioUrl)URL.revokeObjectURL(audioUrl);
        audioUrl=URL.createObjectURL(data); audio=new Audio(audioUrl);
        audio.onended=()=>next(i+1,true);audio.onerror=failed;
        await audio.play();
        if(seq!==audioSeq)return;
        if(i===0)performance.mark('watch-answer-audible');
        if(i+1<chunks.length){buffered=synth(i+1);buffered.catch(()=>{});}
      } catch {
        if(seq!==audioSeq)return;
        buffered=null;
        if(cloudVoice && voice && window.SpeechSynthesisUtterance)onDevice(i,true);
        else failed();
      }
    }
    function failed(){if(seq===audioSeq){stopAudio();$('feedback').textContent='Tik op Luister om de tekst af te spelen.';}}
    next(0);
  }
  function setMic(label,phase='idle') {
    if(editingVoice){
      const button=$('dictate');
      button.dataset.phase=phase;
      button.querySelector('span').textContent=phase==='idle'?'Dicteer':phase==='listening'?'Stop':label;
      button.disabled=phase==='processing';
      $('send').disabled=$('draft').readOnly=phase!=='idle';
      return;
    }
    $('mic').dataset.phase=phase;
    $('mic').classList.toggle('recording',phase==='listening');$('mic').setAttribute('aria-label',label);
    $('micLabel').textContent=label;
    for(const id of ['type','options','showChats','showInbox','liveStart']) $(id).disabled=phase!=='idle';
  }
  function cancelCapture() {
    captureSeq++;clearTimeout(recordingTimer);
    const c=capture;capture=null;
    if(c){c.abort();}
    setMic('Spreek');editingVoice=false;
  }
  function newChat() {
    generation++;
    clearTimeout(timer);closeFeed();
    // A previous run keeps its own watch-run entry so its chat can be reopened.
    sid='';run='';readyText='';threadStreaming=false;
    $('draft').value='';
    history.replaceState(null,'',new URL('watch',document.baseURI));
  }
  function compose(message='',from=view) {
    $('draftLabel').textContent=editingDecision?'Je antwoord':sid?'Je bericht':'Nieuwe chat';
    if(view!=='compose' || from!==view)composeFrom=from;
    show('compose');$('dictationHint').textContent=message;
  }
  async function record(mode) {
    if(isRecording()){capture.finish();return;}
    const native=mode==='native', edit=native || mode==='draft';
    if((busy || (run && mode==='draft')) && !(editingDecision && mode==='draft')){show('work');return;}
    if(!edit && mode!=='liveFallback')newChat();
    const field=$('draft');
    const start=field.selectionStart,end=field.selectionEnd;
    stopAudio();
    if(!edit)show('home');
    else {field.blur();$('dictationHint').textContent='';}
    if(!native && !navigator.mediaDevices?.getUserMedia && !Recognition){compose('Gebruik de microfoon op je toetsenbord.');return;}
    editingVoice=edit;
    const seq=++captureSeq;
    function fail(msg){if(seq!==captureSeq)return;cancelCapture();compose(msg);}
    function heard(text) {
      if(seq!==captureSeq)return;
      cancelCapture();
      const words=text.trim();
      if(!words){compose('Geen spraak gehoord. Probeer het opnieuw.');return;}
      if(!edit){field.value=words;submit(false);return;}
      const left=field.value.slice(0,start), right=field.value.slice(end);
      const before=left && !/\s$/.test(left) && !/^[,.;:!?)]/.test(words)?' ':'';
      const after=right && !/^[\s,.;:!?)]/.test(right)?' ':'';
      const insertion=before+words+after;
      if(left.length+insertion.length+right.length>field.maxLength){
        $('dictationHint').textContent='Je bericht is te lang. Kort het in en dicteer opnieuw.';return;
      }
      field.setRangeText(insertion,start,end,'end');
      field.dispatchEvent(new Event('input',{bubbles:true}));
      $('dictationHint').textContent='Tekst ingevoegd.';
    }
    if(!native && !window.WatchCapture?.hasEarly() && Recognition && !recognitionFailed && (preferBrowser || serverStt===false || !window.MediaRecorder || !navigator.mediaDevices?.getUserMedia)) {
      let result='';
      try {
        const sr=new Recognition();sr.lang='nl-NL';sr.continuous=false;sr.interimResults=edit;
        capture={finish:()=>sr.stop(),abort:()=>{sr.onend=sr.onerror=null;sr.abort();}};
        sr.onstart=()=>{if(seq===captureSeq)setMic('Stop opname','listening');};
        sr.onresult=e=>{
          if(seq!==captureSeq)return;
          result=Array.from(e.results).map(r=>r[0].transcript).join(' ');
          if(edit)$('dictationHint').textContent=result;
        };
        sr.onerror=e=>{if(e.error!=='no-speech')recognitionFailed=true;fail('Spraakinvoer lukte niet. Dicteer via je toetsenbord.');};
        sr.onend=()=>heard(result);
        setMic('Openen…','opening');sr.start();recordingTimer=setTimeout(()=>capture?.finish(),45000);return;
      }catch {recognitionFailed=true;fail('Gebruik de microfoon op je toetsenbord.');return;}
    }
    if(!native && (!window.WatchCapture?.available() || (serverStt===false && !WatchCapture.hasEarly()))){
      fail('Gebruik de microfoon op je toetsenbord.');return;
    }
    const events={
      ready:()=>{if(seq===captureSeq)setMic('Stop opname','listening');},
      processing:()=>{if(seq===captureSeq){performance.mark('watch-speech-ended');setMic('Spraak omzetten','processing');}},
      preview:text=>{if(seq===captureSeq)$(edit?'dictationHint':'feedback').textContent=text;},
      done:text=>{if(seq===captureSeq){performance.mark('watch-transcript-ready');heard(text);}},
      error:msg=>{preferBrowser=true;fail(msg);}
    };
    setMic('Openen…','opening');
    capture=native?WatchCapture.open(events,true):WatchCapture.take(events)||WatchCapture.open(events);
  }
  let feed=null, feedKey='', feedText=null, feedRetryAt=0, pollAgain=false;
  function closeFeed(){
    feed?.close();feed=null;feedText=null;feedKey='';
  }
  function pushPoll(){
    if(polling)pollAgain=true;else later(0);
  }
  function followStream(id){
    if(!id || document.hidden || !['work','thread'].includes(view)){closeFeed();return;}
    if(!window.EventSource || Date.now()<feedRetryAt || feedKey===sid+'/'+id)return;
    closeFeed();feedKey=sid+'/'+id;
    const url=new URL('api/chat/stream',document.baseURI);
    url.searchParams.set('stream_id',id);url.searchParams.set('watch_session',sid);
    const source=feed=new EventSource(url.href,{withCredentials:true});
    source.addEventListener('watch_text',event=>{
      if(feed!==source || document.hidden)return;
      try{feedText=JSON.parse(event.data).text;}catch{return;}
      if(typeof feedText!=='string')return;
      if(view==='thread')library.preview(feedText);
      else if(view==='work' && run && feedText){$('answer').textContent=feedText;$('answer').hidden=false;}
    });
    source.addEventListener('watch_end',()=>{if(feed===source){closeFeed();feedRetryAt=Date.now()+500;pushPoll();}});
    source.onerror=()=>{if(feed===source){closeFeed();feedRetryAt=Date.now()+8000;pushPoll();}};
  }
  function rememberRun(id) {run=id;save('watch-run:'+sid,id);}
  function later(delay){
    clearTimeout(timer);
    if(!document.hidden && (run || view==='thread')){
      timer=setTimeout(poll,delay ?? (view==='thread'?(run || threadStreaming?1400:7000):2400));
    }
  }
  function endRun(title,note,answer='',session=null) {
    closeFeed();const id=run;rememberRun('');busy=false;readyText=answer;work(title,note,answer);
    library.settleThread(session);
    if(title==='Klaar' && view==='work' && !document.hidden && matchMedia('(prefers-reduced-motion: no-preference)').matches)
      $('doneMark').classList.add('fresh');
    if(answer){save('watch-result:'+sid,id);if($('autoRead').checked && !document.hidden && ['work','thread'].includes(view))speak(answer);}
  }
  $('doneMark').addEventListener('animationend',()=>$('doneMark').classList.remove('fresh'));
  function finalText(session) {
    for(const msg of [...(session.messages||[])].reverse()){
      if(msg.role==='user')break;
      if(msg.role!=='assistant'||msg._error||msg.tool_calls?.length)continue;
      const text=typeof msg.content==='string'?msg.content:(Array.isArray(msg.content)?msg.content.filter(p=>p.type==='text').map(p=>p.text).join('\n'):'');
      if(text.trim())return text.trim();
    }
    return '';
  }
  async function poll(){
    if((!run && view!=='thread') || polling || document.hidden || !sid)return;
    polling=true;const id=run,gen=generation,chat=sid,following=view==='thread';
    const query='?session_id='+encodeURIComponent(sid);
    try {
      const statusUrl='session/status'+query+(id?'&watch_run='+encodeURIComponent(id):'')+(following?'&watch_chat=1':'');
      let data;
      try { data=await api(statusUrl); }
      catch (error) {
        if(error.status===404 && !id && following && view==='thread' && gen===generation && sid===chat){
          threadStreaming=false;
          await library.refreshHistory();return;
        }
        throw error;
      }
      if(id!==run || gen!==generation || sid!==chat || document.hidden)return;
      followStream(data.active_stream_id);
      if(following && view==='thread'){
        threadStreaming=!!(data.agent_running || data.active_stream_id || data.delegation_pending);
        await library.updateThread(data,()=>feedText);
        if(id!==run || gen!==generation || sid!==chat)return;
      }
      if(!id)return;
      const p=data.progress||{};
      if(p.status==='waiting'){work('Actie nodig','Open de chat voor de vraag of goedkeuring.');return;}
      const chain=data.watch_run;
      if(chain?.state==='failed'){endRun('Niet afgerond','Een gedelegeerde taak is gestopt.');return;}
      if(chain?.state==='pending' || data.agent_running || data.delegation_pending || ['queued','running'].includes(p.status)){
        const rows=Array.isArray(data.watch_tasks)?data.watch_tasks:[];
        center.plan(sid,id,rows);renderTasks(rows);
        work('Aan het werk',data.delegation_pending?'Gedelegeerd werk loopt.':rows.length?'':'De agent werkt aan je opdracht.');return;
      }
      if(!p.run_id || data.delegation_pending==null || chain?.state!=='settled'){work('Status ophalen','De afronding is nog niet bevestigd.');return;}
      if(p.run_id!==chain.run_id){endRun('Bekijk het gesprek','Er is een vervolgbeurt gestart. Het resultaat staat in je chat.');return;}
      if(p.status!=='completed'){endRun(p.status==='canceled'?'Gestopt':'Niet afgerond','Open de chat voor de details.');return;}
      const {session}=await api('session'+query+'&messages=1&msg_limit=12&resolve_model=0');
      const check=await api(statusUrl);
      if(id!==run || gen!==generation || document.hidden)return;
      if(check.agent_running || check.delegation_pending!==false || check.watch_run?.state!=='settled' || check.progress?.run_id!==chain.run_id || check.watch_run.run_id!==chain.run_id || check.progress?.status!=='completed')return;
      const answer=finalText(session);
      endRun('Klaar',answer?'':'Open de chat om het resultaat te bekijken.',answer,session);
    }catch(e){if(id===run && gen===generation && sid===chat){
      if(following && view==='thread')library.threadError(e);
      if(!id)return;
      if(e.status===403 || e.status===404){endRun('Chat niet beschikbaar','Open de volledige chat of begin een nieuwe.');}
      else work('Verbinding herstellen','De agent werkt verder.');}}
    finally{polling=false;const soon=pollAgain;pollAgain=false;later(soon?0:undefined);}
  }
  async function ensureSession(current=()=>true) {
    if(!sid){
      const data=await api('session/new',{body:{chat_mode:'super'}});
      if(current())keepSession(data.session.session_id);
    }
  }
  async function submit(followChat) {
    const draft=$('draft').value.trim();
    if(!draft || capture)return;
    if(editingDecision){await center.answer(editingDecision,draft);return;}
    if(busy || run)return;
    const text=selectedApp ? ('Werk in '+selectedApp.name+' met de beschikbare koppelingen van deze chat.\n\n'+draft) : draft;
    busy=true;readyText='';stopAudio();show('work');work('Versturen…');
    try{
      await ensureSession();
      const res=await api('chat/start',{body:{session_id:sid,message:text,surface:'watch'}});
      if(!res.stream_id)throw new Error('Onbevestigd');
      selectedApp=null;keepSession(sid);rememberRun(res.stream_id);save('watch-result:'+sid,'');$('draft').value='';busy=false;
      work('Aan het werk','Je kunt je pols laten zakken.');followStream(res.stream_id);
      if(followChat && view==='work'){
        history.replaceState(null,'',library.threadUrl(sid));
        library.thread(false,text);
      }
      later(250);
    } catch(e) {
      busy=false;show('compose');$('feedback').textContent=e.status===409?'Deze chat is bezig. Open de volledige chat of probeer later opnieuw.':'Versturen is niet bevestigd. Controleer je chat voordat je opnieuw verstuurt.';
    }
  }
  function idle(){show('home');setMic(busy ? 'Versturen…' : 'Spreek');}
  const liveAudio=$('liveAudio');
  let liveEpoch=0, openingMic=false, liveConnected=false, liveFromKey=false, liveTimeout;
  let liveVoice = null, liveModule = null, liveBrief = '';
  function selectBriefing(f){
    center?.finding(f);
    const text=window.SPJobReports?.result(f.body,f)?.body || f.body;
    $('findingLive').hidden=f.kind!=='scout'||!text;
    $('findingLive').onclick=()=>startLive(false,false,[f.bot,new Date(f.at*1000).toLocaleString('nl'),text].filter(Boolean).join(' · '));
  }
  function loadLiveVoice() {
    if (!liveModule) {
      liveModule = new Promise((resolve, reject) => {
        const script = document.createElement('script');
        script.src = new URL('static/realtime_voice.js?v=5', document.baseURI).href;
        const failed=()=>{clearTimeout(deadline);script.onload=script.onerror=null;script.remove();reject(new Error('Live spraak laden mislukt'));};
        const deadline=setTimeout(failed,8000);
        script.onload=()=>{clearTimeout(deadline);resolve();};
        script.onerror=failed;
        document.head.append(script);
      }).then(() => { liveVoice = new window.SynPulseVoice(liveOptions); })
        .catch(() => { liveModule = null; });
    }
    return liveModule;
  }
  let liveCheck=null, liveValidUntil=0;
  function liveCapability(){
    if(!liveCheck || Date.now()>=liveValidUntil){
      liveValidUntil=Infinity;
      const controller=new AbortController(), timeout=setTimeout(()=>controller.abort(),4500);
      liveCheck=api('voice/realtime/capability',{signal:controller.signal}).then(value=>{
        liveValidUntil=Date.now()+(value.available?60000:12000);return value;
      }).catch(error=>{liveCheck=null;liveValidUntil=0;throw error;}).finally(()=>clearTimeout(timeout));
    }
    return liveCheck;
  }
  function warmLive(){
    if(document.hidden || !window.RTCPeerConnection || !navigator.mediaDevices?.getUserMedia)return;
    loadLiveVoice();liveCapability().catch(()=>{});
  }
  const liveOptions={
    displayHost:()=>$('liveCaption'),
    current:()=>sid,
    media:()=>navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true}}),
    peer:()=>new RTCPeerConnection(),
    connect:(session_id,sdp,live)=>api('voice/realtime/call',{body:{session_id,sdp,surface:'watch',
      ...(live?{model:'gpt-live-1.2'}:{}),
      ...(live&&liveBrief?{surface:'module',mode:'scout',language:'nl',context:liveBrief}:{})}}),
    snapshot:id=>api('voice/realtime/status?voice_id='+encodeURIComponent(id)),
    end:voice_id=>api('voice/realtime/end',{body:{voice_id},keepalive:true}),
    audio:stream=>{liveAudio.srcObject=stream;liveAudio.muted=!liveBrief&&!$('autoRead').checked;liveAudio.play().catch(()=>{});},
    silence:()=>{},release:()=>{liveAudio.pause();liveAudio.srcObject=null;},
    status:(state,muted)=>{
      if(view!=='live')return;
      if(state==='off'){
        if(liveConnected)queueMicrotask(()=>{if(view==='live'&&liveVoice?.state==='off')endLive();});
        return;
      }
      $('live').dataset.state=state;
      $('liveState').textContent=({connecting:'Verbinden…',muted:'Microfoon uit',listening:'Ik luister',speaking:'Ik antwoord',thinking:'Even denken'})[state]||'Live';
      $('liveMic').disabled=state==='connecting';
      $('liveMic').textContent=muted?'Zet mic aan':'Demp';
      if(state!=='connecting'){
        clearTimeout(liveTimeout);liveConnected=true;
        if(openingMic){openingMic=false;liveVoice.mic(true);}
      }
    },
    error:()=>{
      liveValidUntil=0;
      if(view!=='live')return;
      if(liveConnected)endLive('Live is gestopt. Bekijk je chat voor lopend werk.');
      else liveUnavailable();
    },
    transcript:entries=>{$('liveCaption').textContent=entries.at(-1)?.text||'';},
    tasks:tasks=>{
      const list=$('liveTasks');list.replaceChildren();
      for(const task of tasks){
        if(!/^[a-zA-Z0-9_-]+$/.test(task.session_id||''))continue;
        const link=document.createElement('a');
        link.className='action';link.href=library.threadUrl(task.session_id);
        if(task.status==='waiting_input'){
          const question=new URL(link.href);
          question.searchParams.set('view','attention');question.searchParams.set('first','1');link.href=question.href;
        }
        link.textContent=({waiting_input:'Beantwoord de vraag',waiting_approval:'Goedkeuring nodig',done:'Resultaat',error:'Taak gestopt'})[task.status]||'Taak bekijken';
        list.append(link);
      }
    }
  };
  function endLive(message=''){
    liveEpoch++;liveBrief='';clearTimeout(liveTimeout);openingMic=false;liveVoice?.stop();idle();$('feedback').textContent=message;
  }
  async function liveUnavailable(){
    if(liveBrief){
      const text=liveBrief;
      endLive();show('finding');speak(text);
      $('findingLive').textContent='Stop audio';
      return;
    }
    if(liveFromKey){endLive('Live niet beschikbaar. Tik op Live om opnieuw te verbinden.');return;}
    endLive();await record('liveFallback');
    if(view==='home')$('feedback').textContent='Live niet beschikbaar. Spreek je opdracht in.';
  }
  async function startLive(fromKey,work=false,brief=''){
    if(view==='live' || document.hidden)return;
    if(busy){show('work');return;}
    if(isRecording())return;
    if(brief && ttsAbort){stopAudio();return;}
    liveBrief=brief;
    liveFromKey=fromKey;selectedApp=null;newChat();
    const epoch=++liveEpoch;stopAudio();liveConnected=false;$('live').dataset.state='connecting';show('live');$('liveState').textContent='Verbinden…';$('liveMic').disabled=true;
    try{
      const [capability]=await Promise.all([liveCapability(),loadLiveVoice()]);
      if(epoch!==liveEpoch)return;
      if(!capability.available || !liveVoice || !window.RTCPeerConnection || !navigator.mediaDevices?.getUserMedia){
        await liveUnavailable();
        return;
      }
      if(liveBrief&&(!capability.live_model||liveBrief.length>40000)){await liveUnavailable();return;}
      await ensureSession(()=>epoch===liveEpoch);if(epoch!==liveEpoch)return;
      openingMic=true;liveTimeout=setTimeout(()=>endLive('Verbinding te traag. Tik op Spreek.'),30000);
      const live=!work&&!!capability.live_model;
      if(!live&&capability.classic===false){endLive('Deze spraakmodus is niet beschikbaar.');return;}
      await liveVoice.start(sid,{live,video:false});
    }catch{if(epoch===liveEpoch)await liveUnavailable();}
  }
  $('liveStart').onclick=()=>startLive(false);
  $('liveWork').onclick=()=>startLive(false,true);
  document.addEventListener('sp-watch-live',()=>startLive(true));
  document.addEventListener('sp-watch-live-end',()=>{if(view==='live')endLive();});
  $('liveMic').onclick=()=>{liveAudio.play().catch(()=>{});liveVoice.mic(liveVoice.muted);};
  $('liveEnd').onclick=()=>endLive();
  addEventListener('pagehide',()=>{if(view==='live')endLive();});
  document.addEventListener('visibilitychange',()=>{if(document.hidden&&view==='live')endLive();});
  const replyDraftKey=()=>'watch-reply:'+ $('face').dataset.reader+':'+sid;
  function reply(){
    if(run || busy)return;
    selectedApp=null;
    try{
      const pending=sessionStorage.getItem(replyDraftKey());
      if(pending!==null){$('draft').value=pending;sessionStorage.removeItem(replyDraftKey());}
    }catch{}
    compose();
  }
  const library=bindWatchLibrary({api,show,currentView:()=>view,sid:()=>sid,home:idle,
    seen:(id,n)=>center?.seen(id,n), live:id=>center?.live(id), finding:selectBriefing,
    hasRun:()=>!!run, reply});
  center=bindWatchCenter({api,show,view:()=>view,sid:()=>sid,run:()=>run,library,
    composeDecision:q=>{previousDraft=$('draft').value;editingDecision=q;$('draft').value='';compose();},
    composePin:prompt=>{if(run || busy){show('work');work('Aan het werk','Deze chat heeft een lopende opdracht.');return;}
      $('draft').value=prompt;compose();}});
  $('workDecision').onclick=()=>center.openAttention(true,sid);
  $('workHome').onclick=idle;
  $('threadWork').onclick=()=>{show('work');if(run)later(0);};
  $('dictate').onclick=()=>record('draft');
  $('mic').onclick=$('again').onclick=()=>{if(!isRecording())selectedApp=null;record();};
  function newMessage(){if(busy){show('work');return;}newChat();compose();}
  $('type').onclick=()=>{selectedApp=null;newMessage();};
  $('send').onclick=()=>submit(true);
  $('read').onclick=()=>{if(audio||utter||$('read').textContent==='Stop audio')stopAudio();else speak(readyText);};
  function settings(){selectedApp=null;stopAudio();show('settings');$('full').href=fullUrl();$('newChat').disabled=busy;}
  $('appsBack').onclick=settings;
  $('appBack').onclick=()=>{selectedApp=null;show('apps');};
  $('appSpeak').onclick=record;
  $('appType').onclick=newMessage;

  $('showApps').onclick=async()=>{
    show('apps');const list=$('appList');list.textContent='Apps ophalen…';
    try{
      const {apps}=await api('apps');list.replaceChildren();
      for(const app of apps||[]){
        if(!app.url||app.available===false||app.enabled===false)continue;
        const u=new URL(app.url,document.baseURI);
        if(!['https:','http:'].includes(u.protocol))continue;
        const name=typeof app.name==='string'?app.name:app.name?.nl||app.name?.en||app.id;
        const button=document.createElement('button');button.type='button';button.textContent=name;
        button.onclick=()=>{
          selectedApp={name};show('appActions');
          $('appName').textContent=name;$('appOpen').href=u.href;
          $('appSpeak').disabled=$('appType').disabled=busy;
        };
        list.append(button);
      }
      if(!list.childElementCount)list.textContent='Er zijn geen apps ingesteld voor je account.';
    }catch{list.textContent='De apps konden niet worden opgehaald.';}
  };
  $('options').onclick=$('workOptions').onclick=settings;
  $('autoRead').onchange=()=>{save('watch-auto-read',$('autoRead').checked?'on':'off');if(!$('autoRead').checked)stopAudio();};
  for(const b of document.querySelectorAll('.back'))b.onclick=()=>{
    if(view==='compose'){
      if(isRecording())cancelCapture();
      if(editingDecision){center.decision(editingDecision);return;}
      if(composeFrom==='thread'){library.thread();return;}
    }
    if(run || readyText || busy){show('work');if(run)later(0);}else if(selectedApp)show('appActions');else idle();};
  $('newChat').onclick=()=>{if(!busy){selectedApp=null;newChat();idle();}};
  document.addEventListener('visibilitychange',()=>{if(document.hidden){closeFeed();cancelCapture();stopAudio();clearTimeout(timer);}else later(0);});
  addEventListener('pagehide',()=>{closeFeed();cancelCapture();stopAudio();clearTimeout(timer);});
  addEventListener('pageshow',()=>later(0));
  api('transcribe/capability').then(data=>{serverStt=cloudVoice || !!data.available;}).catch(()=>{});
  $('bootHint').hidden=true;
  const initial=url.searchParams.get('view');
  if(window.requestIdleCallback)requestIdleCallback(warmLive,{timeout:1200});else setTimeout(warmLive,250);
  document.addEventListener('sp-watch-native',event=>{
    if(typeof event.detail!=='string'||event.detail.length>2000000)return;
    const data=JSON.parse(event.detail);
    if(data.action==='start'){
      if(document.hidden || capture || busy || editingDecision || view==='live'){
        document.dispatchEvent(new Event('sp-watch-native-cancel'));return;
      }
      // The hardware shortcut starts a separate message. Additional dictation into an
      // as-yet-unsent new message stays in that draft until the user presses Send.
      if(view!=='compose' || sid){
        if(view==='compose' && sid && $('draft').value){
          try{sessionStorage.setItem(replyDraftKey(),$('draft').value);}catch{}
        }
        selectedApp=null;newChat();compose('','home');
      }
      record('native');
    }else if(data.action==='chunk')capture?.chunk?.(data.audio);
    else if(data.action==='end')capture?.ended?.();
    else if(data.action==='cancel' && capture?.chunk)cancelCapture();
  });
  window.watchMainReady=true;
  if(window.WatchCapture?.hasEarly())record();
  else if(shortcut) center.launchPin(shortcut);
  else if(initial==='attention') center.openAttention(url.searchParams.get('first')==='1',routeSid);
  else if(initial==='brief') center.openBrief();
  else if(initial==='inbox') library.inbox();
  else if(routeSid && (initial==='chat' || !run && !get('watch-result:'+sid))) library.thread();
  else if(run){show('work');work('Status ophalen');}
  document.documentElement.dataset.watchNative='1';
  document.dispatchEvent(new Event('sp-watch-ready'));
  if(view==='home')center.refresh();
  if(run) later(0);
  else if(sid && view==='home'){
    // Resume the viewed chat on this device. Historical answers are read only on an explicit tap.
    const originalSid=sid, previous=get('watch-result:'+sid);
    if(previous)api('session/status?session_id='+encodeURIComponent(sid)+'&watch_run='+encodeURIComponent(previous)).then(async status=>{
      if(status.watch_run?.state!=='settled' || status.progress?.run_id!==status.watch_run.run_id || status.progress.status!=='completed'||status.agent_running||status.delegation_pending!==false)return;
      const {session}=await api('session?session_id='+encodeURIComponent(originalSid)+'&messages=1&msg_limit=12&resolve_model=0');
      if(sid!==originalSid||busy||run||view!=='home'||isRecording())return;
      const text=finalText(session);if(text){readyText=text;show('work');work('Klaar','',text);}
    }).catch(()=>{});
  }
})();
