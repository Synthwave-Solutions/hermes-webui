/* Local-only fixture using the app shell and styles, no accounts or network. */
const {chromium}=require('playwright');
const fs=require('node:fs'), assert=require('node:assert/strict');
const read=f=>fs.readFileSync('static/'+f,'utf8');
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM || '/usr/bin/chromium',args:['--no-sandbox']});
 try{
 for (const width of [1440,840,390]){
 const p=await browser.newPage({viewport:{width,height:810}});
 const errors=[];p.on('pageerror',err=>errors.push(err.message));
 await p.route('**/*',r=>r.abort());
 const html=read('index.html').replace(/<script\b[^>]*>[\s\S]*?<\/script>/gi,'').replace(/<link[^>]*>/gi,'');
 await p.setContent(html);
 for (const m of read('index.html').matchAll(/href="static\/([\w./-]+\.css)/g)) if(fs.existsSync('static/'+m[1]))await p.addStyleTag({content:read(m[1])});
 for(const [panel,id] of [['studio','mainStudio'],['','mainChat'],['profiles','mainProfiles'],['tasks','mainTasks'],['memory','mainMemory'],['studio','mainStudio']]){
  const visible=await p.evaluate(panel=>{
    document.querySelector('main.main').className='main'+(panel?' showing-'+panel:'');
    return [...document.querySelectorAll('main.main>.main-view')].filter(n=>getComputedStyle(n).display!=='none').map(n=>n.id);
  },panel);
  assert.deepEqual(visible,[id]);
 }
 await p.evaluate(()=>{
  document.querySelector('main.main').className='main';
  document.documentElement.lang='nl';document.documentElement.dataset.railExpanded='1';
  document.querySelectorAll('.panel-view.active,.nav-tab.active').forEach(e=>e.classList.remove('active'));
  window.$=id=>document.getElementById(id);
  document.querySelector('main.main').classList.add('showing-swarms');
  document.querySelectorAll('[data-panel=swarms]').forEach(e=>e.classList.add('active'));
  $('panelSwarms').classList.add('active');
  window.esc=v=>{let e=document.createElement('span');e.textContent=v;return e.innerHTML;};
  window.api=async()=>({unavailable:[],rows:[
   {key:'a',source:'chat',department:'Advies',team:'Strategie',title:'Marktanalyse Benelux',state:'running',count:2,updated:Date.now()/1000,workers:[{task:'Vergelijk marktgegevens',status:'running',tool:'web_search',calls:3},{task:'Controleer bronnen',status:'completed',calls:2}]},
   {key:'b',source:'job',department:'Tech',team:'Platform',title:'Regressietest',state:'scheduled',count:0},
  ]});
  window.switchPanel=async name=>{window._currentPanel=name;return true};
  window.openCronCreate=()=>{const el=document.createElement('textarea');el.id='cronFormPrompt';document.body.appendChild(el)};
  window._cronSelectedSkills=[];window._renderCronSkillTags=()=>{};
 });
 await p.addScriptTag({content:read('easelbot/office.js')});
 await p.addScriptTag({content:read('swarm-office.js')});
  await p.addScriptTag({content:read('swarms.js')});
 await p.evaluate(()=>SPSwarms.load());
 assert.equal(await p.locator('#swList button').count(),2);
 assert.equal(await p.locator('#swList img').count(),0);
 await p.click('#swOfficeBtn',{timeout:15000});
 await p.waitForTimeout(500);
 assert(await p.locator('#swOfficeRoom canvas,#swOfficeRoom .of-p').count()>0);
 if(process.env.SHOTS)await p.screenshot({path:process.env.SHOTS+'/'+width+'.png'});
 const bounds=await p.locator('#swGoal').boundingBox();
 assert(bounds&&bounds.x+bounds.width<=width+1,JSON.stringify(bounds));
 await p.locator('select[data-filter=department]:visible').first().selectOption({label:'Tech'});
 assert.equal(await p.locator('#swList button').count(),1);
 await p.fill('#swGoal','Test swarm');await p.click('#swStart',{timeout:10000});
 assert.match(await p.inputValue('#msg'),/swarm-start.*Test swarm/);
 await p.click('#swPlan',{timeout:10000});
 assert.match(await p.inputValue('#cronFormPrompt'),/Test swarm/);
 assert.deepEqual(await p.evaluate(()=>window._cronSelectedSkills),['swarm-start']);
 await p.evaluate(()=>SPSwarms.leave());assert.deepEqual(errors,[]);
 console.log(width,'passed');await p.close();
 }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
