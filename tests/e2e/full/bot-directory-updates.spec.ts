import {execFileSync} from 'node:child_process';
import path from 'node:path';
import {test, expect, auth} from './fixtures';

test('BOT TEAM UPDATES opens task and scout bubbles directly from the directory', async ({page}, info) => {
  const repo = process.cwd();
  for (const args of [[], ['--org-task']]) {
    execFileSync(process.env.QA_RUNTIME_PYTHON!, [path.join(repo,'scripts/e2e/seed_findings.py'), ...args], {
      env:{...process.env,HERMES_WEBUI_AGENT_DIR:auth.engine,PYTHONPATH:[process.env.PYTHONPATH,repo,auth.engine].join(path.delimiter)},
    });
  }
  await page.addInitScript(() => {
    if (window !== window.top) return;
    for (const user of ['admin@example.test','local']) localStorage.setItem('synthpulse-help:'+user+':tour_offer:v1','shown');
  });
  await page.goto('/');
  await page.locator('.rail [data-panel="profiles"]').click();
  const team = page.locator('#botDirectory');
  const research = team.locator('article').filter({has:page.locator('[data-bot-open="qa-research"]')});
  const bubble = page.getByRole('dialog',{name:'Bot updates'});
  await expect(research).toBeVisible();
  for (const [layout,width] of [['grid',1440],['list',390]] as const) {
    await page.setViewportSize({width,height:900});
    await page.evaluate(() => closeMobileSidebar());
    await team.locator('[data-bot-layout="'+layout+'"]').click();
    await research.locator('[data-updates="alerts"]').click({timeout:5000});
    await expect(bubble).toContainText('Two suppliers have confirmed stock.');
    await expect(bubble).not.toContainText('Three customer interviews');
    await page.keyboard.press('Escape');
    await expect(research.locator('[data-updates="alerts"]')).toBeFocused();
    await research.locator('[data-updates="scouts"]').click();
    await expect(bubble).toContainText('Three customer interviews');
    await bubble.getByRole('button',{name:'Next update'}).click();
    await expect(bubble).toContainText('A new supplier');
    await expect(bubble).not.toContainText('Private report for Alice');
    await page.keyboard.press('Escape');
    expect(await research.evaluate(el => el.scrollWidth <= el.clientWidth + 1)).toBe(true);
    await research.screenshot({path:info.outputPath('botteam-'+layout+'.png')});
  }
  await team.locator('#botDirectorySearch').fill('research');
  await expect(team.locator('article')).toHaveCount(1);
  const summary = team.locator('.bot-directory-summary');
  await summary.locator('[data-updates="alerts"]').click();
  await expect(bubble).toContainText('Two suppliers');
  await expect(bubble.locator('nav')).toHaveCount(0);
  await bubble.getByRole('button',{name:'Discuss in chat'}).click();
  await expect(page.locator('#composerSelectionChips')).toContainText('Two suppliers');
});

test('BOT TEAM UPDATES retries a failed feed and refreshes badges when a new alert arrives', async ({page}) => {
  const makeRow = (id, kind, text, at) => ({job_id:id, kind, body:text, at,
    job_name:id, store:'default', profile:'default', responsible:'qa-research', bot:'Research',
    session_id:'fixture', run_at:new Date(at*1000).toISOString(), status:'ok'});
  const quiet = makeRow('scout','scout','The briefing is ready.',100);
  const alert = makeRow('order','task','The order was confirmed.',200);
  let available = false, completed = false;
  await page.route('**/api/me/findings?surface=org', route => available
    ? route.fulfill({json:{findings:completed ? [alert] : [], scout_findings:[quiet]}})
    : route.fulfill({status:503,json:{error:'Temporarily unavailable'}}));
  await page.goto('/'); await page.locator('.rail [data-panel="profiles"]').click();
  const team = page.locator('#botDirectory'), summary = team.locator('.bot-directory-summary');
  const retry = summary.getByRole('button',{name:'Reload bot updates'});
  await expect(retry).toBeVisible();
  available = true; await retry.click();
  await expect(summary.locator('[data-updates="scouts"]')).toBeVisible();
  await expect(team.locator('[data-updates="alerts"]')).toHaveCount(0);
  await expect(page.locator('.sp-bot-bubble')).toHaveCount(0);
  completed = true;
  await page.evaluate(at => SPOrgUpdates.notify([{job_id:'order', owner_profile:'default', completed_at:at}],
    () => { throw Error('The report should open in a bubble'); }, () => true), alert.at);
  await expect(page.locator('.sp-bot-bubble')).toContainText('The order was confirmed.');
  await expect(summary.locator('[data-updates="alerts"]')).toBeVisible();
  await page.keyboard.press('Escape');
  await team.locator('#botDirectorySearch').fill('no matching bot');
  await expect(summary.locator('[data-updates]')).toHaveCount(0);
});
