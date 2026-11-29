import {test,expect,open,api,auth} from './fixtures';

test('STUDIO PORTFOLIO team interview, scoped Gantt, ownership and agent preparation',async({page},info)=>{
  await page.addInitScript(()=>{if(window===window.top)for(const u of ['local','admin@example.test'])localStorage.setItem('synthpulse-help:'+u+':tour_offer:v1','shown');});
  await open(page);
  expect((await api(page,'/api/org/structure',{op:'department.save',key:'service',name:'Service'})).status).toBe(200);
  expect((await api(page,'/api/org/structure',{op:'team.save',department:'service',name:'Intake',members:['alice@example.test']})).status).toBe(200);
  await page.evaluate(async()=>{const w=window as any;await w.switchPanel('studio');w.SPStudio.setTab('usecases');});
  const scope=page.locator('[data-st-audience]');
  await scope.selectOption('department|service');
  await expect(page.locator('[data-scope-hint]')).toContainText('Department members');
  await scope.selectOption('team|service/intake');
  const creation=page.waitForResponse(r=>r.url().endsWith('/api/studio/usecase')&&r.request().method()==='POST');
  await page.locator('.st-workshop-entry [data-st-new]').click();
  const doc=await (await creation).json();
  expect(doc.scan_scope).toBe('team');
  expect(doc.team).toBe('service/intake');
  await expect(page.locator('.st-interview-question')).toContainText('your team');
  await page.locator('[data-st-answer]').click();
  await page.locator('[data-st-send] textarea').fill('Prijzen ontbreken bij nieuwe aanvragen.');
  await page.locator('[data-st-send] button[type=submit]').click();
  await expect(page.locator('.st-tree')).toContainText('Prijscheck bij ontvangst');
  for(const [title,workstream,impact,effort] of [
    ['Dossiers compleet bij overdracht','Dossierkwaliteit',5,2],['Bezetting voor de volgende week','Capaciteitsplanning',4,4]]){
    expect((await api(page,'/api/studio/usecase',{title,scan_scope:'team',team:'service/intake',
      roadmap_settings:{workstream},opportunities:[{title,impact,effort}]})).status).toBe(200);
  }
  await page.locator('.st-canvas [data-st-hub-go=roadmap]').click();
  const row=page.locator('[data-ucp-row="'+doc.id+'"]');
  await expect(row).toBeVisible();
  for(const [level,value] of [['person','admin@example.test'],['team','service/intake'],['department','service']]){
    await page.locator('[data-ucp-view="'+level+'"]').click();
    await page.locator('[data-ucp-filter]').selectOption(value);
    await expect(row).toBeVisible();
  }
  await page.locator('[data-ucp-view=org]').click();
  await row.locator('.rm-bar, .rm-off').click();
  const dialog=page.getByRole('dialog');
  await expect(dialog).toContainText('Minder navragen');
  await dialog.locator('summary').click();
  await dialog.locator('input[name=workstream]').fill('Klantaanvragen');
  await dialog.locator('input[name=start]').fill('2027-02-01');
  await dialog.locator('button[type=submit]').click();
  await expect(page.locator('.rm-group-head').filter({hasText:'Klantaanvragen'})).toBeVisible();
  await page.evaluate(()=>(window as any).setLocale('nl'));
  await page.locator('[data-ucp-view=team]').click();
  await page.locator('[data-ucp-filter]').selectOption('service/intake');
  await page.locator('.ucp').screenshot({path:info.outputPath('roadmap-desktop.png')});
  await page.setViewportSize({width:390,height:844});
  await row.locator('.rm-title').click();
  await expect(dialog).toContainText('Klantaanvragen');
  await dialog.screenshot({path:info.outputPath('roadmap-details-mobile.png')});
  expect(await dialog.evaluate(el=>el.scrollWidth<=el.clientWidth+1)).toBe(true);
  await dialog.locator('[data-agent]').click();
  await expect(page.locator('.st-pilot')).toContainText('Elke afwijking gaat naar Verkoop',{timeout:30000});
  const saved=(await api(page,'/api/studio/usecase?id='+doc.id)).body;
  expect(saved.selected).toBe('o1s1');
  expect(saved.phase).toBe('playbook');
  expect(saved.build_log).toEqual([]);
});

