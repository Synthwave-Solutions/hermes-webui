/* Exercise the real 3D bundle and its no-WebGL fallback offline. */
const {chromium}=require('playwright');
const fs=require('node:fs'),assert=require('node:assert/strict');
const read=f=>fs.readFileSync('static/'+f,'utf8');
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM||'/usr/bin/chromium',args:['--enable-unsafe-swiftshader']});
 try{
 for(const width of [1200,740,390]){
  const errors=[], external=[];
  const p=await browser.newPage({viewport:{width,height:900}});
  p.on('pageerror',err=>errors.push(err.message));
  await p.route('**/*',r=>{
   const url=new URL(r.request().url());
   if(url.host!=='office.test') external.push(url.host);
   if(url.pathname==='/api/profile/avatar')return r.fulfill({path:'static/favicon-192.png'});
   return r.fulfill({contentType:'text/html',body:'<html class="dark" lang="nl"><body style="display:block;overflow:auto"><div id="swFilters" hidden></div><main class="main showing-swarms" style="display:block;width:100%;height:auto"><div id="mainSwarms" style="display:block;width:100%;height:auto"><span id="swTime"></span><div id="swHome" style="width:100%;box-sizing:border-box"></div></div></main></body></html>'});
  });
  await p.goto('https://office.test');
  for(const name of ['style','swarms','easelbot/office']) await p.addStyleTag({content:read(name+'.css')});
  await p.evaluate(()=>{
   if(innerWidth===390)HTMLCanvasElement.prototype.getContext=()=>null;
   window.$=id=>document.getElementById(id);
   window.esc=v=>{const el=document.createElement('span');el.textContent=v;return el.innerHTML};
   window.showToast=msg=>{throw Error(msg)};
   const worker=(task,status,profile,tool)=>({task,status,profile,tool});
   const group=(key,title,workers,source='chat')=>({key,title,workers,count:workers.length,source,state:'running',team:'Tech'});
   const rows=[
    {key:'secret',count:3,state:'running',source:'chat'},
    group('a','Marktonderzoek',[
     {...worker('Vergelijkt prijzen in de Benelux','running','other','web_search'),bot_profile:'nova'},
     {...worker('Controleert de bronnen','running','nova','read_file'),bot_profile:'other'},
     worker('Verwerkt de klantinterviews','completed','nova')
    ]),
    group('b','Productlancering',[
     {team:'Design',task:'Design · Werkt de landingspagina uit',status:'running',engine:'opencode',child_count:2},
     {team:'Redactie',task:'Redactie · Wacht op akkoord voor de tekst',status:'waiting',engine:'deerflow'}
    ],'mission'),
    group('c','Kwaliteitscontrole',Array.from({length:11},(_,i)=>worker('Test '+(i+1),'queued','unknown')))
   ];
   window.api=async url=>url.startsWith('/api/profiles')?{profiles:[
    {name:'nova',bot:{title:'Nova'},bot_avatar_url:'/api/profile/avatar?profile=nova&v=1'},
    {name:'other',bot:{title:'Atlas'},bot_avatar_url:'https://external.test/a.png'}
   ]}:{rows,unavailable:[]};
  });
  for(const f of ['easelbot/office','swarm-office','swarms']) await p.addScriptTag({content:read(f+'.js')});
  await p.evaluate(()=>SPSwarms.load());
  await p.click('#swOfficeBtn',{timeout:3000});
  await p.waitForSelector('#swOfficeRoom .of-p img',{state:'attached',timeout:5000});
  await p.waitForTimeout(650);
  assert.equal(await p.locator('#swOfficeRoom canvas').count(),width===390?0:1);
  assert.equal(await p.locator('#swRoster img').count(),2);
  assert.match(await p.innerText('#swRoster'),/OpenCode/);
  assert.match(await p.innerText('#swRoster'),/Vergelijkt prijzen/);
  assert(await p.evaluate(()=>$('swOffice').scrollWidth<=$('swOffice').clientWidth+1));
  assert.match(await p.innerText('#swRoster'),/Atlas/);
  await p.mouse.move(0,0);
  if(process.env.SHOTS)await p.locator('#swOffice').screenshot({path:process.env.SHOTS+'/office-'+width+'.png'});
  await p.click('[data-mode=attention]');
  assert.equal(await p.locator('#swRoster .swPerson').count(),1);
  assert.match(await p.innerText('#swRoster'),/Redactie/);
  await p.click('[data-mode=active]');
  assert.equal(await p.locator('#swRoster .swPerson').count(),3);
  await p.click('[data-mode=all]');
  await p.click('#swOfficeNext');
  await p.click('#swRoster .swRoomLink');
  assert.equal(await p.locator('#swRoster .swPerson').count(),8);
  await p.click('#swOfficeNext');
  assert.equal(await p.locator('#swRoster .swPerson').count(),3);
  await p.locator('#swRoster .swPerson').last().click();
  assert.match(await p.evaluate(()=>document.activeElement.innerText),/Test 11/);
  await p.fill('#swSearch','Atlas');
  assert.equal(await p.locator('#swRoster .swPerson').count(),3);
  await p.fill('#swSearch','zzzz');
  assert.equal(await p.locator('#swOfficeRoom .of-p,#swRoster img').count(),0);
  await p.fill('#swSearch','');
  await p.click('#swOfficeBtn');
  assert.equal(await p.locator('#swOfficeRoom canvas,#swRoster img').count(),0);
  await p.click('#swOfficeBtn');
  await p.waitForSelector('#swRoster img');
  await p.evaluate(()=>SPSwarms.leave());
  assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
  console.log(width,'passed');await p.close();
 }
 }finally{await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1});
