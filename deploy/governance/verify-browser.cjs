const {chromium}=require('playwright'),fs=require('fs'),{spawn,execFileSync}=require('child_process'),readline=require('readline'),assert=require('assert');
(async()=>{
const browser=await chromium.launch({executablePath:process.env.CHROMIUM||'/usr/bin/chromium',args:['--no-sandbox']});
try {
for (const width of [1280,390,720]){
const p=await browser.newPage({viewport:{width,height:970}});p.setDefaultTimeout(5000);
const py=spawn('.venv/bin/python',[__dirname+'/browser_fixture.py'],{stdio:['pipe','pipe','inherit']});
const lines=readline.createInterface({input:py.stdout})[Symbol.asyncIterator]();
try{
const errs=[];p.on('pageerror',e=>errs.push(e.message));
let failNext=false;
await p.route('**/*',r=>r.abort());
await p.exposeFunction('data',async opts=>{
 if(failNext&&JSON.parse(opts.body).op==='inspect'){failNext=false;return {status:500,data:{message:'Offline'}};}
 py.stdin.write(JSON.stringify({body:JSON.parse(opts.body),match:opts.headers['If-Match']})+'\n');
 const {value}=await lines.next();const res=JSON.parse(value);return res;
});
for(const initial of [true,false]){
 const source=initial?execFileSync('git',['show','HEAD:static/index.html']).toString():fs.readFileSync('static/index.html','utf8');
 const tabs=source.slice(source.indexOf('<div class="gov-tab-bar"'),source.indexOf('<div class="main-view-content gov-content">'))
 await p.setContent('<html lang="nl"><body style="display:block;overflow:auto;background:var(--bg);color:var(--text);"><div id="mainGovernance" style="display:block;position:static" class="main-view-body gov-main-body">'+tabs+'<div class="gov-content"><div id="govPaneDesk" class="gov-tab-pane active"></div></div></div></body></html>');
 for (const f of ['style','synthwave-skin',...initial?[]:['governance-desk']])await p.addStyleTag({path:'static/'+f+'.css'});
 if(initial){await p.screenshot({path:'../gov-before-'+width+'.png'});continue;}
}
await p.addScriptTag({content:'window.api=async(path,opts)=>{if(path.endsWith("/skills"))return {skills:[{name:"agenda-skill"}]};if(path.endsWith("mcp/tools"))return {tools:[]};const res=await data(opts);if(res.status>=400)throw Error(res.data.message);return res.data};window.$=id=>document.getElementById(id)'});
for (const f of ['governance-desk','governance'])await p.addScriptTag({path:'static/'+f+'.js'});
await p.evaluate(()=>{govApplyVisibility({is_bootstrap_admin:true});return _govSwitchTab('desk','noor@example.test')});
const click=s=>p.locator(s).first().click();const btn=s=>click('[data-cmd="'+s+'"]');
const ready=()=>p.waitForSelector('#govPaneDesk[aria-busy=false]');
await ready();assert.equal(await p.inputValue('#gd-target'),'noor@example.test');
await p.selectOption('#gd-kind','approval');await p.selectOption('#gd-addskill','agenda-skill');
assert.equal(await p.inputValue('#gd-skills'),'agenda-skill');await p.selectOption('#gd-kind','rule');
failNext=true;
await p.selectOption('#gd-target','admin@example.test');await ready();
assert.equal(await p.inputValue('#gd-target'),'noor@example.test');
assert.equal(await p.innerText('#gd-notice'),'Offline');
await p.fill('#gd-server','agenda');await p.fill('#gd-tool','read');await btn('check');await ready();
assert((await p.innerText('#gd-notice')).includes('Geen toegang'));
await p.screenshot({path:'../gov-after-'+width+'.png',fullPage:true});
await btn('chat');await p.selectOption('#gd-project','p1');await p.fill('#gd-msg','Geef agenda/read voor 2 uur');await p.screenshot({path:'../gov-chat-'+width+'.png',fullPage:true});await click('#gd-chat button');await ready();
await p.waitForSelector('[data-cmd="confirm"]');await btn('form');assert.equal(await p.locator('#gd-history [data-cmd=detail]').count(),1);
await p.screenshot({path:'../gov-proposal-'+width+'.png',fullPage:true});await btn('confirm');await ready();
await p.waitForSelector('[data-cmd="edit"]');await btn('edit');await btn('check');await ready();
assert((await p.innerText('#gd-notice')).includes('Toegestaan'));
await btn('prepare');await ready();await btn('confirm');await ready();
assert(await p.locator('[data-cmd="edit"]').count()===0);
assert.deepEqual(errs,[]);const overflow=await p.evaluate(()=>document.querySelector('.gov-content').scrollWidth-document.querySelector('.gov-content').clientWidth);
console.log(width,overflow,errs);assert(overflow<2)
}finally{py.stdin.end();await p.close()}
}
}finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
