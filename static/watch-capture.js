// Owns one continuous recording. Uploaded fragments keep their original container header.
(() => {
  const available = () => !!(window.MediaRecorder && navigator.mediaDevices?.getUserMedia);
  function open(events,native=false) {
    const controller = new AbortController(), chunks = [];
    const id = crypto.randomUUID?.().replaceAll('-', '');
    let recorder, stream, aborted=false, stopping=false, completeUpload=false, timer, sent=0, transfers=Promise.resolve();
    let incremental=!!id, previewing=false, previewAt=performance.now(), uploadsSincePreview=0;
    function release(){clearTimeout(timer);stream?.getTracks().forEach(t=>t.stop());}
    async function request(action, index, data, signal=controller.signal) {
      const form=new FormData();
      form.append('surface','watch');
      if(action){form.append('audio_action',action);form.append('clip',id);form.append('index',String(index));}
      if(data){
        const type=recorder.mimeType||data.type||'audio/webm';
        form.append('file',data,'spraak.'+(data.type==='audio/wav'?'wav':native?'pcm':type.includes('mp4')?'mp4':type.includes('ogg')?'ogg':'webm'));
      }
      const res=await fetch(new URL('api/transcribe',document.baseURI),{method:'POST',credentials:'same-origin',
        headers:{'X-CSRF-Token':window.watchCsrf},body:form,signal,keepalive:action==='cancel'});
      if(!res.ok || res.redirected)throw new Error('Transcriptie mislukt');
      return res.json();
    }
    function discard(){
      if(id && sent && !completeUpload)request('cancel',0,null,null).catch(()=>{});
    }
    function cancel(){
      if(aborted)return;
      aborted=true;controller.abort();
      if(native)document.dispatchEvent(new Event('sp-watch-native-cancel'));
      else if(recorder?.state==='recording')recorder.stop();
      release();discard();
    }
    function stop(){
      stopping=true;
      if(native){document.dispatchEvent(new Event('sp-watch-native-stop'));return;}
      if(recorder?.state==='recording')recorder.stop();
    }
    async function upload(part){
      if(!incremental||aborted)return;
      try{
        const ack=await request('append',sent,part);
        if(!ack.ok || 'transcript' in ack)throw new Error('Fragment niet geaccepteerd');
        sent++;uploadsSincePreview++;
        if(!previewing && !stopping && performance.now()-previewAt>2200 && uploadsSincePreview>=2){
          previewing=true;previewAt=performance.now();uploadsSincePreview=0;
          request('preview',sent).then(r=>{if(!aborted&&!stopping&&r.transcript)events.preview(r.transcript);})
            .catch(()=>{}).finally(()=>{previewing=false;previewAt=performance.now()+2500;});
        }
      }catch{incremental=false;}
    }
    async function complete(){
      release();
      if(aborted)return;
      events.processing();
      try{
        await transfers;
        if(aborted)return;
        let result;
        if(incremental && sent){
          try{result=await request('finish',sent);}catch{/* Recover from an incomplete upload with the original bytes. */}
        }
        if(!result&&!aborted){discard();result=await request('',0,native?wave(chunks):new Blob(chunks,{type:recorder.mimeType}));}
        if(!aborted){completeUpload=true;events.done(result.transcript||'');}
      }catch{if(!aborted)events.error('Omzetten lukte niet. Typ of dicteer je opdracht.');}
    }
    function part(blob){
      if(aborted||!blob.size)return;
      chunks.push(blob);transfers=transfers.then(()=>upload(blob));
    }
    async function begin(){
      try{
        stream=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true,autoGainControl:true}});
        if(aborted){release();return;}
        const mime=['audio/webm;codecs=opus','audio/mp4','audio/ogg;codecs=opus'].find(t=>MediaRecorder.isTypeSupported?.(t));
        recorder=new MediaRecorder(stream,mime?{mimeType:mime}:undefined);
        recorder.ondataavailable=e=>part(e.data);
        recorder.onerror=()=>{if(!aborted){cancel();events.error('Opname mislukt. Probeer opnieuw.');}};
        recorder.onstop=complete;
        recorder.start(600);performance.mark('watch-mic-ready');navigator.vibrate?.(35);
        events.ready();timer=setTimeout(stop,45000);if(stopping)stop();
      }catch{release();if(!aborted)events.error('Geef microfoontoegang of gebruik je toetsenbord.');}
    }
    if(native){
      recorder={mimeType:'audio/pcm'};
      events.ready();
      return {finish:stop,abort:cancel,chunk:encoded=>{
        const bytes=Uint8Array.from(atob(encoded),c=>c.charCodeAt(0));part(new Blob([bytes],{type:'audio/pcm'}));
      },ended:()=>{stopping=true;complete();}};
    }
    begin();
    return {finish:stop,abort:cancel};
  }

  function wave(parts){
    const length=parts.reduce((n,p)=>n+p.size,0), header=new ArrayBuffer(44), v=new DataView(header);
    const text=(offset,s)=>[...s].forEach((c,i)=>v.setUint8(offset+i,c.charCodeAt(0)));
    text(0,'RIFF');v.setUint32(4,36+length,true);text(8,'WAVEfmt ');v.setUint32(16,16,true);
    v.setUint16(20,1,true);v.setUint16(22,1,true);v.setUint32(24,16000,true);v.setUint32(28,32000,true);
    v.setUint16(32,2,true);v.setUint16(34,16,true);text(36,'data');v.setUint32(40,length,true);
    return new Blob([header,...parts],{type:'audio/wav'});
  }
  // A tap on the shell can arrive before the deferred chat and voice scripts.
  let early;
  document.addEventListener('click',e=>{
    if(window.watchMainReady || !e.target.closest('#mic') || !available())return;
    let sid;
    try{sid=localStorage.getItem('hermes-webui-session');if(sid&&localStorage.getItem('watch-run:'+sid))return;}catch{}
    e.preventDefault();e.stopImmediatePropagation();
    if(early){early.capture.finish();return;}
    const mic=document.getElementById('mic'),label=document.getElementById('micLabel');
    const state=early={last:null,events:null,mode:'opening'};
    function emit(name,value){
      state.mode=name;state.last=[name,value];
      if(state.events){state.events[name](value);return;}
      const phase={ready:'listening',preview:'listening',processing:'processing'}[name]||'opening';
      mic.dataset.phase=phase;label.textContent={ready:'Stop opname',processing:'Spraak omzetten',preview:'Stop opname',done:'Spraak ontvangen',error:value}[name]||'Openen…';
    }
    label.textContent='Openen…';
    state.capture=open(Object.fromEntries(['ready','processing','done','preview','error'].map(k=>[k,v=>emit(k,v)])));
  },true);
  function take(events){
    if(!early)return null;
    const state=early;early=null;state.events=events;
    const last=state.last;
    if(last)queueMicrotask(()=>{if(state.last===last){if(last[0]==='preview')events.ready();events[last[0]](last[1]);}});
    return state.capture;
  }
  function clear(){early?.capture.abort();early=null;}
  addEventListener('pagehide',clear);document.addEventListener('visibilitychange',()=>{if(document.hidden)clear();});
  window.WatchCapture={available,open,take,hasEarly:()=>!!early};
})();