test('STUDIO MATRIX alternative opens an independent design from its Gantt bar',async({page})=>{
  await open(page);
  const seed=(await api(page,'/api/studio/usecase',{title:'Ordercontrole',selected:'o1s1',goals:[{name:'Correcte orders'}],
    opportunities:[{id:'o1',title:'Foutieve invoer',goal:'Correcte orders',solutions:[
      {id:'o1s1',title:'Veldcheck',impact:4,effort:2},{id:'o1s2',title:'Conceptcorrectie',impact:5,effort:3}]}]})).body;
  await page.evaluate(async()=>{const w=window as any;await w.switchPanel('studio');w.SPStudio.setTab('roadmap');});
  await page.locator('[data-ucp-mode=matrix]').click();
  const row=page.locator('[data-ucp-row]').filter({has:page.getByRole('button',{name:'Conceptcorrectie',exact:true})});
  await row.locator('.rm-title').click();
  const dialog=page.getByRole('dialog');
  await expect(dialog).toContainText('Correcte orders');
  // An alternative can be pinned before there is an independent case.
  await dialog.locator('summary').click();
  await dialog.locator('input[name=start]').fill('2027-04-05');
  await dialog.getByRole('button',{name:'Save schedule'}).click();
  await expect(dialog).toHaveCount(0);
  await row.locator('.rm-title').click();
  await expect(dialog).toContainText('2027-04-05');
  const request=page.waitForResponse(r=>r.url().endsWith('/api/studio/usecase')&&r.request().postDataJSON()?.from_matrix===seed.id);
  await dialog.locator('[data-agent]').click();
  const fork=await (await request).json();
  expect(fork.id).not.toBe(seed.id);
  expect(fork.roadmap_settings.start).toBe('2027-04-05');
  await expect(page.locator('.st-pilot')).toBeVisible({timeout:30000});
  expect((await api(page,'/api/studio/usecase?id='+seed.id)).body.selected).toBe('o1s1');
  expect((await api(page,'/api/studio/usecase?id='+fork.id)).body.selected).toBe('o1s2');
  await page.locator('[data-st-back]').click();
  await expect(page.locator('[data-ucp-mode=matrix]')).toHaveAttribute('aria-pressed','true');
  await expect(page.locator('[data-ucp-row="'+fork.id+'"]')).toHaveCount(1);
});

