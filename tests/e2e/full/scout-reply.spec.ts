import {execFileSync} from 'node:child_process';
import path from 'node:path';
import {test, expect, auth} from './fixtures';

test('SCOUT REPLY continues the conversation inside the update without switching bots', async ({page}, info) => {
  test.setTimeout(90_000);
  const repo = process.cwd();
  execFileSync(process.env.QA_RUNTIME_PYTHON!, [path.join(repo, 'scripts/e2e/seed_findings.py')], {
    env:{...process.env, HERMES_WEBUI_AGENT_DIR:auth.engine, PYTHONPATH:[process.env.PYTHONPATH, repo, auth.engine].join(path.delimiter)},
  });
  const starts: any[] = [], switches: string[] = [];
  page.on('request', req => {
    if (req.url().includes('/api/chat/start')) starts.push(req.postDataJSON());
    if (req.url().includes('/api/profile/switch')) switches.push(req.url());
  });
  await page.goto('/');
  const tour = page.locator('#spHelpCard[data-kind="tour_offer"] .sp-help-btn').first();
  await page.addLocatorHandler(tour, async () => { await tour.click(); });
  const feed = page.locator('[data-wp-findings]');
  await feed.getByRole('button', {name:'Earlier updates (1)'}).click();
  // The oldest report belongs to qa-research while the default bot is active.
  await feed.locator('article:visible').last().getByRole('button', {name:'Read update'}).click();
  const reader = page.getByRole('dialog');
  await page.screenshot({path:info.outputPath('reader.png')});
  await reader.getByLabel('Reply to this update').fill('Make the draft shorter');
  await reader.getByRole('button', {name:'Send', exact:true}).click();
  const pane = page.frameLocator('.wp-reader-chat');
  await expect(pane.locator('#messages')).toContainText('Make the draft shorter', {timeout:45_000});
  await expect.poll(() => starts.length).toBe(1);
  expect(starts[0].message).toContain('new supplier');
  expect(starts[0].message).not.toContain('revised proposal');
  await expect(pane.locator('#btnSend')).toBeVisible();
  await expect(pane.locator('.rail')).toBeHidden();
  await expect(pane.locator('.sidebar')).toBeHidden();
  await expect(pane.locator('#chatBotRoster')).toBeHidden();
  await expect(pane.locator('#msg')).toHaveAttribute('placeholder', /Research/);
  await expect(pane.locator('.msg-role-name').last()).toHaveText('Research');
  const status = () => page.evaluate(async id => (await (await fetch('/api/session?messages=1&session_id=' + id)).json()).session, starts[0].session_id);
  await expect.poll(async () => { const s = await status(); return !s.active_stream_id && s.messages.at(-1).role; }, {timeout:30_000}).toBe('assistant');
  expect((await status()).profile).toBe('qa-research');
  await pane.locator('#msg').fill('Second message');
  await pane.locator('#btnSend').click();
  await expect.poll(() => starts.length).toBe(2);
  expect(starts[1].session_id).toBe(starts[0].session_id);
  expect(switches).toEqual([]);
  expect(await page.evaluate(() => S.activeProfile)).toBe('default');
  for (const width of [1440, 900, 390]) {
    await page.setViewportSize({width, height:900});
    expect(await reader.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
    expect((await page.locator('.wp-reader-chat').boundingBox())!.height).toBeGreaterThan(260);
    await page.screenshot({path:info.outputPath('inline-chat-' + width + '.png')});
  }
  await reader.getByRole('button', {name:'Close update'}).click();
  await expect(page.locator('.wp-hero')).toBeVisible();
});
