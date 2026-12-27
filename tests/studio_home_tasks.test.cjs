// Run with node --test tests/studio_home_tasks.test.cjs. A blank page, the real
// scripts and a stand-in for api(): no server and no production data.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');

const STATIC = path.resolve(__dirname, '../static');
const PAGE = `<!doctype html><html lang="nl" class="dark"><head><meta name="viewport" content="width=device-width, initial-scale=1"></head><body>
  <nav><button class="nav-tab" data-panel="approvals"></button><button class="nav-tab" data-panel="governance"></button></nav>
  <main id="mainStudio" class="main-view"><div class="main-view-body"><p data-today-sub hidden></p><div data-sp-today></div>
    <form><input id="elsewhere"></form><div id="block"></div></div></main></body></html>`;

const JOB = (n, more) => ({id: 'job' + n, store: 'default', name: 'Taak ' + n, bot: 'sales', bot_label: 'Sales bot',
  state: 'failing', enabled: true, streak: 5, mine: true, error: 'geheime foutmelding', ...more});
const IDEA = (n, more) => ({id: 'p' + n, title: 'Idee ' + n, pain: 'Pijn ' + n, why: '', goal: '', impact: 4, effort: 2,
  building_block: 'task', source: 'chats', evidence_count: 12, evidence_label: '', ...more});
const SEEN = n => ({pain: 'Pijn ' + n, why: '', goal: '', impact: 4, effort: 2});
const attention = (jobs, more) => ({items: jobs.map(job => ({job, links: [], usecase: '', can_repair: true})), total: jobs.length, can_act: true, ...more});

async function open(t, {script, answers = {}, theme = 'dark', viewport = {width: 1440, height: 1000}, css = false, clock = false}) {
  const browser = await chromium.launch({executablePath: process.env.CHROMIUM_PATH || '/usr/bin/chromium'});
  t.after(() => browser.close());
  const page = await browser.newPage({viewport});
  page.setDefaultTimeout(3000);
  page.errors = [];
  page.on('pageerror', e => page.errors.push(e.message));
  await page.route('http://localhost/**', r => r.fulfill({contentType: 'text/html', body: PAGE}));
  if (clock) await page.clock.install();
  await page.goto('http://localhost/');
  await page.evaluate(answers => {
    // An answer is a value, {fail: status}, {none: true} for a 401 or {hold: true} for one the test releases.
    Object.assign(window, {
      answers, calls: [], opened: [], toasts: [], lives: [], reloads: 0, held: [],
      S: {activeProfile: 'test'}, __GOV_ME__: {email: 'test@example.test'}, SynthPulseWorkspace: {allowed: () => true, permitted: () => true},
      SPLive: {start: spec => lives.push(spec)}, showToast: (text, ms, type) => toasts.push([text, type]),
      switchPanel: panel => opened.push(panel),
      api: async (url, opts = {}) => {
        const body = opts.body && JSON.parse(opts.body);
        calls.push({url, method: opts.method || 'GET', retries: opts.retries, body});
        const key = body ? body.op : url.match(/view=(\w+)/)?.[1] || url;
        let answer = answers[key];
        if (answer && answer.hold) answer = await new Promise(resolve => held.push(resolve));
        if (answer && answer.none) return undefined;
        if (answer && answer.fail) throw Object.assign(new Error(answer.message || 'forbidden'), {status: answer.fail});
        return answer === undefined ? (body ? {ok: true} : {}) : structuredClone(answer);
      }
    });
  }, answers);
  if (theme === 'light') await page.evaluate(() => document.documentElement.classList.remove('dark'));
  if (css) {
    const sheets = [...fs.readFileSync(path.join(STATIC, 'index.html'), 'utf8').matchAll(/<link rel="stylesheet" href="static\/([^"?]+\.css)/g)].map(m => m[1]);
    for (const sheet of new Set([...sheets.filter(s => !s.startsWith('vendor/')), 'studio_proposals.css'])) await page.addStyleTag({path: path.join(STATIC, sheet)});
  }
  await page.addScriptTag({path: path.join(STATIC, script)});
  return page;
}
const home = page => page.evaluate(async () => { SPToday.mount(document.querySelector('[data-sp-today]')); await SPToday.refresh(true); });
const texts = (page, sel) => page.locator(sel).allTextContents();
const asked = (page, view) => page.evaluate(view => calls.filter(c => c.url.match(/view=(\w+)/)?.[1] === view).length, view);
const ops = page => page.evaluate(() => calls.filter(c => c.method === 'POST').map(c => ({...c.body, retries: c.retries})));
const TITLES = '.sp-today-failing .sp-today-item-title';
const focused = page => page.evaluate(() => ({...document.activeElement.dataset}));
// The second click of a double click lands on whatever the first one moved under the pointer.
async function doubleClick(page, selector, moved) {
  const box = await page.locator(selector).first().boundingBox();
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  for (const clickCount of [1, 2]) {
    await page.mouse.down({clickCount});
    await page.mouse.up({clickCount});
    await page.waitForFunction(moved);
  }
  assert.ok(await page.evaluate(({sel, x, y}) => !!document.elementFromPoint(x, y).closest(sel), {sel: selector, x: box.x + box.width / 2, y: box.y + box.height / 2}), 'nothing moved under the pointer');
}

// ── The card "Wacht op jou" ─────────────────────────────────────────────────

