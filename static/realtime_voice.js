// Native Realtime conversation. The authenticated server sideband owns tools,
// transcript persistence and background results; the browser owns audio and UI.
class SynPulseVoice {
  constructor(deps) {
    this.d=deps;this.epoch=0;this.state='off';this.muted=true;
    this.transcripts=new Map();this.tasks=[];this.pendingApprovals=new Set();this.resolvedApprovals=new Set();
    this.userSpeaking=false;this.modelSpeaking=false;this.responseActive=false;
  }
  status(state) {
    this.state=state;this.d.status(state,this.muted);
    this.display?.sync(state);
  }
  emit(event) {if(this.dc?.readyState==='open')this.dc.send(JSON.stringify(event));}
  active(epoch=this.epoch) {return epoch===this.epoch&&!!this.sid&&this.d.current()===this.sid;}
  refreshState() {
    if(!this.pc)return;
    if(this.dc?.readyState!=='open'||(this.live&&!this.liveReady)){this.status('connecting');return;}
    this.status(this.userSpeaking?'listening':this.modelSpeaking?'speaking':this.responseActive?'thinking':this.muted?'muted':'listening');
  }
  async start(sid, {interview=false,listen=false,live=false,studioId=null,video=true}={}) {
    this.stop();const epoch=++this.epoch;this.sid=sid;this.live=live;this.liveReady=false;
    if(this.d.displayHost && globalThis.SynthVoiceDisplay){
      this.display=new globalThis.SynthVoiceDisplay(interview?()=>document.querySelector('[data-st-caption]'):this.d.displayHost);
    }
    this.status('connecting');
    try {
      const media=await this.d.media();media.getTracks().forEach(t=>{t.enabled=false;});
      if(!this.active(epoch)){media.getTracks().forEach(t=>t.stop());if(epoch===this.epoch)this.stop();return;}
      this.media=media;const pc=this.d.peer();this.pc=pc;
      media.getTracks().forEach(t=>pc.addTrack(t,media));
      const active=()=>this.active(epoch)&&this.pc===pc;
      pc.ontrack=e=>{if(active())this.d.audio(e.streams[0]||new MediaStream([e.track]));};
      pc.onconnectionstatechange=()=>{
        if(!active())return;
        const lost=()=>{if(active()){this.stop();this.d.error('Voice connection lost. Your background tasks continue in chat.');}};
        if(pc.connectionState==='disconnected'){
          this.reconnectTimer ??= setTimeout(lost,6000);
        }else{
          clearTimeout(this.reconnectTimer);this.reconnectTimer=null;
          if(pc.connectionState==='failed')lost();
          else if(pc.connectionState==='closed')this.stop();
        }
      };
      if(live&&video)this.video=pc.addTransceiver('video',{direction:'sendonly'});
      const dc=pc.createDataChannel('oai-events');this.dc=dc;
      dc.onclose=dc.onerror=()=>{if(active()){this.stop();this.d.error('Voice connection lost.');}};
      dc.onmessage=e=>{if(!active()||this.dc!==dc)return;try{this.event(JSON.parse(e.data));}catch(_){this.d.error('Voice event could not be processed');}};
      dc.onopen=()=>{
        if(!active()||this.dc!==dc)return;
        if((interview||listen)&&!this.d.listenOnly?.()){
          this.muted=false;
          this.media.getTracks().forEach(track=>{track.enabled=true;});
          if(interview&&!live)this.emit({type:'response.create'});
        }
        this.refreshState();
      };
      const offer=await pc.createOffer();if(!active())return;
      await pc.setLocalDescription(offer);if(!active())return;
      if(live&&pc.iceGatheringState!=='complete'){
        await new Promise(resolve=>{
          const finish=()=>{clearTimeout(timer);pc.removeEventListener('icegatheringstatechange',check);resolve();};
          const check=()=>{if(pc.iceGatheringState==='complete')finish();};
          const timer=setTimeout(finish,3000);
          pc.addEventListener('icegatheringstatechange',check);check();
        });
        if(!active())return;
      }
      const answer=await this.d.connect(sid,pc.localDescription?.sdp||offer.sdp,live,studioId);
      if(!active()){if(answer?.voice_id)this.endCall(answer.voice_id);return;}
      if(!answer?.voice_id)throw new Error('Voice service did not create a managed conversation.');
      this.voiceId=answer.voice_id;
      await pc.setRemoteDescription({type:'answer',sdp:answer.sdp});if(!active())return;
      if(live&&!this.liveReady)this.startTimer=setTimeout(()=>{
        if(active()&&!this.liveReady){this.stop();this.d.error('Voice connection timed out.');}
      },20000);
      this.refreshState();this.pollStatus(epoch);
      this.expiry=setTimeout(()=>{if(active()){this.stop();this.d.error('Voice session ended after 15 minutes. Start a new call to continue.');}},15*60*1000);
    } catch(e) {if(epoch===this.epoch){this.stop();this.d.error(e.message||'Voice connection failed');}}
  }
  endCall(voiceId) {
    if(!voiceId||!this.d.end)return;
    Promise.resolve().then(()=>this.d.end(voiceId)).catch(()=>{});
  }
  async pollStatus(epoch=this.epoch) {
    if(!this.active(epoch)||!this.voiceId||!this.d.snapshot)return;
    const voiceId=this.voiceId;
    try {
      const data=await this.d.snapshot(voiceId);
      if(!this.active(epoch)||this.voiceId!==voiceId)return;
      if((data.voice_id&&data.voice_id!==voiceId)||(data.session_id&&data.session_id!==this.sid)){
        this.stop({end:false});this.d.error('Voice status belongs to another conversation. Start a new call.');return;
      }
      this.applySnapshot(data);this.d.connectionWarning?.('');
      if(data.state==='closed'||data.state==='error'){
        this.stop({end:false});
        if(data.state==='error')this.d.error('Voice connection failed. Your background tasks continue in chat.');
        return;
      }
    } catch(e) {
      if(this.active(epoch)&&this.voiceId===voiceId){
        if([401,403,404].includes(e.status)){this.stop({end:false});this.d.error('Voice access ended or was revoked. Your background tasks remain in chat.');return;}
        this.d.connectionWarning?.('Task updates are temporarily unavailable. Voice may continue.');
      }
    }
    if(this.active(epoch)&&this.voiceId===voiceId)this.pollTimer=setTimeout(()=>this.pollStatus(epoch),1000);
  }
  applySnapshot(data) {
    if(data.proposal)this.d.proposal?.(data.proposal);
    for(const entry of Array.isArray(data.transcript)?data.transcript:[])this.transcript(entry.id,entry.role,entry.text);
    this.tasks=Array.isArray(data.tasks)?data.tasks:[];this.d.tasks?.(this.tasks,this);
    this.display?.sync(this.state,data.display_card||null);
  }
  transcript(id,role,text) {
    if(!id||!['user','assistant'].includes(role)||typeof text!=='string'||!text.trim())return;
    const key=String(id).startsWith(role+':')?String(id):role+':'+id;if(this.transcripts.get(key)?.text===text)return;
    this.transcripts.set(key,{id,role,text:text.slice(0,16000)});
    if(this.transcripts.size>100)this.transcripts.delete(this.transcripts.keys().next().value);
    this.d.transcript?.([...this.transcripts.values()]);
  }
  stopSharing() {
    const source=this.visual;
    this.visual=null;
    if(!source)return;
    for(const track of source.stream?.getTracks()||[]){track.onended=null;track.stop();}
    if(source.stream&&this.video){
      this.video.sender.replaceTrack(null).catch(()=>{});
      if(this.pc&&this.dc?.readyState==='open')this.liveContext('Sharing stopped. Earlier images are history. You have no live view.');
    }
    this.d.clearPreview?.();
    this.refreshState();
  }
  liveContext(content) {
    try {this.emit({type:'session.thinking.append',event_id:crypto.randomUUID(),delegation_id:null,content});}
    catch {this.stop();}
  }
  async share(kind) {
    if(!this.liveReady||this.video?.currentDirection!=='sendonly')return;
    if(!this.active()||this.dc?.readyState!=='open'||!['camera','screen'].includes(kind))return;
    const toggleOff=this.visual?.kind===kind;
    this.stopSharing();
    if(toggleOff)return;
    // The browser permission picker can outlive a call or a source switch.
    const source={kind};
    this.visual=source;
    this.refreshState();
    try {
      const stream=await this.d.capture(kind);
      if(this.visual!==source||!this.active()){
        stream.getTracks().forEach(track=>track.stop());
        if(this.visual===source)this.stopSharing();
        return;
      }
      source.stream=stream;
      const track=stream.getVideoTracks()[0];
      if(track?.readyState!=='live')throw new Error('No video');
      track.onended=()=>{if(this.visual===source)this.stopSharing();};
      await this.video.sender.replaceTrack(track);
      if(this.visual!==source)return;
      this.liveContext('The caller is sharing their '+kind+'. Use new video frames for the current view.');
      await this.d.preview(stream);
      if(this.visual===source)this.refreshState();
    } catch(error) {
      if(this.visual!==source)return;
      this.stopSharing();
      if(error.name!=='AbortError')this.d.visualError('visual_error');
    }
  }
  mic(on) {
    if(this.sid&&this.d.current()!==this.sid){this.stop();return;}
    if(!this.pc||this.dc?.readyState!=='open')return;
    this.muted=!on;this.media?.getTracks().forEach(t=>{t.enabled=on;});
    if(on&&!this.live)this.interrupt();if(!on)this.userSpeaking=false;this.refreshState();
  }
  interrupt() {
    if(this.live){
      if(this.liveReady)this.emit({type:'session.instructions.append',event_id:crypto.randomUUID(),
        delegation_id:null,content:'Stop speaking now and wait for the caller to speak again.'});
    }else{
      this.emit({type:'response.cancel'});this.emit({type:'output_audio_buffer.clear'});
    }
    this.modelSpeaking=false;this.responseActive=false;this.d.silence();this.refreshState();
  }
  event(e) {
    if(!this.active()){this.stop();return;}
    if(e.type==='conversation.item.input_audio_transcription.completed')this.transcript(e.item_id,'user',e.transcript);
    if(e.type==='response.output_audio_transcript.done')this.transcript(e.item_id||e.response_id,'assistant',e.transcript);
    if(this.live){
      if(e.type==='session.closed'){this.stop();return;}
      if(e.type==='session.started'){this.liveReady=true;clearTimeout(this.startTimer);}
      if(e.type==='session.output_transcript.delta'){
        this.modelSpeaking=true;clearTimeout(this.speechTimer);
        this.speechTimer=setTimeout(()=>{this.modelSpeaking=false;this.refreshState();},900);
      }
    }
    if(e.type==='input_audio_buffer.speech_started')this.userSpeaking=true;
    if(e.type==='input_audio_buffer.speech_stopped')this.userSpeaking=false;
    if(e.type==='response.created')this.responseActive=true;
    if(e.type==='output_audio_buffer.started')this.modelSpeaking=true;
    if(e.type==='output_audio_buffer.stopped'||e.type==='output_audio_buffer.cleared')this.modelSpeaking=false;
    // Generation can finish before audio playback. Buffer events settle speech.
    if(e.type==='response.done'){
      this.responseActive=false;
      if(e.response?.status==='failed')this.d.error('The voice response failed. You can speak again.');
    }
    // The trusted sideband executes native function calls once. This client
    // must not submit transcripts or replay function calls through chat.
    if(e.type==='error'&&!['response_cancel_not_active','output_audio_buffer_clear_not_active'].includes(e.error?.code))this.d.error('Voice transport error; your chat remains available');
    this.refreshState();
  }
  async approveTask(taskId,approvalId,choice) {
    if(!['once','deny'].includes(choice)||!this.active())return false;
    const task=this.tasks.find(t=>t.task_id===taskId),approval=task?.approval;
    if(!task?.session_id||!approvalId||approval?.approval_id!==approvalId)return false;
    const key=task.session_id+':'+approvalId;
    if(this.pendingApprovals.has(key)||this.resolvedApprovals.has(key))return false;
    const epoch=this.epoch;this.pendingApprovals.add(key);this.d.tasks?.(this.tasks,this);
    try {
      const result=await this.d.approve({session_id:task.session_id,approval_id:approvalId,...(approval.request_id?{request_id:approval.request_id}:{}),choice});
      if(!result?.ok)throw new Error('Approval was not accepted. Refresh the task and try again.');
      if(this.active(epoch))this.resolvedApprovals.add(key);return true;
    } catch(e) {if(this.active(epoch))this.d.error(e.message||'Approval could not be saved.');return false;}
    finally {this.pendingApprovals.delete(key);if(this.active(epoch))this.d.tasks?.(this.tasks,this);}
  }
  stop({end=true}={}) {
    clearTimeout(this.reconnectTimer);this.reconnectTimer=null;
    ++this.epoch;clearTimeout(this.expiry);clearTimeout(this.pollTimer);this.expiry=null;this.pollTimer=null;
    const voiceId=this.voiceId;this.voiceId=null;const pc=this.pc;this.pc=null;
    this.display?.destroy();this.display=null;
    this.stopSharing();
    clearTimeout(this.startTimer);clearTimeout(this.speechTimer);
    this.video=null;this.liveReady=false;this.live=false;
    this.dc?.close();this.dc=null;this.media?.getTracks().forEach(t=>t.stop());this.media=null;
    if(pc){pc.onconnectionstatechange=null;pc.close();}
    this.d.silence();this.d.release?.();this.muted=true;this.sid=null;
    this.userSpeaking=false;this.modelSpeaking=false;this.responseActive=false;
    this.transcripts.clear();this.tasks=[];this.pendingApprovals.clear();this.resolvedApprovals.clear();
    this.d.transcript?.([]);this.d.tasks?.([],this);this.status('off');if(end)this.endCall(voiceId);
  }
}
if(typeof module!=='undefined')module.exports={SynPulseVoice};
if(typeof window!=='undefined')window.SynPulseVoice=SynPulseVoice;

