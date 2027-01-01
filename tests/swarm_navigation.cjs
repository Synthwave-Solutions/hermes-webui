// Exercise the real switchPanel lifecycle, retaining the pre-Swarms base stylesheet.
const {chromium}=require('playwright');
const fs=require('node:fs'), assert=require('node:assert/strict');
const read=f=>fs.readFileSync('static/'+f,'utf8');
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM||'/usr/bin/chromium'});
 try{
 for (const width of [1240,840,390]){
  const p=await browser.newPage({viewport:{width,height:1117}});
  const errors=[];p.on('pageerror',err=>errors.push(err.message));
  await p.route('**/*',r=>r.abort());
  await p.setContent(read('index.html').replace(/<script\b[^>]*>[\s\S]*?<\/script>/gi,'').replace(/<link[^>]*>/gi,''));
  for(const name of ['style','conversation-workbench','studio','swarms','swarm-missions']){
    const css=read(name+'.css');
    await p.addStyleTag({content:name==='style'?css.replace('main.main > #mainSwarms,','').replace(':not(.showing-swarms)',''):css});
  }
  await p.evaluate(()=>{
    document.documentElement.dataset.theme='dark';
    window.$=id=>document.getElementById(id);
    window.esc=String;
    window._currentPanel='chat';window._cronMode='empty';
    window._beforePanelSwitch=()=>true;
    for(const fn of ['loadMemory','loadProfilesPanel','loadSkills','loadProjectsHub','loadCrons','syncAppTitlebar','_syncLogsAutoRefresh','_resyncChatSidebarAfterPanelSwitch'])window[fn]=()=>{};
    window.api=url=>url.endsWith('/missions')?Promise.resolve({enabled:true,online:true,engines:['hermes'],missions:[]}):new Promise(resolve=>{window.finish=()=>resolve({rows:[],unavailable:[]});});
  });
  const panels=read('panels.js');
  const constants=panels.slice(panels.indexOf('const MAIN_VIEW_PANELS'),panels.indexOf('\n',panels.indexOf('const PANEL_NAV_HOME')));
  await p.addScriptTag({content:constants+'\n'+panels.slice(panels.indexOf('async function switchPanel('),panels.indexOf('// ── Cron panel'))});
  await p.addScriptTag({content:read('swarm-missions.js')});
  await p.addScriptTag({content:read('swarm-office.js')});
  await p.addScriptTag({content:read('swarms.js')});
  for (const [name,id] of Object.entries({memory:'mainMemory',studio:'mainStudio',chat:'mainChat',profiles:'mainProfiles',tasks:'mainTasks',skills:'mainSkills',projects:'mainProjects'})){
    await p.evaluate(()=>switchPanel('swarms'));
    assert.equal(await p.locator('#swGoal:visible').count(),1);
    assert.equal(await p.locator('#swMissions .spm-editor:visible').count(),1);
    await p.evaluate(name=>switchPanel(name),name);
    await p.evaluate(()=>window.finish());
    const visible=await p.locator('main.main > .main-view:visible').evaluateAll(nodes=>nodes.map(el=>el.id));
    assert.deepEqual(visible,[id]);
    assert.equal(await p.locator('#mainSwarms,#swGoal,#swMissions,.spm-editor').count(),0);
  }
  assert.deepEqual(errors,[]);
  console.log(width,'passed');
  await p.close();
 }
 }finally{await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1;});
