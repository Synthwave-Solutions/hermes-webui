const {test}=require('node:test');
const assert=require('node:assert/strict');
const path=require('node:path');
const {chromium}=require('playwright');

test('Studio uses one call for listening, speaking, video and guarded draft review',async t=>{
  const browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH||'/usr/bin/chromium',
    args:['--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream']});
  t.after(()=>browser.close());
  const page=await browser.newPage({viewport:{width:360,height:720}});
  const errors=[];
  page.on('pageerror',err=>errors.push(err.message));
  page.setDefaultTimeout(4500);
  await page.route('http://localhost/**',r=>r.fulfill({contentType:'text/html',body:
    '<html lang="nl"><style>body{--text:#142437;--surface:white;--surface-subtle:#f0f3f5;--border:#ccc;--accent:teal}</style><button id="editor">Editor</button>'}));
  await page.goto('http://localhost/');
  await page.evaluate(()=>{
    Object.assign(window,{calls:[],ended:[],events:[],S:{activeProfile:'a'},_currentPanel:'studio',showToast:()=>{},
      t:key=>key.replace('voice_workspace_',''),micRequests:0,applied:0});
    navigator.permissions.query=async()=>({state:'denied'});
    const get=navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
    navigator.mediaDevices.getUserMedia=opts=>{if(opts.audio)micRequests++;return get(opts);};
    window.api=async(path,o)=>{
      if(path.endsWith('capability'))return {live_model:'gpt-live-1.2',studio_live:true};
      if(path.endsWith('new'))return {session:{session_id:'fixture'}};
      if(path.endsWith('call')){calls.push(JSON.parse(o.body));return {voice_id:'voice',sdp:'v=0'};}
      if(path.endsWith('end'))ended.push(JSON.parse(o.body).voice_id);
      return {proposal:window.proposal,tasks:window.tasks};
    };
    window.RTCPeerConnection=class {
      constructor(){this.iceGatheringState='complete';}
      addTrack(track){this.sender={track,replaceTrack:async t=>{window.mic=t;}};}
      getSenders(){return [this.sender];}
      addTransceiver(){return {currentDirection:'sendonly',sender:{replaceTrack:async t=>{window.video=t;}}};}
      createDataChannel(){return this.dc={readyState:'open',close(){},send:e=>events.push(JSON.parse(e))};}
      async createOffer(){return {sdp:'v=0'};}
      async setLocalDescription(){}
      async setRemoteDescription(){this.dc.onopen();this.dc.onmessage({data:'{"type":"session.started"}'});}
      close(){}
    };
  });
  const dir=path.join(__dirname,'../static');
  for(const name of ['realtime_voice','module-live'])await page.addScriptTag({path:path.join(dir,name+'.js')});
  await page.addStyleTag({path:path.join(dir,'module-live.css')});
  await page.evaluate(()=>SPLive.start({mode:'scout',title:'Scout A',context:'Belangrijke update',listen:true}));
  assert.deepEqual(await page.evaluate(()=>[calls[0].context,micRequests,calls.length]),['Scout A\nBelangrijke update',0,1]);
  await page.click('[data-ml=mic]');
  await page.waitForFunction(()=>window.mic?.enabled);
  await page.evaluate(()=>{window.tasks=[{session_id:'child',title:'<b>Gmail</b>',status:'waiting_approval'}];});
  await page.waitForSelector('.ml-work a');
  assert.equal(await page.locator('.ml-work a').getAttribute('href'),'http://localhost/session/child');
  assert.equal(await page.locator('.ml-work p').textContent(),'<b>Gmail</b>');
  await page.evaluate(()=>{window.tasks=[{session_id:'child',status:'done',result:'Opgeslagen'}];});
  await page.waitForFunction(()=>document.querySelector('.ml-work p')?.textContent==='Opgeslagen');
  await page.click('[data-ml=camera]');
  await page.waitForFunction(()=>window.video?.readyState==='live');
  await page.click('[data-ml=interrupt]');
  assert.equal(await page.evaluate(()=>events.at(-1).type),'session.instructions.append');
  assert.equal(await page.evaluate(()=>calls.length),1);
  assert.ok(await page.evaluate(()=>document.querySelector('.sp-module-live').getBoundingClientRect().right<=innerWidth));
  if(process.env.MODULE_SCREEN)await page.screenshot({path:process.env.MODULE_SCREEN});
  await page.evaluate(()=>{window.camera=video;S.activeProfile='b';});
  await page.waitForFunction(()=>!SPLive.active&&ended.length===1);
  assert.deepEqual(await page.evaluate(()=>[mic.readyState,camera.readyState]),['ended','ended']);
  await page.evaluate(()=>SPLive.start({mode:'bot',anchor:editor,title:'Bot',context:'test',apply:d=>{window.applied++;}}));
  await page.click('[data-ml=draft]');
  assert.deepEqual(await page.evaluate(()=>events.slice(-2).map(e=>e.type)),['response.item.create','response.create']);
  await page.evaluate(()=>{window.proposal={id:'a',draft:{title:'<b>preview</b>'}};});
  await page.click('details summary');
  assert.equal(await page.evaluate(()=>applied),0);
  assert.equal(await page.locator('pre b').count(),0);
  await page.click('[data-ml=apply]');
  assert.equal(await page.evaluate(()=>applied),1);
  await page.evaluate(()=>SPLive.start({mode:'help',context:'topic'}));
  await page.evaluate(()=>{_currentPanel='chat';});
  await page.waitForFunction(()=>!SPLive.active);
  assert.deepEqual(errors,[]);
});