test('failing tasks count in the card and the greeting, not in the approvals badge', async t => {
  const page = await open(t, {script: 'today.js', answers: {
    '/api/kanban/waiting': {tasks: [{title: 'Controleer de offerte', assignee: 'sales', status: 'review'}]},
    '/api/governance/approvals/mine': {requests: [{status: 'pending'}]},
    '/api/governance/approvals': {pending: [{}, {}]},
    attention: attention([1, 2, 3, 4, 5].map(n => JOB(n, {streak: [5, 7228, 99, 100, 3][n - 1]})))}});
  await home(page);
  assert.equal(await page.textContent('[data-today-count]'), '8');       // 1 task, 2 request lines, 5 failing
  assert.equal(await page.textContent('[data-today-sub]'), '7 dingen wachten op jou.');
  assert.equal(await page.evaluate(() => SPToday.count()), 7);
  assert.deepEqual(await texts(page, '.nav-tab[data-panel=approvals] .sp-nav-count'), ['1']);
  assert.deepEqual(await texts(page, '.nav-tab[data-panel=governance] .sp-nav-count'), ['2']);

  assert.equal(await page.textContent('.sp-today-failing h4'), 'Taken die steeds mislukken5');
  assert.deepEqual(await texts(page, TITLES), ['Taak 1', 'Taak 2', 'Taak 3']);
  assert.equal(await page.textContent('[data-today-all]'), 'Toon alle 5');
  await page.fill('#spTodayInput', 'half getypte vraag');
  await page.click('[data-today-all]');
  assert.equal(await page.locator(TITLES).count(), 5);
  assert.equal(await page.getAttribute('[data-today-all]', 'aria-expanded'), 'true');
  assert.equal(await page.inputValue('#spTodayInput'), 'half getypte vraag');
  assert.deepEqual(await texts(page, '.sp-today-failing .sp-today-item-sub'), ['Sales bot · 5 keer achter elkaar mislukt',
    'Sales bot · meer dan 99 keer achter elkaar mislukt', 'Sales bot · 99 keer achter elkaar mislukt',
    'Sales bot · meer dan 99 keer achter elkaar mislukt', 'Sales bot · 3 keer achter elkaar mislukt']);
  assert.doesNotMatch(await page.textContent('.sp-today-waiting'), /geheime/);
  assert.equal(await page.locator('.sp-today [data-wp-open], .sp-today-failing [id]').count(), 0);
  await page.click('[data-today-all]');
  assert.equal(await page.locator(TITLES).count(), 3);
  assert.deepEqual(page.errors, []);
});

test('repair, workout and open hand the task to Studio once and report a failure', async t => {
  const page = await open(t, {script: 'today.js', answers: {attention: attention([JOB(1), JOB(2)])}});
  await home(page);
  // Without the module that does the work, the person hears that nothing happened.
  await page.click('[data-today-act=repair]');
  assert.deepEqual(await page.evaluate(() => toasts), [['Dat lukte niet. Probeer het later opnieuw.', 'error']]);
  await page.evaluate(() => {
    window.done = []; toasts.length = 0;
    const action = name => job => new Promise((resolve, reject) => { done.push([name, job.id, job.name]); window.finish = resolve; window.refuse = reject; });
    window.SPStudioTasks = {repair: action('repair'), workout: action('workout'), openTask: action('open')};
  });
  const row = page.locator('.sp-today-failing li').first(), repair = row.locator('[data-today-act=repair]');
  await repair.click();
  assert.ok(await repair.isDisabled());
  assert.ok(await row.locator('[data-today-act=workout]').isDisabled());
  assert.ok(await page.locator('.sp-today-failing li').nth(1).locator('[data-today-act=repair]').isEnabled());
  await page.evaluate(() => SPToday.refresh(true));                      // a background refresh does not free the button
  assert.ok(await repair.isDisabled());
  await page.evaluate(() => document.querySelector('[data-today-act=repair]').click());
  await page.evaluate(() => finish());
  await page.waitForFunction(() => !document.querySelector('[data-today-act=repair]').disabled);
  await row.locator('[data-today-act=workout]').click();
  await page.evaluate(() => refuse(Object.assign(new Error('De use case bestaat niet meer'), {status: 404})));
  await page.waitForFunction(() => toasts.length === 1);
  assert.ok(await row.locator('[data-today-act=workout]').isEnabled());
  await row.locator('[data-today-act=openTask]').click();
  await page.evaluate(() => refuse(Object.assign(new Error('internal_error'), {status: 500})));
  await page.waitForFunction(() => toasts.length === 2);
  assert.deepEqual(await page.evaluate(() => done), [['repair', 'job1', 'Taak 1'], ['workout', 'job1', 'Taak 1'], ['open', 'job1', 'Taak 1']]);
  assert.deepEqual(await page.evaluate(() => toasts.map(x => x[0])), ['De use case bestaat niet meer', 'Dat lukte niet. Probeer het later opnieuw.']);
  assert.deepEqual(await page.evaluate(() => opened), []);
  assert.deepEqual(page.errors, []);
});

test('hiding a task can be undone and is not overtaken by an older answer', async t => {
  const all = attention([JOB(1), JOB(2)]), left = attention([JOB(2)]);
  const page = await open(t, {script: 'today.js', answers: {attention: all}});
  await home(page);
  // A refresh is on its way with the old list when the person hides the first task.
  await page.evaluate(() => { answers.attention = {hold: true}; void SPToday.refresh(true); });
  await page.waitForFunction(() => held.length === 1);
  await page.click('[data-today-act=hide]');
  await page.waitForFunction(() => calls.some(c => c.body && c.body.op === 'dismiss'));
  await page.evaluate(({all, left}) => { answers.attention = left; held[0](all); }, {all, left});
  await page.waitForSelector('[data-today-undo]');
  assert.deepEqual(await texts(page, TITLES), ['Taak 2']);
  assert.equal(await page.textContent('[data-today-count]'), '1');
  assert.match(await page.textContent('.sp-today-undo'), /^Taak 1 is verborgen\./);

  await page.evaluate(all => { answers.attention = all; }, all);
  await page.click('[data-today-undo]');
  await page.waitForFunction(() => document.querySelectorAll('.sp-today-failing li').length === 2);
  assert.equal(await page.locator('[data-today-undo]').count(), 0);
  assert.deepEqual(await ops(page), [{op: 'dismiss', job_id: 'job1', retries: 0}, {op: 'restore', job_id: 'job1', retries: 0}]);

  // A refused hide leaves the task where it is.
  await page.evaluate(() => { answers.dismiss = {fail: 403}; });
  await page.click('[data-today-act=hide]');
  await page.waitForFunction(() => toasts.length === 1);
  assert.deepEqual(await page.evaluate(() => toasts[0]), ['Je mag dit niet doen. Vraag je beheerder om toegang.', 'error']);
  assert.equal(await page.locator('.sp-today-failing li').count(), 2);
  assert.equal(await page.locator('[data-today-undo]').count(), 0);
  assert.deepEqual(page.errors, []);
});

