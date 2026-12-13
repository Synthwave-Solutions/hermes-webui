// Rendered control journeys against tests/fixtures/project-conversation.html.
// Serve the repository on a loopback-only port before running this script.
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
const base=process.env.PROJECT_QA_ORIGIN||'http://127.0.0.1:8934';
assert.ok(['127.0.0.1','localhost','[::1]'].includes(new URL(base).hostname),'Only isolated loopback fixtures are allowed');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH});
 try{
  for(const width of [1360,768,390]){
   const page=await browser.newPage({viewport:{width,height:844}});
   await page.goto(base+'/tests/fixtures/project-conversation.html');
   await page.locator('#evidence').getByText('private-before-project',{exact:false}).waitFor();
   const evidence=async()=>JSON.parse(await page.locator('#evidence').textContent());
   await page.locator('#mode').selectOption('slow');await page.locator('#new').click();
   await page.getByRole('button',{name:'Creating…',exact:true}).waitFor();
   assert.equal(await page.locator('#new').isDisabled(),true);
   assert.equal((await evidence()).calls.filter(x=>x.url==='/api/projects/chat').length,1);
   await page.locator('#release').click();await page.locator('#feedback').getByText('Opened project conversation',{exact:false}).waitFor();
   await page.locator('#mode').selectOption('offline');await page.locator('#new').click();
   await page.locator('#feedback').getByText('Reference:',{exact:false}).waitFor();
   const id=(await evidence()).calls.filter(x=>x.url==='/api/projects/chat').at(-1).body.request_id;
   await page.reload();await page.locator('#new').click();
   await page.locator('#feedback').getByText('Opened project conversation',{exact:false}).waitFor();
   assert.equal((await evidence()).calls.find(x=>x.url==='/api/projects/chat').body.request_id,id);
   await page.locator('#existing').click();await page.locator('.project-picker-item span').filter({hasText:'Test project'}).click();
   assert.match(await page.locator('#confirmText').textContent(),/Nothing will be copied/);
   const original=(await evidence()).original;await page.locator('#cancel').click();
   await page.locator('#existing').click();await page.locator('.project-picker-item span').filter({hasText:'Test project'}).click();await page.locator('#accept').click();
   await page.locator('#feedback').getByText('Opened project conversation',{exact:false}).waitFor();
   assert.deepEqual((await evidence()).original,original);
   assert.equal((await evidence()).calls.some(x=>x.url==='/api/session/move'),false);
   await page.locator('#existing').click();
   await page.locator('.private-link-action').click();
   await page.locator('#accept').click();
   await page.waitForFunction(()=>window.original.private_project_id==='team');
   assert.deepEqual(await page.evaluate(()=>window.original),{...original,private_project_id:'team'});
   await page.locator('#existing').click();
   await page.getByText('project_private_unlink',{exact:true}).click();
   await page.waitForFunction(()=>window.original.private_project_id===null);
   await page.locator('#mode').selectOption('no bots');await page.locator('#new').click();
   await page.locator('#feedback').getByText('No project bot',{exact:false}).waitFor();
   await page.locator('#mode').selectOption('revoked');await page.locator('#new').click();
   await page.locator('#feedback').getByText('Project not found',{exact:true}).waitFor();
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
   await page.evaluate(()=>{
     document.body.insertAdjacentHTML('beforeend', `<button id="chatConnectorsButton">Connectors</button>
       <dialog id="chatConnectorsDialog" class="chat-connectors-dialog">
       <input id="chatConnectorsSearch"><div id="chatConnectorsKinds"></div>
       <button id="chatConnectorsRefresh">Refresh</button><button id="chatConnectorsClose">Close</button>
       <ul id="chatConnectorsList"></ul><div id="chatConnectorsStatus"></div></dialog>`);
     window.api=async(url,options={})=>{
       if(options.body){window.lastChange=JSON.parse(options.body);return {ok:true};}
       return {connectors:url.includes('source=mcp')?[{managed:true,name:'Calendar',key:'calendar',
         project_name:'Test project',project_id:'team',project_enabled:true,chat_enabled:true,
         available:true,selected:true,kinds:['mcp']}]:[]};
     };
   });
   await page.addScriptTag({url:'/static/connector-icons.js'});
   await page.addScriptTag({url:'/static/chat-connectors.js'});
   await page.locator('#chatConnectorsButton').click();
   await page.getByRole('checkbox').uncheck();
   assert.equal(await page.evaluate(()=>window.lastChange.project_id),'team');
   assert.equal(await page.getByRole('switch').isDisabled(),true);
   await page.getByRole('checkbox').check();
   assert.equal(await page.getByRole('switch').isDisabled(),false);
   await page.getByRole('switch').click();
   assert.equal(await page.evaluate(()=>window.lastChange.project_id),undefined);
   assert.equal(await page.getByRole('checkbox').isChecked(),true);
   await page.close();
  }
  console.log('Project creation rendered journeys passed at desktop and mobile widths');
 }finally{await browser.close()}
})().catch(error=>{console.error(error);process.exitCode=1});