if(typeof document!=='undefined') (function(){
  const start=document.getElementById('btnRealtimeVoice'),bar=document.getElementById('realtimeVoiceBar');
  if(!start||!bar)return;
  const label=document.getElementById('realtimeVoiceStatus'),mic=document.getElementById('realtimeVoiceMic');
  const hold=document.getElementById('realtimeVoiceHold'),captions=document.getElementById('realtimeVoiceTranscript');
  const tasksBox=document.getElementById('realtimeVoiceTasks'),warning=document.getElementById('realtimeVoiceWarning');
  const view=document.getElementById('realtimeVoiceView'),stage=document.getElementById('realtimeVoiceStage');
  const hint=document.getElementById('realtimeVoiceHint'),work=document.getElementById('realtimeVoiceWork');
  const taskCount=document.getElementById('realtimeVoiceTaskCount');
  const text=(key,...args)=>t('voice_workspace_'+key,...args);
  const translated=(node,key)=>{node.dataset.i18n='voice_workspace_'+key;node.textContent=text(key);};
  const orb=bar.querySelector('.realtime-voice-orb');
  const surfer=document.createElement('video');
  surfer.className='realtime-voice-surfer';surfer.muted=true;surfer.loop=true;surfer.playsInline=true;
  surfer.preload='none';surfer.setAttribute('aria-hidden','true');
  surfer.src=new URL('static/surfer_voice.mp4',document.baseURI).href;
  const reducedMotion=window.matchMedia('(prefers-reduced-motion: reduce)');
  const shortScreen=window.matchMedia('(max-height: 600px)');
  const surferActive=()=>!!orb&&preview?.hidden!==false&&!bar.hidden&&!stage.hidden&&!document.hidden&&!reducedMotion.matches&&!shortScreen.matches&&['connecting','listening','speaking','thinking'].includes(bar.dataset.state);
  const syncSurfer=()=>{
    if(!surferActive()){surfer.pause();return;}
    surfer.play().then(()=>{if(!surferActive())surfer.pause();}).catch(()=>{});
  };
  if(orb){orb.append(surfer);surfer.addEventListener('playing',()=>orb.classList.add('has-surfer'));}
  document.addEventListener('visibilitychange',syncSurfer);
  reducedMotion.addEventListener('change',syncSurfer);shortScreen.addEventListener('change',syncSurfer);
  const compact=value=>{
    bar.classList.toggle('is-compact',value);stage.hidden=value;syncSurfer();
    view.setAttribute('aria-expanded',String(!value));translated(view,value?'expand':'minimize');
  };
  const audio=document.createElement('audio');audio.autoplay=true;
  const current=()=>typeof S!=='undefined'?S.session?.session_id:null;
  // Only an explicit new-chat Voice shortcut may attempt capture automatically,
  // and only with a microphone grant the user has already given this origin.
  const launchParams=new URL(window.location.href).searchParams;
  const voiceLaunchRequested=window===window.top&&launchParams.get('voice')==='1';
  const quickStartRequested=voiceLaunchRequested&&launchParams.get('action')==='new-chat'&&launchParams.get('start')==='1';
  let launchReadySid=null,launchDismissed=false,launchPrepared=false,autoAttempted=false;
  const shortcutText=(nl,en)=>document.documentElement?.lang?.startsWith('nl')?nl:en;
  const interrupt=document.getElementById('realtimeVoiceInterrupt');
  const launch=document.createElement('button');launch.type='button';launch.id='realtimeVoiceLaunch';launch.hidden=true;
  const launchLabel=()=>{launch.textContent='▶ '+text('title');};launchLabel();mic.before(launch);
  launch.addEventListener('click',()=>start.click());
  const resume=document.createElement('button');resume.type='button';resume.id='realtimeVoiceResumeAudio';resume.hidden=true;resume.textContent='▶ Audio';mic.before(resume);
  let audioBlockedMessage='';
  const playAudio=()=>audio.play().then(()=>{resume.hidden=true;if(warning&&warning.textContent===audioBlockedMessage){warning.hidden=true;warning.textContent='';}audioBlockedMessage='';}).catch(()=>{
    resume.hidden=false;
    audioBlockedMessage=shortcutText('Tik op ▶ Audio om het geluid aan te zetten.','Tap ▶ Audio to enable sound.');
    if(warning){warning.hidden=false;warning.textContent=audioBlockedMessage;}
  });
  resume.addEventListener('click',()=>playAudio());
  const preview=document.getElementById('realtimeVoicePreview');
  const sources={camera:document.getElementById('realtimeVoiceCamera'),screen:document.getElementById('realtimeVoiceScreen')};
  const modelButton=document.getElementById('realtimeVoiceModel');
  let switchable=false;
  const taskRows=new Map();
  const voice=new SynPulseVoice({
    displayHost:()=>captions,
    current,media:()=>navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true}}),
    capture:kind=>kind==='screen'
      ?navigator.mediaDevices.getDisplayMedia({video:true,audio:false})
      :navigator.mediaDevices.getUserMedia({video:{width:{ideal:1280}},audio:false}),
    preview:stream=>{
      preview.srcObject=stream;preview.hidden=false;syncSurfer();
      return preview.play();
    },
    clearPreview:()=>{preview.pause();preview.srcObject=null;preview.hidden=true;},
    visualError:key=>showToast(text(key)),
    peer:()=>new RTCPeerConnection(),
    connect:(sid,sdp,live,studioId)=>api('/api/voice/realtime/call',{method:'POST',body:JSON.stringify({session_id:sid,sdp,
      ...(live&&!studioId?{scout_context:window.SPReportView?.selectedScoutContext?.(sid)}:{}),
      ...(studioId?{surface:'studio',studio_id:studioId}:{}),model:live?'gpt-live-1.2':'gpt-realtime-2.1'}),retries:0}),
    snapshot:voiceId=>api('/api/voice/realtime/status?voice_id='+encodeURIComponent(voiceId),{retries:0,timeoutToast:false}),
    end:voiceId=>api('/api/voice/realtime/end',{method:'POST',body:JSON.stringify({voice_id:voiceId}),keepalive:true,retries:0,timeoutToast:false}),
    approve:body=>api('/api/approval/respond',{method:'POST',body:JSON.stringify(body),retries:0}),
    audio:stream=>{audio.srcObject=stream;void playAudio();},
    release:()=>{audio.pause();audio.srcObject=null;resume.hidden=true;},silence:()=>{},
    status:(state,muted)=>{
      const returnFocus=state==='off'&&bar.contains(document.activeElement);
      if(state==='connecting'&&bar.hidden){compact(false);if(warning){warning.hidden=true;warning.textContent='';}}
      const ready=state==='off'&&launchReadySid===current()&&!!launchReadySid;
      bar.hidden=state==='off'&&!ready;start.setAttribute('aria-pressed',String(state!=='off'));bar.dataset.state=state;
      launch.hidden=!ready;launchLabel();syncSurfer();
      mic.hidden=hold.hidden=interrupt.hidden=ready;
      translated(label,state);
      translated(hint,'hint_'+state);
      if(ready)hint.textContent=shortcutText('Tik op ▶ om direct te praten.','Tap ▶ to start speaking.');
      translated(mic,muted?'unmute':'mute');mic.setAttribute('aria-pressed',String(!muted));
      if(modelButton){
        modelButton.hidden=state==='off'||!switchable;
        modelButton.disabled=state==='connecting';
        translated(modelButton,voice.live?'to_work':'to_live');
      }
      for(const [kind,button] of Object.entries(sources)){
        if(!button)continue;
        const selected=voice.visual?.kind===kind;
        button.hidden=!voice.liveReady||voice.video?.currentDirection!=='sendonly'||(kind==='screen'&&!navigator.mediaDevices?.getDisplayMedia);
        button.setAttribute('aria-pressed',String(selected));
        translated(button,selected?'stop_'+kind:kind);
      }
      if(voice.visual)translated(hint,'visual_hint');
      mic.disabled=hold.disabled=state==='connecting';
      if(returnFocus)start.focus({preventScroll:true});
    },
    error:message=>showToast(message),
    connectionWarning:message=>{if(warning){warning.textContent=message;warning.hidden=!message;}},
    transcript:entries=>{
      if(!captions)return;
      const following=captions.scrollHeight-captions.scrollTop-captions.clientHeight<32;
      captions.replaceChildren();captions.hidden=!entries.length;
      for(const entry of entries.slice(-4)){
        const row=document.createElement('div');row.className='realtime-voice-transcript-row';row.dataset.role=entry.role;
        const speaker=document.createElement('strong');speaker.textContent=entry.role==='user'?text('you')+': ':'SynthPulse: ';
        row.append(speaker,document.createTextNode(entry.text));captions.append(row);
      }
      if(following)captions.scrollTop=captions.scrollHeight;
    },
    tasks:(tasks,controller)=>{
      if(!tasksBox)return;
      const activeIds=new Set(tasks.map(t=>t.task_id));
      for(const [id,row] of taskRows)if(!activeIds.has(id)){row.remove();taskRows.delete(id);}
      tasksBox.hidden=!tasks.length;
      work.hidden=!tasks.length;
      taskCount.textContent=tasks.length?text('task_count',tasks.length,tasks.filter(task=>task.status==='done').length):'';
      const waiting=tasks.filter(task=>task.status==='waiting_approval').length;
      if(waiting)taskCount.textContent+=' · '+text('task_waiting_count',waiting);
      for(const [index,task] of tasks.entries()){
        if(!task.task_id)continue;
        let row=taskRows.get(task.task_id);
        if(!row){row=document.createElement('details');row.className='realtime-voice-task';row.dataset.taskId=task.task_id;row.append(document.createElement('summary'),document.createElement('div'));taskRows.set(task.task_id,row);tasksBox.append(row);}
        const title=row.firstElementChild,body=row.lastElementChild;
        const approval=task.approval,key=task.session_id+':'+approval?.approval_id;
        const renderKey=JSON.stringify([task,index,controller.pendingApprovals.has(key),controller.resolvedApprovals.has(key)]);
        if(row.dataset.renderKey===renderKey)continue;
        row.dataset.renderKey=renderKey;
        const state=['starting','running','waiting_input','waiting_approval','done','error'].includes(task.status)?task.status:'unknown';
        row.dataset.state=state;title.replaceChildren();body.replaceChildren();
        const number=document.createElement('span');number.className='realtime-voice-step-number';number.textContent=String(index+1);number.setAttribute('aria-hidden','true');
        const name=document.createElement('span');name.className='realtime-voice-task-title';name.textContent=task.title||text('task');
        const status=document.createElement('span');status.className='realtime-voice-task-status';translated(status,'task_'+state);
        title.append(number,name,status);
        const result=document.createElement('p');result.textContent=String(task.error||task.result||'').slice(0,8000);body.append(result);
        if(task.session_id&&/^[A-Za-z0-9_-]+$/.test(task.session_id)){
          const link=document.createElement('a');translated(link,'open_task');link.href=new URL('session/'+encodeURIComponent(task.session_id),document.baseURI).href;link.target='_blank';link.rel='noopener';body.append(link);
        }
        if(approval?.approval_id&&!controller.resolvedApprovals.has(key)){
          row.open=true;const description=document.createElement('p');description.textContent=approval.description||approval.command||text('approval');body.append(description);
          const controls=document.createElement('div');controls.className='realtime-voice-approval';
          for(const choice of ['once','deny']){
            const btn=document.createElement('button');btn.type='button';translated(btn,choice);btn.dataset.approvalChoice=choice;btn.disabled=controller.pendingApprovals.has(key);
            btn.addEventListener('click',()=>controller.approveTask(task.task_id,approval.approval_id,choice));controls.append(btn);
          }
          body.append(controls);
        }
      }
    },
  });
  for(const [kind,button] of Object.entries(sources))button?.addEventListener('click',()=>voice.share(kind));
  window.synPulseVoice=voice;
  window.syncVoiceWorkspaceLocale=()=>{
    voice.d.status(voice.state,voice.muted);
    compact(bar.classList.contains('is-compact'));
    voice.d.transcript([...voice.transcripts.values()]);
    for(const row of taskRows.values())delete row.dataset.renderKey;
    voice.d.tasks(voice.tasks,voice);
  };
  view.addEventListener('click',()=>{releaseHold();compact(!bar.classList.contains('is-compact'));});
  bar.addEventListener('keydown',event=>{
    if(event.key==='Escape'&&!bar.classList.contains('is-compact')){event.preventDefault();event.stopPropagation();releaseHold();compact(true);view.focus();}
  });
  let launchEpoch=0,launchPending=false;
  const cancelLaunch=()=>{++launchEpoch;launchPending=false;};
  let capabilityPromise=null,capabilityAt=0;
  const capability=()=>{
    if(!capabilityPromise||Date.now()-capabilityAt>30000){
      capabilityAt=Date.now();
      capabilityPromise=api('/api/voice/realtime/capability',{retries:0}).catch(error=>{capabilityAt=0;return {available:false,help:error?.status===409?(typeof t==='function'?t('voice_live_unavailable'):'Live voice is not available on this platform.'):null};});
    }
    return capabilityPromise;
  };
  async function beginVoice({listen=false,automatic=false}={}){
    if(window.SPLive?.active){if(!automatic)window.SPLive.focus();return;}
    if(launchPending||voice.state!=='off'){if(!automatic){cancelLaunch();voice.stop();}return;}
    const sid=current();if(!sid){showToast('Open or create a chat before starting voice');return;}
    if(automatic&&(launchDismissed||document.hidden||window!==window.top))return;
    const intent=++launchEpoch;launchPending=true;
    if(!window.isSecureContext||!navigator.mediaDevices?.getUserMedia||typeof RTCPeerConnection==='undefined'){
      launchPending=false;showToast('Voice mode needs HTTPS and microphone support');return;
    }
    // Keep playback activation on the actual tap; navigation from Android does
    // not carry a trusted browser gesture. A visible Audio button is the fallback.
    if(!automatic&&audio.srcObject)void playAudio();
    const cap=await capability();
    if(intent!==launchEpoch)return;
    if(current()!==sid){launchPending=false;return;}
    launchPending=false;
    if(automatic&&(launchDismissed||document.hidden||launchReadySid!==sid))return;
    if(!cap?.available){showToast(cap?.help||'Voice mode is not enabled. Ask an administrator to enable speech.');return;}
    if(typeof window._voiceModeActive==='function'&&window._voiceModeActive()){
      showToast('Turn off the existing voice mode first');return;
    }
    launchReadySid=null;
    switchable=!!cap.live_model&&!!cap.classic;
    await voice.start(sid,{listen,live:!!cap.live_model});
    if(voice.state==='off'&&voiceLaunchRequested&&!launchDismissed&&current()===sid&&intent===launchEpoch){
      launchReadySid=sid;voice.d.status('off',true);
    }
  }
  modelButton?.addEventListener('click',()=>{
    if(!voice.active()||!switchable||voice.state==='connecting')return;
    releaseHold();
    void voice.start(voice.sid,{live:!voice.live});
  });
  start.addEventListener('click',()=>beginVoice({listen:launchReadySid===current()&&!!current()}));
  mic.addEventListener('click',()=>{audio.play().catch(()=>{});voice.mic(voice.muted);});
  const resumeAudio=()=>audio.play().catch(()=>{});
  let holding=false;
  const releaseHold=()=>{if(holding){holding=false;voice.mic(false);}};
  hold.addEventListener('pointerdown',e=>{e.preventDefault();hold.setPointerCapture(e.pointerId);holding=true;resumeAudio();voice.mic(true);});
  for(const event of ['pointerup','pointercancel','lostpointercapture'])hold.addEventListener(event,releaseHold);
  hold.addEventListener('keydown',e=>{if(e.code==='Space'&&!e.repeat){e.preventDefault();holding=true;resumeAudio();voice.mic(true);}});
  hold.addEventListener('keyup',e=>{if(e.code==='Space'){e.preventDefault();releaseHold();}});
  hold.addEventListener('blur',releaseHold);
  document.getElementById('realtimeVoiceInterrupt').addEventListener('click',()=>{voice.interrupt();voice.mic(false);});
  document.getElementById('realtimeVoiceEnd').addEventListener('click',()=>{cancelLaunch();launchDismissed=true;launchReadySid=null;voice.stop();});
  // Chat answers and tool progress never synthesize extra voice responses here.
  // The sideband returns native tool results when the voice conversation is idle.
  window.addEventListener('pagehide',()=>{cancelLaunch();launchDismissed=true;launchReadySid=null;window.removeEventListener('synpulse:boot-ready',prepareVoiceLaunch);voice.stop();});
  // A continuous call stays active while a background task opens in another
  // tab. Push-to-talk is released on focus loss so a missed keyup cannot leave
  // capture enabled. End, page exit and conversation changes still tear down.
  window.addEventListener('blur',releaseHold);
  setInterval(()=>{
    if(voice.sid&&current()!==voice.sid)voice.stop();
    if(launchReadySid&&current()!==launchReadySid){launchReadySid=null;voice.d.status('off',true);}
  },250);
  async function prepareVoiceLaunch(){
    window.removeEventListener('synpulse:boot-ready',prepareVoiceLaunch);
    if(!voiceLaunchRequested||launchDismissed||launchPrepared||voice.state!=='off')return;
    if(!current()){voice.d.status('off',true);return;}
    launchPrepared=true;
    const sid=current();
    if(typeof switchPanel==='function')await switchPanel('chat');
    if(launchDismissed||current()!==sid||voice.state!=='off'||document.hidden)return;
    launchReadySid=sid;compact(false);voice.d.status('off',true);
    const url=new URL(window.location.href);url.searchParams.delete('voice');url.searchParams.delete('start');
    window.history.replaceState(window.history.state,'',url);
    launch.scrollIntoView({block:'nearest'});launch.focus({preventScroll:true});
    void capability();
    if(!quickStartRequested||autoAttempted||!navigator.permissions?.query)return;
    autoAttempted=true;
    let permission;
    try{permission=await navigator.permissions.query({name:'microphone'});}catch(_){return;}
    if(permission?.state!=='granted'||launchDismissed||document.hidden||current()!==sid||launchReadySid!==sid)return;
    await beginVoice({listen:true,automatic:true});
  }
  if(voiceLaunchRequested){
    if(typeof S!=='undefined'&&S._bootReady)void prepareVoiceLaunch();
    else {
      // This is preparation only: no microphone, call, or permission request.
      // Keep End available so cancellation also blocks the eventual quickstart.
      if(!document.hidden){
        compact(false);voice.d.status('connecting',true);
        label.textContent=shortcutText('Spraak openen…','Opening voice…');
        hint.textContent=shortcutText('Je gesprek wordt klaargezet. De microfoon staat nog uit.','Preparing your conversation. The microphone is still off.');
      }
      window.addEventListener('synpulse:boot-ready',prepareVoiceLaunch,{once:true});
    }
  }
})();