test('the undo line goes away by itself and the empty text returns', async t => {
  const page = await open(t, {script: 'today.js', clock: true, answers: {attention: attention([JOB(1)])}});
  await home(page);
  assert.doesNotMatch(await page.textContent('[data-today-waiting]'), /Niets wacht op jou/);
  await page.evaluate(() => { answers.attention = {items: [], total: 0}; });
  await page.click('[data-today-act=hide]');
  await page.waitForSelector('[data-today-undo]');
  assert.match(await page.textContent('[data-today-waiting]'), /Niets wacht op jou\..*Taak 1 is verborgen/);
  assert.equal(await page.textContent('[data-today-sub]'), 'Niets wacht op jou.');
  assert.ok(await page.locator('[data-today-count]').isHidden());
  await page.clock.runFor(10500);
  assert.equal(await page.textContent('[data-today-waiting]'), 'Niets wacht op jou.');
});

test('a keyboard user keeps the focus while hiding, undoing and refreshing', async t => {
  const page = await open(t, {script: 'today.js', answers: {attention: attention([JOB(1), JOB(2)])}});
  await home(page);
  await page.focus('[data-today-act=repair]');
  await page.evaluate(() => SPToday.refresh(true));
  assert.deepEqual(await focused(page), {todayAct: 'repair', todayJob: 'job1'});
  await page.focus('[data-today-act=hide]');
  await page.evaluate(left => { answers.attention = left; }, attention([JOB(2)]));
  await page.keyboard.press('Enter');
  await page.waitForFunction(() => document.activeElement.hasAttribute('data-today-undo'));
  await page.evaluate(all => { answers.attention = all; }, attention([JOB(1), JOB(2)]));
  await page.keyboard.press('Enter');
  await page.waitForFunction(() => document.activeElement.dataset.todayAct === 'openTask');
  assert.deepEqual(await focused(page), {todayAct: 'openTask', todayJob: 'job1'});
});

test('a list that changes in the background gives the focus back to the same button', async t => {
  const page = await open(t, {script: 'today.js', clock: true, answers: {
    '/api/kanban/waiting': {tasks: [1, 2, 3].map(n => ({title: 'Kaart ' + n, assignee: 'sales', status: 'review'}))},
    attention: attention([1, 2, 3, 4, 5].map(n => JOB(n)))}});
  await home(page);
  await page.focus('[data-today-all]');
  await page.keyboard.press('Enter');
  assert.deepEqual(await focused(page), {todayAll: ''});
  await page.evaluate(left => { answers.attention = left; }, attention([2, 3, 4, 5].map(n => JOB(n))));
  await page.click('[data-today-act=hide]');
  await page.waitForSelector('[data-today-undo]');
  // The line to undo goes away while the person is at another task.
  await page.focus('[data-today-act=workout][data-today-job=job4]');
  await page.clock.runFor(10500);
  assert.equal(await page.locator('[data-today-undo]').count(), 0);
  assert.deepEqual(await focused(page), {todayAct: 'workout', todayJob: 'job4'});
  // Buttons that look the same keep their place too.
  await page.locator('[data-today-go=approvals]').nth(2).focus();
  await page.evaluate(async one => { answers.attention = one; await SPToday.refresh(true); }, attention([JOB(3)]));
  assert.equal(await page.evaluate(() => document.activeElement.closest('li').querySelector('.sp-today-item-title').textContent), 'Kaart 3');
});

test('a double click hides one task, not also the next one', async t => {
  const page = await open(t, {script: 'today.js', css: true, answers: {attention: attention([JOB(1), JOB(2), JOB(3)])}});
  await home(page);
  await page.evaluate(left => { answers.attention = left; }, attention([JOB(2), JOB(3)]));
  await doubleClick(page, '[data-today-act=hide]', () => document.querySelectorAll('.sp-today-failing li').length === 2);
  assert.deepEqual(await ops(page), [{op: 'dismiss', job_id: 'job1', retries: 0}]);
});

test('someone without the Tasks screen is never asked about failing tasks', async t => {
  const page = await open(t, {script: 'today.js', answers: {attention: attention([JOB(1)]), '/api/me/findings?surface=scouts': {findings: []}}});
  await page.evaluate(() => { __GOV_ME__ = undefined; window.may = false; SynthPulseWorkspace.permitted = panel => panel !== 'tasks' || may; });
  await home(page);
  assert.equal(await asked(page, 'attention'), 0);
  assert.equal(await page.textContent('[data-today-waiting]'), 'Niets wacht op jou.');
  await page.click('[data-today-live]');
  await page.waitForFunction(() => lives.length === 1);
  assert.doesNotMatch(await page.evaluate(() => lives[0].context), /niet beschikbaar/);
  // The navigation was only late: the next look asks, also right after the previous one.
  await page.evaluate(async () => { may = true; __GOV_ME__ = {email: 'test@example.test'}; await SPToday.refresh(false); });
  assert.deepEqual(await texts(page, TITLES), ['Taak 1']);
});

test('someone who may only read tasks can open a failing task and nothing else', async t => {
  const page = await open(t, {script: 'today.js', css: true, answers: {attention: attention([JOB(1), JOB(2)], {can_act: false})}});
  await home(page);
  assert.deepEqual(await page.locator('.sp-today-failing button').evaluateAll(all => all.map(b => b.dataset.todayAct)), ['openTask', 'openTask']);
  await page.evaluate(() => { window.SPStudioTasks = {openTask: async job => { opened.push(job.id); }}; });
  await page.click('[data-today-act=openTask]');
  assert.deepEqual(await page.evaluate(() => opened), ['job1']);
});

