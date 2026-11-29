import {execFileSync} from 'node:child_process';
import path from 'node:path';
import {test, expect, auth} from './fixtures';

test('ORG UPDATES opens the assigned bot’s result in the original job chat', async ({page}, info) => {
  const repo = process.cwd();
  for (const args of [[], ['--org-task']]) {
    execFileSync(process.env.QA_RUNTIME_PYTHON!, [path.join(repo, 'scripts/e2e/seed_findings.py'), ...args], {
      env:{...process.env, HERMES_WEBUI_AGENT_DIR:auth.engine, PYTHONPATH:[process.env.PYTHONPATH,repo,auth.engine].join(path.delimiter)},
    });
  }
  await page.addInitScript(() => {
    if (window !== window.top) return;
    for (const user of ['admin@example.test','local']) localStorage.setItem('synthpulse-help:'+user+':tour_offer:v1','shown');
  });
  await page.goto('/');
  await expect(page.locator('.wp-hero')).toBeVisible();
  await page.evaluate(async () => { await switchPanel('profiles'); await openBotOrgChart(); });
  const feed = page.locator('#profileDetailBody .sp-org-updates');
  const badge = page.locator('.sp-update-pair').filter({has:page.locator('[data-name="qa-research"]')}).getByRole('button', {name:/Recent updates/});
  await badge.click();
  const bubble = page.getByRole('dialog', {name:'Bot updates'});
  await expect(bubble).toContainText('Two suppliers have confirmed stock.');
  await expect(bubble.getByRole('listitem').first()).toContainText('20 units by Friday');
  await expect(bubble).not.toContainText('"records"');
  await expect(bubble).not.toContainText('Private report for Alice');
  await bubble.getByRole('button', {name:'Read update'}).click();
  await expect(page.locator('.wp-finding-reader')).toContainText('Please hold 20 units');
  await page.locator('[data-reader-close]').click();
  await badge.click();
  await page.keyboard.press('Escape');
  await expect(bubble).toBeHidden();
  await expect(badge).toBeFocused();
  await expect(feed.getByRole('combobox')).toHaveValue('qa-research');
  await feed.getByRole('button', {name:'Findings for you'}).click();
  await expect(feed).toContainText('Three customer interviews');
  await expect(feed).not.toContainText('Private report for Alice');
  await feed.getByRole('button', {name:'Notifications'}).click();
  await expect(feed).not.toContainText('Three customer interviews');
  for (const width of [1440, 900, 390]) {
    await page.setViewportSize({width,height:900});
    await page.evaluate(() => closeMobileSidebar());
    await expect(feed).toContainText('Two suppliers have confirmed stock.');
    expect(await feed.evaluate(el => el.scrollWidth <= el.clientWidth + 1)).toBe(true);
    await badge.click();
    await expect(bubble).toBeVisible();
    const rect = await bubble.boundingBox();
    expect(rect!.x).toBeGreaterThanOrEqual(0);
    expect(rect!.x + rect!.width).toBeLessThanOrEqual(width);
    await bubble.screenshot({path:info.outputPath('bot-bubble-'+width+'.png')});
    await page.keyboard.press('Escape');
    await feed.screenshot({path:info.outputPath('org-updates-'+width+'.png')});
  }
  // Run one real poll with a muted scout in the same completion batch.
  const notices = await page.evaluate(async () => {
    const data = await api('/api/me/findings?surface=org');
    const alert = data.findings.find(r => r.job_id === 'qa-org-task');
    const quiet = data.scout_findings.find(r => r.responsible === 'qa-research');
    return [alert,quiet].map((r,i) => ({job_id:r.job_id, owner_profile:r.store, name:r.job_name,
      completed_at:r.at, status:'ok', toast:i === 0, badge:false, desktop:false}));
  });
  await page.route('**/api/crons/recent?*', route => route.fulfill({json:{completions:notices}}));
  await page.evaluate(async () => {
    clearInterval(_cronPollTimer); _cronPollTimer = null;
    const original = window.setInterval;
    let tick;
    try {
      window.setInterval = fn => { tick = fn; return 1; };
      startCronPolling();
    } finally { window.setInterval = original; _cronPollTimer = null; }
    await tick();
  });
  await expect(bubble).toContainText('Two suppliers');
  await expect(bubble.locator('nav')).toHaveCount(0);
  await expect(page.locator('#toast')).not.toContainText('Research update');
  await bubble.getByRole('button', {name:'Read update'}).click();
  const reader = page.getByRole('dialog');
  await expect(reader).toContainText('Supplier check');
  await expect(reader.locator('pre')).toBeHidden();
  await reader.getByRole('button', {name:'Discuss in chat'}).click();
  await expect(page.locator('#composerSelectionChips')).toContainText('Two suppliers');
  await expect(page.locator('#composerSelectionChips')).not.toContainText('"records"');
  const card = page.locator('#msgInner .sp-chat-report').filter({hasText:'Supplier check'}).last();
  await expect(card).toBeVisible();
  await expect(card.locator('.sp-brief-points').first()).toContainText('20 units by Friday');
  await expect(card.locator('pre')).toBeHidden();
  await card.locator('summary', {hasText:'Technical details'}).click();
  await expect(card.locator('pre')).toContainText('"records":2');
  await page.evaluate(() => renderMessages());
  await expect(card.locator('pre')).toBeVisible();
  await expect(page.locator('#msg')).toBeEmpty();
  await page.evaluate(() => SPOrg.show('chart'));
  const studio = page.locator('#mainOrganisation .sp-org-updates');
  await expect(studio).toContainText('Two suppliers');
  const external = studio.locator('article').filter({hasText:'Daily bulletin'});
  await expect(external).toContainText('The task finished.');
  await external.getByRole('button', {name:'View task'}).click();
  await expect.poll(() => page.evaluate(() => _currentPanel === 'tasks' && _currentCronDetail?.id)).toBe('qa-org-external');
});