test('STUDIO GANTT moves persist after dragging, keyboard confirmation and touch',async({page},info)=>{
  await open(page);
  const monday=new Date();
  monday.setUTCHours(0,0,0,0);
  monday.setUTCDate(monday.getUTCDate()-(monday.getUTCDay()+6)%7);
  const week=(n:number)=>new Date(+monday+n*7*86400000).toISOString().slice(0,10);
  const seed=(await api(page,'/api/studio/usecase',{title:'Controle bij orderintake',roadmap_settings:{
    workstream:'Orderkwaliteit',weeks:2,start:week(0)},opportunities:[{title:'Ordercontrole',impact:5,effort:2}]})).body;
  await page.evaluate(async()=>{const w=window as any;await w.switchPanel('studio');w.SPStudio.setTab('roadmap');});
  const row=page.locator('[data-ucp-row="'+seed.id+'"]'), bar=row.locator('[data-ucp-move]');
  const stored=async()=>(await api(page,'/api/studio/usecase?id='+seed.id)).body.roadmap_settings.start;
  await bar.scrollIntoViewIfNeeded();
  const geometry=async()=>{
    const box=(await bar.boundingBox())!;
    const width=(await row.locator('.rm-track').boundingBox())!.width;
    const weeks=Number(await page.locator('[data-ucp-span]').inputValue());
    return {x:box.x+box.width/2,y:box.y+box.height/2,step:width/weeks};
  };
  const pos=await geometry();
  await page.mouse.move(pos.x,pos.y);await page.mouse.down();
  await page.mouse.move(pos.x+2*pos.step,pos.y,{steps:8});
  await expect(bar).toHaveClass(/ucp-moving/);
  expect(await stored()).toBe(week(0));
  await page.mouse.up();
  await expect(page.locator('[data-ucp-status]')).toContainText(week(2));
  expect(await stored()).toBe(week(2));
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await bar.press('ArrowLeft');await bar.press('Escape');
  await expect(bar).not.toHaveClass(/ucp-moving/);
  expect(await stored()).toBe(week(2));
  await bar.press('ArrowLeft');await bar.press('Enter');
  await expect(page.locator('[data-ucp-status]')).toContainText(week(1));
  expect(await stored()).toBe(week(1));
  // A concurrent edit must survive a move from the stale chart.
  await api(page,'/api/studio/usecase',{id:seed.id,roadmap_settings:{start:week(0)}});
  await bar.press('ArrowRight');await bar.press('Enter');
  await expect(page.locator('[data-ucp-status]')).toContainText('changed');
  expect(await stored()).toBe(week(0));
  await page.locator('[data-ucp-span]').selectOption('26');
  await expect(page.locator('.ucp .rm-weeks .rm-track span')).toHaveCount(26);
  await page.locator('[data-shift="26"]').click();
  await expect(row.locator('.rm-off')).toBeVisible();
  await page.locator('[data-shift="0"]').click();
  await expect(bar).toBeVisible();
  await page.evaluate(()=>(window as any).setLocale('nl'));
  await page.locator('[data-ucp-span]').selectOption('12');
  await page.locator('.ucp').screenshot({path:info.outputPath('gantt-desktop.png')});
  await page.setViewportSize({width:390,height:844});
  await page.locator('[data-ucp-span]').selectOption('6');
  const previous=await page.locator('[data-shift="-6"]').boundingBox();
  const next=await page.locator('[data-shift="6"]').boundingBox();
  expect(previous!.y).toBeCloseTo(next!.y,0);
  await bar.scrollIntoViewIfNeeded();
  const touch=await page.context().newCDPSession(page);
  await touch.send('Emulation.setTouchEmulationEnabled',{enabled:true});
  const p=await geometry();
  await touch.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x:p.x,y:p.y}]});
  for(let i=1;i<=5;i++)await touch.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:[{x:p.x+i*p.step/5,y:p.y}]});
  await touch.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});
  await expect(page.locator('[data-ucp-status]')).toContainText(week(1));
  expect(await stored()).toBe(week(1));
  await bar.evaluate(el=>el.scrollIntoView({block:'center',inline:'nearest'}));
  await page.screenshot({path:info.outputPath('gantt-mobile.png')});
});

test.describe('roadmap member',()=>{
  test.use({user:'bob'});
  test('STUDIO GANTT member defaults to self and cannot request the organisation',async({page,playwright})=>{
    const admin=await playwright.request.newContext({baseURL:auth.base_url,extraHTTPHeaders:{Cookie:auth.cookie_name+'='+auth.cookies.admin}});
    try{
      await admin.post('/api/org/structure',{data:{op:'department.save',key:'delivery',name:'Delivery'}});
      await admin.post('/api/org/structure',{data:{op:'team.save',department:'delivery',name:'Planning',members:['bob@example.test']}});
      const result=await admin.post('/api/studio/usecase',{data:{title:'Teamcapaciteit',scan_scope:'team',team:'delivery/planning'}});
      expect(result.status()).toBe(200);
    }finally{await admin.dispose();}
    await open(page);
    await page.evaluate(async()=>{const w=window as any;await w.switchPanel('studio');w.SPStudio.setTab('roadmap');});
    await expect(page.locator('[data-ucp-view=person]')).toHaveAttribute('aria-pressed','true');
    await expect(page.locator('[data-ucp-filter]')).toHaveValue('bob@example.test');
    await page.locator('[data-ucp-view=team]').click();
    await expect(page.locator('[data-ucp-filter]')).toHaveValue('delivery/planning');
    await expect(page.getByRole('button',{name:'Teamcapaciteit',exact:true})).toBeVisible();
    await expect(page.locator('[data-ucp-view=org]')).toHaveCount(0);
    expect((await api(page,'/api/studio/usecases?view=roadmap&level=org')).status).toBe(403);
    expect((await api(page,'/api/studio/usecases?view=roadmap&level=team&target=outside/private')).status).toBe(403);
  });
});