test('empty, missing and refused answers never break the card', async t => {
  const page = await open(t, {script: 'today.js', answers: {attention: null}});
  await home(page);
  for (const answer of [null, {}, {items: null}, {items: []}, {items: [null, {}, {job: {}}]}]) {
    await page.evaluate(async answer => { answers.attention = answer; await SPToday.refresh(true); }, answer);
    assert.equal(await page.textContent('[data-today-waiting]'), 'Niets wacht op jou.', JSON.stringify(answer));
    assert.equal(await page.textContent('[data-today-sub]'), 'Niets wacht op jou.');
  }
  // A server error is asked again, a refusal is not.
  const before = await asked(page, 'attention');
  await page.evaluate(async () => { answers.attention = {fail: 500}; await SPToday.refresh(true); await SPToday.refresh(true); });
  assert.equal(await asked(page, 'attention'), before + 2);
  await page.evaluate(async () => { answers.attention = {fail: 403}; for (let i = 0; i < 3; i++) await SPToday.refresh(true); });
  assert.equal(await asked(page, 'attention'), before + 3);
  assert.deepEqual(await page.evaluate(() => toasts), []);
  assert.deepEqual(page.errors, []);
  for (const answer of [{fail: 404}, {fail: 401}, {none: true}]) {
    const other = await open(t, {script: 'today.js', answers: {attention: answer}});
    await home(other);
    await home(other);
    assert.equal(await asked(other, 'attention'), 1, JSON.stringify(answer));
  }
});

test('the daily briefing names the failing tasks and never their errors', async t => {
  const page = await open(t, {script: 'today.js', answers: {attention: attention([1, 2, 3, 4].map(n => JOB(n, n === 1 ? {name: 'Kosten $& {n}'} : {}))),
    '/api/me/findings?surface=scouts': {findings: []}}});
  await home(page);
  await page.click('[data-today-live]');
  await page.waitForFunction(() => lives.length === 1);
  const context = await page.evaluate(() => lives[0].context);
  assert.match(context, /^Taken die steeds mislukken: 4\. De eerste drie: Kosten \$& \{n\}, Taak 2, Taak 3$/m);
  assert.doesNotMatch(context, /geheime|Taak 4|Niets wacht op jou|niet beschikbaar/);
  await page.evaluate(() => { answers.attention = {fail: 500}; });
  await page.click('[data-today-live]');
  await page.waitForFunction(() => lives.length === 2);
  assert.match(await page.evaluate(() => lives[1].context), /niet beschikbaar/);
});

test('on a phone the buttons sit under the text and are big enough to touch', async t => {
  const page = await open(t, {script: 'today.js', css: true, viewport: {width: 390, height: 900},
    answers: {attention: attention([1, 2, 3, 4].map(n => JOB(n, {name: 'Dagelijkse controle op verlopen facturen en openstaande herinneringen ' + n})))}});
  await home(page);
  const boxes = await page.evaluate(() => {
    const box = sel => document.querySelector(sel).getBoundingClientRect().toJSON();
    return {sub: box('.sp-today-failing .sp-today-item-sub'), repair: box('[data-today-act=repair]'), workout: box('[data-today-act=workout]'),
      hide: box('[data-today-act=hide]'), name: box('[data-today-act=openTask]'), all: box('[data-today-all]'), over: document.documentElement.scrollWidth - innerWidth};
  });
  for (const key of ['repair', 'workout', 'hide', 'name', 'all']) assert.ok(boxes[key].height >= 44, key + ' ' + boxes[key].height);
  assert.ok(boxes.hide.width >= 44);
  for (const key of ['repair', 'workout']) { assert.ok(boxes[key].top >= boxes.sub.bottom, key); assert.ok(boxes[key].right <= 390, key); }
  assert.ok(boxes.over <= 0);
});

// ── Proposals on the backlog ────────────────────────────────────────────────

const TEAMS = [{key: 'sales', name: 'Verkoop'}, {key: 'fin', name: 'Finance'}];
// Like the backlog page: it writes everything again and then mounts the block.
const backlog = (page, teams = TEAMS) => page.evaluate(teams => {
  const box = document.getElementById('block');
  window.repaint = () => { box.innerHTML = SPStudioProposals.html(); SPStudioProposals.mount(box, {teams, reload: async () => { reloads++; repaint(); }}); };
  repaint();
}, teams);
const proposals = (items, more) => ({items, state: 'done', generated_at: 1, team: 'sales', ...more});
const ROWS = '[data-stp-id] .om-row-title';

