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
  await page.goto('/');
  const tour = page.locator('#spHelpCard[data-kind="tour_offer"] .sp-help-btn').first();
  await page.addLocatorHandler(tour, () => tour.click());
  await expect(page.locator('.wp-hero')).toBeVisible();
  await page.evaluate(async () => { await switchPanel('profiles'); await openBotOrgChart(); });
  const feed = page.locator('#profileDetailBody .sp-org-updates');
  const badge = page.locator('.sp-update-pair').filter({has:page.locator('[data-name="qa-research"]')}).getByRole('button', {name:/Recent updates/});
  await badge.click();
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
    await feed.screenshot({path:info.outputPath('org-updates-'+width+'.png')});
  }
  await feed.getByRole('button', {name:'Read update'}).first().click();
  const reader = page.getByRole('dialog');
  await expect(reader).toContainText('Supplier check');
  await expect(reader.locator('pre')).toBeHidden();
  await reader.getByRole('button', {name:'Discuss in chat'}).click();
  await expect(page.locator('#composerSelectionChips')).toContainText('Two suppliers');
  await expect(page.locator('#composerSelectionChips')).not.toContainText('"records"');
  const card = page.locator('#msgInner .sp-chat-report').filter({hasText:'Supplier check'}).last();
  await expect(card).toBeVisible();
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
