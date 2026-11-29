import {test,expect,open,api} from './fixtures';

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
  const request=page.waitForResponse(r=>r.url().endsWith('/api/studio/usecase')&&r.request().postDataJSON()?.from_matrix===seed.id);
  await dialog.locator('[data-agent]').click();
  const fork=await (await request).json();
  expect(fork.id).not.toBe(seed.id);
  await expect(page.locator('.st-pilot')).toBeVisible({timeout:30000});
  expect((await api(page,'/api/studio/usecase?id='+seed.id)).body.selected).toBe('o1s1');
  expect((await api(page,'/api/studio/usecase?id='+fork.id)).body.selected).toBe('o1s2');
  await page.locator('[data-st-back]').click();
  await expect(page.locator('[data-ucp-mode=matrix]')).toHaveAttribute('aria-pressed','true');
  await expect(page.locator('[data-ucp-row="'+fork.id+'"]')).toHaveCount(1);
});