test('a kept proposal goes to the chosen audience and leaves the block', async t => {
  const page = await open(t, {script: 'studio_proposals.js', answers: {proposals: proposals([IDEA(1), IDEA(2, {source: 'scout', evidence_label: 'Sales', pain: '', why: 'Waarom 2'}), IDEA(3, {source: 'intake'})])}});
  await backlog(page);
  await page.waitForSelector(ROWS);
  const text = await page.textContent('[data-stp-block]');
  for (const part of ['Voorstellen voor jou', 'Alleen jij ziet ze', 'Pijn 1', 'Impact 4 · Moeite 2', 'Uit 12 van je gesprekken', 'Waarom 2', 'Uit de Scout van Sales', 'Uit je eigen werk', 'Iedereen in Verkoop, de afdelingsleiding en beheerders kunnen het dan zien'])
    assert.ok(text.includes(part), part);
  assert.equal(await page.inputValue('[data-stp-team]'), 'sales');
  assert.deepEqual(await texts(page, '[data-stp-team] option'), ['Hele organisatie', 'Verkoop', 'Finance']);
  assert.equal(await page.locator('[data-stp-block] .bl-item, [data-stp-block] [data-bl], [data-stp-block] [id]').count(), 0);

  // Repainting the page neither asks again nor forgets the choice.
  await page.fill('#elsewhere', 'half getypt idee');
  await page.selectOption('[data-stp-team]', '');
  assert.match(await page.textContent('[data-stp-block]'), /De hele organisatie kan het dan zien/);
  await page.selectOption('[data-stp-team]', 'fin');
  await page.evaluate(() => { repaint(); repaint(); });
  assert.deepEqual(await texts(page, ROWS), ['Idee 1', 'Idee 2', 'Idee 3']);
  assert.equal(await page.inputValue('[data-stp-team]'), 'fin');
  assert.equal(await asked(page, 'proposals'), 1);

  await page.evaluate(() => { answers.keep = {hold: true}; });
  const keep = page.locator('[data-stp-id=p2] [data-stp-keep]');
  await keep.click();
  assert.ok(await keep.isDisabled());
  assert.equal(await page.evaluate(() => reloads), 0);
  await page.evaluate(() => held[0]({item: {id: 'bl_1'}}));
  await page.waitForFunction(() => reloads === 1);
  assert.deepEqual(await texts(page, ROWS), ['Idee 1', 'Idee 3']);
  assert.deepEqual(await ops(page), [{op: 'keep', id: 'p2', team: 'fin', seen: {...SEEN(2), pain: '', why: 'Waarom 2'}, retries: 0}]);
  assert.equal(await page.inputValue('#elsewhere'), 'half getypt idee');

  await page.evaluate(() => { answers.keep = {fail: 500, message: 'internal_error'}; });
  await page.click('[data-stp-id=p1] [data-stp-keep]');
  await page.waitForFunction(() => toasts.length === 2);
  assert.deepEqual(await page.evaluate(() => toasts[1]), ['Dat lukte niet. Probeer het later opnieuw.', 'error']);
  assert.equal(await page.evaluate(() => reloads), 1);
  assert.ok(await page.locator('[data-stp-id=p1] [data-stp-keep]').isEnabled());
  assert.deepEqual(page.errors, []);
});

test('everything that is kept is on the screen first', async t => {
  const page = await open(t, {script: 'studio_proposals.js', answers: {proposals: proposals([IDEA(1, {why: 'Waarom 1', goal: 'Doel 1'}), IDEA(2, {pain: ''})])}});
  await backlog(page);
  await page.waitForSelector(ROWS);
  assert.deepEqual(await texts(page, '[data-stp-id=p1] .stp-why'), ['Nu: Pijn 1', 'Waarom: Waarom 1', 'Doel: Doel 1']);
  assert.equal(await page.locator('[data-stp-id=p2] .stp-why').count(), 0);
});

test('without the task screen the backlog asks for no ideas: the server would keep the refusal as a request for access', async t => {
  const page = await open(t, {script: 'studio_proposals.js', answers: {proposals: proposals([IDEA(1)])}});
  await page.evaluate(() => { __GOV_ME__ = undefined; SynthPulseWorkspace.permitted = panel => panel !== 'tasks'; });
  await backlog(page);
  await page.waitForTimeout(300);
  assert.equal(await asked(page, 'proposals'), 0);
  await page.evaluate(() => { __GOV_ME__ = {hidden_nav: ['tasks']}; });
  await page.waitForTimeout(300);
  assert.equal(await asked(page, 'proposals'), 0);
  assert.ok(await page.locator('[data-stp-block]').isHidden());
  // The rights did not load at first. The next visit looks again, without a reload of the page.
  await page.evaluate(() => { SynthPulseWorkspace.permitted = () => true; });
  await backlog(page);
  await page.waitForSelector(ROWS);
  assert.equal(await asked(page, 'proposals'), 1);
});

test('the rest of the failing tasks opens the task screen, also for someone who took it out of their own menu', async t => {
  const page = await open(t, {script: 'today.js', answers: {attention: attention([JOB(1)], {total: 4})}});
  await page.evaluate(() => { SynthPulseWorkspace.allowed = panel => panel !== 'tasks'; });
  await home(page);
  await page.click('.sp-today-failing [data-today-go=tasks]');
  assert.deepEqual(await page.evaluate(() => opened), ['tasks']);
});

test('a failing task in a bot this person may not use has no repair button', async t => {
  const answer = attention([JOB(1), JOB(2)]);
  answer.items[0].can_repair = false;
  const page = await open(t, {script: 'today.js', answers: {attention: answer}});
  await home(page);
  assert.equal(await page.locator('[data-today-act=repair]').count(), 1);
  assert.equal(await page.locator('[data-today-act=repair][data-today-job=job2]').count(), 1);
  assert.equal(await page.locator('[data-today-act=workout]').count(), 2);
});

test('without one own team the person first chooses who may see an idea', async t => {
  const page = await open(t, {script: 'studio_proposals.js', answers: {proposals: proposals([IDEA(1), IDEA(2)], {team: ''})}});
  await backlog(page);
  await page.waitForSelector(ROWS);
  const chosen = () => page.locator('[data-stp-team] option:checked').textContent(), keep = page.locator('[data-stp-id=p1] [data-stp-keep]');
  assert.equal(await chosen(), 'Kies wie dit mag zien');
  assert.deepEqual(await texts(page, '[data-stp-team] option'), ['Kies wie dit mag zien', 'Hele organisatie', 'Verkoop', 'Finance']);
  assert.match(await page.textContent('.stp-audience p'), /Kies eerst wie het dan mag zien/);
  assert.equal(await page.locator('[data-stp-keep]:enabled').count(), 0);
  assert.equal(await page.locator('[data-stp-drop]:enabled').count(), 2);
  await page.focus('[data-stp-team]');
  await page.selectOption('[data-stp-team]', {label: 'Hele organisatie'});
  assert.equal(await chosen(), 'Hele organisatie');
  assert.equal(await page.locator('[data-stp-team] option').count(), 3);
  assert.deepEqual(await focused(page), {stpTeam: ''});
  await keep.click();
  await page.waitForFunction(() => reloads === 1);
  assert.deepEqual(await ops(page), [{op: 'keep', id: 'p1', team: '', seen: SEEN(1), retries: 0}]);
});

