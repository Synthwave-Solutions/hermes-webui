const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const ui=fs.readFileSync(require.resolve('../static/ui.js'),'utf8');
const monitor=ui.slice(ui.indexOf('const AGENT_HEALTH_INTERVAL_MS='),ui.indexOf('function startAgentHealthMonitor('));
function setup(method='auth_disabled'){
  const elements={}, calls=[];
  const context={
    window:{__GOV_ME__:{method}}, document:{visibilityState:'visible'},
    $:id=>elements[id]??={hidden:true,classList:{add(){},remove(){}}},
    setTimeout(){},showToast(){},api:async route=>{
      calls.push(route);
      if(route==='/api/health/restart')return {ok:true};
      return context.result;
    },
    result:{alive:false,gateway_chat:{enabled:true,backend:'gateway'}}
  };
  vm.runInNewContext(monitor,context);
  return {context,calls,banner:context.$('agentHealthBanner')};
}
test('an unrelated gateway failure does not mark a local chat offline',async()=>{
  for(const method of ['session','auth_disabled']){
    const {context,banner}=setup(method);
    if(method==='auth_disabled') context.result.gateway_chat={enabled:false,backend:'legacy'};
    await context.pollAgentHealth();
    assert.equal(banner.hidden,true);
  }
});
test('gateway chat alerts on failure and clears on recovery',async()=>{
  const {context,banner}=setup();
  await context.pollAgentHealth();
  assert.equal(banner.hidden,false);
  context.result.alive=true;
  await context.pollAgentHealth();
  assert.equal(banner.hidden,true);
});
test('a stale alert cannot restart a recovered gateway or a local chat',async()=>{
  for(const result of [{alive:true},{alive:null},{alive:false,gateway_chat:{enabled:false,backend:'legacy'}}]){
    const {context,banner,calls}=setup();
    await context.pollAgentHealth();
    context.result=result;
    await context.restartGatewayService();
    assert.equal(calls.includes('/api/health/restart'),false);
    assert.equal(banner.hidden,true);
  }
});
test('an outage confirmed at click time permits one restart',async()=>{
  const {context,banner,calls}=setup();
  await context.pollAgentHealth();
  await context.restartGatewayService();
  assert.equal(calls.filter(x=>x==='/api/health/restart').length,1);
  assert.equal(banner.hidden,true);
});
test('projects and group chats stay local even when gateway mode is configured',async()=>{
  for(const session of [{project_id:'project'},{participants:['member']},{bot_participants:['bot']}]){
    const {context,banner}=setup();
    context.S={session};
    await context.pollAgentHealth();
    assert.equal(banner.hidden,true);
  }
});