test('a double click keeps or drops one idea, not also the next one', async t => {
  const page = await open(t, {script: 'studio_proposals.js', css: true, answers: {proposals: proposals([IDEA(1), IDEA(2), IDEA(3)])}});
  await backlog(page);
  await page.waitForSelector(ROWS);
  await doubleClick(page, '[data-stp-keep]', () => document.querySelectorAll('[data-stp-keep]').length === 2);
  assert.deepEqual((await ops(page)).map(o => o.op + o.id), ['keepp1']);
});

test('an idea the server no longer offers leaves with a plain word', async t => {
  const gone = {fail: 404, message: 'Proposal not found'};
  const page = await open(t, {script: 'studio_proposals.js', answers: {proposals: proposals([IDEA(1), IDEA(2), IDEA(3)]), keep: gone, drop: gone}});
  await backlog(page);
  await page.waitForSelector(ROWS);
  await page.click('[data-stp-id=p1] [data-stp-keep]');
  await page.waitForFunction(() => reloads === 1);
  assert.deepEqual(await texts(page, ROWS), ['Idee 2', 'Idee 3']);
  await page.click('[data-stp-id=p2] [data-stp-drop]');
  await page.waitForSelector('[data-stp-id=p2]', {state: 'detached'});
  assert.equal(await page.locator('[data-stp-undo]').count(), 0);
  assert.deepEqual(await page.evaluate(() => toasts), [['Dit voorstel is er niet meer.', 'info'], ['Dit voorstel is er niet meer.', 'info']]);
  assert.equal(await page.evaluate(() => reloads), 1);
});

test('the server hears the language, and keeps the text that was read', async t => {
  const page = await open(t, {script: 'studio_proposals.js', answers: {proposals: proposals([IDEA(1), IDEA(2)]), propose: {ok: true, state: 'failed'}}});
  await backlog(page);
  await page.waitForSelector(ROWS);
  // The interface turns English while the Dutch ideas are still on the screen.
  await page.evaluate(() => { document.documentElement.lang = 'en'; answers.proposals = {hold: true}; repaint(); });
  await page.click('[data-stp-id=p1] [data-stp-keep]');
  await page.waitForFunction(() => reloads === 1);
  assert.deepEqual((await ops(page))[0].seen, SEEN(1));
  await page.evaluate(failed => held.forEach(answer => answer(failed)), proposals([], {state: 'failed'}));
  await page.click('[data-stp-search]');
  await page.waitForFunction(() => calls.some(c => c.body?.op === 'propose'));
  assert.equal((await ops(page))[1].lang, 'en');
  assert.deepEqual(await page.evaluate(() => calls.filter(c => c.method === 'GET').map(c => c.url.split('?')[1])), ['view=proposals&lang=nl', 'view=proposals&lang=en']);
});

test('a default team outside the list never widens the audience in silence', async t => {
  const page = await open(t, {script: 'studio_proposals.js', answers: {proposals: proposals([IDEA(1)], {team: 'hr'})}});
  await backlog(page);
  await page.waitForSelector(ROWS);
  assert.equal(await page.inputValue('[data-stp-team]'), 'hr');
  await page.click('[data-stp-keep]');
  await page.waitForFunction(() => reloads === 1);
  assert.equal((await ops(page))[0].team, 'hr');
});

test('a dropped proposal can come back to its own place', async t => {
  const page = await open(t, {script: 'studio_proposals.js', clock: true, answers: {proposals: proposals([IDEA(1), IDEA(2), IDEA(3)], {state: 'running'})}});
  await backlog(page);
  await page.waitForSelector(ROWS);
  // The same answer again leaves an open list alone.
  await page.focus('[data-stp-team]');
  await page.clock.runFor(5000);
  await page.waitForFunction(() => calls.length === 2);
  assert.ok(await page.evaluate(() => document.activeElement.hasAttribute('data-stp-team')));
  await page.click('[data-stp-id=p2] [data-stp-drop]');
  await page.waitForSelector('[data-stp-undo]');
  assert.deepEqual(await texts(page, ROWS), ['Idee 1', 'Idee 3']);
  assert.match(await page.locator('.stp-list > li').nth(1).textContent(), /Idee 2 is weggehaald/);
  // A newer answer no longer holds the dropped idea; the line to undo stays.
  await page.evaluate(answer => { repaint(); answers.proposals = answer; }, proposals([IDEA(1), IDEA(3)]));
  await page.clock.runFor(5000);
  await page.waitForFunction(() => !document.querySelector('.stp-line'));
  await page.click('[data-stp-undo]');
  await page.waitForFunction(() => !document.querySelector('[data-stp-undo]'));
  assert.deepEqual(await texts(page, ROWS), ['Idee 1', 'Idee 2', 'Idee 3']);
  assert.deepEqual(await ops(page), [{op: 'drop', id: 'p2', retries: 0}, {op: 'undrop', id: 'p2', retries: 0}]);
  assert.equal(await page.evaluate(() => reloads), 0);

  for (const id of ['p1', 'p2', 'p3']) { await page.click(`[data-stp-id=${id}] [data-stp-drop]`); await page.waitForSelector(`[data-stp-id=${id}]`, {state: 'detached'}); }
  assert.ok(await page.isVisible('[data-stp-undo]'));
  await page.clock.runFor(10500);
  assert.ok(await page.isHidden('[data-stp-block]'));
  assert.equal(await page.textContent('[data-stp-block]'), '');
});

test('a running search is followed every five seconds, only while it is on the screen', async t => {
  const page = await open(t, {script: 'studio_proposals.js', clock: true, answers: {proposals: proposals([], {state: 'running'})}});
  await backlog(page);
  await page.waitForSelector('.stp-line');
  assert.equal(await page.textContent('.stp-line'), 'We zoeken ideeën in je werk van de laatste 30 dagen.');
  await page.focus('#elsewhere');
  await page.keyboard.type('half ');
  // The backlog repaints every three seconds while the agent works; that must not hold up the search.
  for (let i = 0; i < 2; i++) { await page.clock.runFor(3000); await page.evaluate(() => repaint()); }
  assert.equal(await asked(page, 'proposals'), 2);
  await page.evaluate(() => { document.getElementById('block').style.display = 'none'; });
  await page.clock.runFor(15000);
  assert.equal(await asked(page, 'proposals'), 2);
  await page.evaluate(done => { document.getElementById('block').style.display = ''; answers.proposals = done; }, proposals([IDEA(1)]));
  await page.clock.runFor(5000);
  await page.waitForSelector('[data-stp-show]');
  await page.keyboard.type('getypt');
  assert.equal(await page.inputValue('#elsewhere'), 'half getypt');
  await page.click('[data-stp-show]');
  assert.deepEqual(await texts(page, ROWS), ['Idee 1']);
  assert.equal(await page.locator('.stp-line').count(), 0);
  await page.clock.runFor(20000);
  assert.equal(await asked(page, 'proposals'), 3);

  // Away from the page the search is left alone.
  await page.evaluate(running => { answers.proposals = running; }, proposals([], {state: 'running'}));
  await page.clock.runFor(60000);
  await page.evaluate(() => repaint());
  await page.waitForSelector('.stp-line');
  await page.evaluate(() => { document.getElementById('block').innerHTML = ''; });
  await page.clock.runFor(30000);
  assert.equal(await asked(page, 'proposals'), 4);
  assert.deepEqual(page.errors, []);
});

test('ideas that arrive during a visit wait behind one line, so the list below stays in place', async t => {
  for (const viewport of [{width: 1440, height: 1000}, {width: 390, height: 900}]) {
    const page = await open(t, {script: 'studio_proposals.js', css: true, clock: true, viewport, answers: {proposals: proposals([IDEA(1)], {state: 'running'})}});
    await page.evaluate(() => document.getElementById('block').insertAdjacentHTML('afterend', '<p id="below">Backlog</p>'));
    const top = () => page.evaluate(() => document.getElementById('below').getBoundingClientRect().top);
    await backlog(page);
    await page.waitForSelector(ROWS);
    const before = await top();
    await page.evaluate(done => { answers.proposals = done; }, proposals([IDEA(4), IDEA(1), IDEA(5)]));
    await page.clock.runFor(5000);
    await page.waitForSelector('[data-stp-show]');
    assert.equal(await page.textContent('.stp-line'), '2 nieuwe voorstellen staan klaar. Tonen');
    assert.deepEqual(await texts(page, ROWS), ['Idee 1']);
    assert.ok(Math.abs(await top() - before) < 4, `the list moved ${await top() - before}px at ${viewport.width}`);
    // The search is over. The page asks again after a minute, and still nothing moves by itself.
    await page.clock.runFor(61000);
    assert.equal(await asked(page, 'proposals'), 2);
    await page.evaluate(() => SPStudioProposals.mount(document.getElementById('block'), {teams: [], reload(){}}));
    await page.waitForFunction(() => calls.length === 3);
    assert.deepEqual(await texts(page, ROWS), ['Idee 1']);
    await page.focus('[data-stp-show]');
    await page.keyboard.press('Enter');
    assert.deepEqual(await texts(page, ROWS), ['Idee 4', 'Idee 1', 'Idee 5']);
    assert.equal(await page.locator('.stp-line').count(), 0);
    assert.ok(await page.evaluate(() => document.activeElement.closest('[data-stp-id=p4]') !== null));
  }
  // An idea that comes back with undo is in the new list too, also when that list was made without it.
  const other = await open(t, {script: 'studio_proposals.js', clock: true, answers: {proposals: proposals([IDEA(1)], {state: 'running'})}});
  await backlog(other);
  await other.waitForSelector(ROWS);
  await other.click('[data-stp-drop]');
  await other.waitForSelector('[data-stp-undo]');
  await other.evaluate(done => { answers.proposals = done; }, proposals([IDEA(2)]));
  await other.clock.runFor(5000);
  await other.waitForSelector('[data-stp-show]');
  await other.click('[data-stp-undo]');
  await other.waitForFunction(() => !document.querySelector('[data-stp-undo]'));
  await other.click('[data-stp-show]');
  assert.deepEqual(await texts(other, ROWS), ['Idee 1', 'Idee 2']);
  // Coming back to the page shows them at once.
  const page = await open(t, {script: 'studio_proposals.js', clock: true, answers: {proposals: proposals([], {state: 'running'})}});
  await backlog(page);
  await page.waitForSelector('.stp-line');
  await page.evaluate(done => { answers.proposals = done; }, proposals([IDEA(1)]));
  await page.clock.runFor(5000);
  await page.waitForSelector('[data-stp-show]');
  assert.equal(await page.textContent('.stp-line'), '1 nieuw voorstel staat klaar. Tonen');
  await page.evaluate(() => repaint());
  assert.deepEqual(await texts(page, ROWS), ['Idee 1']);
});

test('the focus stays on the same idea when the line to undo goes away', async t => {
  const page = await open(t, {script: 'studio_proposals.js', clock: true, answers: {proposals: proposals([1, 2, 3, 4, 5, 6].map(n => IDEA(n)))}});
  await backlog(page);
  await page.waitForSelector(ROWS);
  await page.focus('[data-stp-all]');
  await page.keyboard.press('Enter');
  assert.deepEqual(await focused(page), {stpAll: ''});
  await page.click('[data-stp-id=p1] [data-stp-drop]');
  await page.waitForSelector('[data-stp-undo]');
  await page.focus('[data-stp-id=p3] [data-stp-drop]');
  await page.clock.runFor(10500);
  assert.equal(await page.locator('[data-stp-undo]').count(), 0);
  assert.equal(await page.evaluate(() => document.activeElement.closest('[data-stp-id]')?.dataset.stpId + ' ' + document.activeElement.textContent), 'p3 Niet nodig');
});

test('with the search switched off only ideas from the intake show, without a search button', async t => {
  const page = await open(t, {script: 'studio_proposals.js', answers: {proposals: proposals([IDEA(1, {source: 'intake'})], {state: 'off'})}});
  await backlog(page);
  await page.waitForSelector(ROWS);
  assert.equal(await page.locator('[data-stp-search], .stp-line').count(), 0);
  const empty = await open(t, {script: 'studio_proposals.js', answers: {proposals: proposals([], {state: 'off'})}});
  await backlog(empty);
  await empty.waitForFunction(() => calls.length === 1);
  assert.ok(await empty.isHidden('[data-stp-block]'));
});

test('searching starts from a small button, and every outcome has an answer', async t => {
  const page = await open(t, {script: 'studio_proposals.js', clock: true, answers: {proposals: proposals([], {state: 'idle'}), propose: {ok: true, state: 'running'}}});
  await backlog(page);
  await page.click('[data-stp-search]');
  await page.waitForFunction(() => /We zoeken/.test(document.querySelector('.stp-line').textContent));
  await page.evaluate(failed => { answers.proposals = failed; }, proposals([], {state: 'failed'}));
  await page.clock.runFor(5000);
  await page.waitForFunction(() => /niet gelukt/.test(document.querySelector('.stp-line').textContent));
  assert.equal(await page.textContent('[data-stp-search]'), 'Opnieuw zoeken');
  await page.evaluate(done => { answers.proposals = done; answers.propose = {ok: true, state: 'done'}; }, proposals([]));
  await page.click('[data-stp-search]');
  await page.waitForFunction(() => /geen nieuwe ideeën/.test(document.querySelector('.stp-line').textContent));
  await page.evaluate(() => repaint());
  assert.deepEqual((await ops(page)).map(o => o.op), ['propose', 'propose']);
  assert.deepEqual(page.errors, []);
});

test('nothing to show hides the block, a refusal is asked once', async t => {
  for (const answer of [proposals([]), null, {}, {items: [null, {}], state: 'done'}, {fail: 500}, {fail: 403}, {fail: 404}, {none: true}]) {
    const page = await open(t, {script: 'studio_proposals.js', clock: true, answers: {proposals: answer}});
    await backlog(page);
    await page.waitForFunction(() => calls.length === 1);
    await page.clock.runFor(61000);
    await page.evaluate(() => repaint());
    assert.equal(await page.locator('#block button, #block .stp-line').count(), 0, JSON.stringify(answer));
    assert.equal(await asked(page, 'proposals'), answer && (answer.none || [403, 404].includes(answer.fail)) ? 1 : 2, JSON.stringify(answer));
    assert.deepEqual(await page.evaluate(() => toasts), []);
    assert.deepEqual(page.errors, []);
  }
});

test('a long list starts short and text from a model stays text', async t => {
  const page = await open(t, {script: 'studio_proposals.js', answers: {proposals: proposals([IDEA(1, {title: '<img src=x onerror="toasts.push(1)">'}), ...[2, 3, 4, 5, 6].map(n => IDEA(n))])}});
  await backlog(page);
  await page.waitForSelector(ROWS);
  assert.equal(await page.locator(ROWS).count(), 4);
  assert.equal(await page.textContent('[data-stp-id=p1] .om-row-title'), '<img src=x onerror="toasts.push(1)">');
  assert.equal(await page.locator('[data-stp-block] img').count(), 0);
  await page.click('[data-stp-all]');
  assert.equal(await page.locator(ROWS).count(), 6);
});

test('proposals fit a phone', async t => {
  const page = await open(t, {script: 'studio_proposals.js', css: true, viewport: {width: 390, height: 900},
    answers: {proposals: proposals([IDEA(1, {title: 'Concept-antwoorden klaarzetten voor alle vragen over offertes', pain: 'Je schrijft elke week ongeveer dezelfde uitleg over prijzen en levertijd'}), ...[2, 3, 4, 5].map(n => IDEA(n))])}});
  await backlog(page);
  await page.waitForSelector(ROWS);
  const {small, out, over} = await page.evaluate(() => {
    const all = [...document.querySelectorAll('[data-stp-block] :is(button, select)')].map(el => ({name: el.textContent.trim().slice(0, 20), box: el.getBoundingClientRect()}));
    return {small: all.filter(x => x.box.height < 44).map(x => x.name), out: all.filter(x => x.box.right > 390 || x.box.left < 0).map(x => x.name), over: document.documentElement.scrollWidth - innerWidth};
  });
  assert.deepEqual({small, out}, {small: [], out: []});
  assert.ok(over <= 0);
});

// ── Text ────────────────────────────────────────────────────────────────────

test('Dutch and English have the same keys and no dashes', () => {
  for (const file of ['today.js', 'studio_proposals.js']) {
    const source = fs.readFileSync(path.join(STATIC, file), 'utf8');
    const [nl, en] = ['NL', 'EN'].map(name => new Function('return ' + source.match(new RegExp('const ' + name + ' = (\\{[\\s\\S]*?\\n  \\});'))[1])());
    assert.deepEqual(Object.keys(nl).sort(), Object.keys(en).sort(), file);
    for (const [key, text] of [...Object.entries(nl), ...Object.entries(en)]) assert.doesNotMatch(text, /[\u2013\u2014]/, file + ' ' + key);
    for (const key of Object.keys(nl)) assert.deepEqual([...nl[key].matchAll(/\{\w+\}/g)].map(String).sort(), [...en[key].matchAll(/\{\w+\}/g)].map(String).sort(), file + ' ' + key);
  }
});
