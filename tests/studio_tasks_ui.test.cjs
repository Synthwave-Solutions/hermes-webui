// Run with node --test tests/studio_tasks_ui.test.cjs. A blank page, the real
// scripts and a small stand-in for the server behind api(): no production data.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');

const STATIC = path.resolve(__dirname, '../static');
const PAGE = `<!doctype html><html lang="nl"><body><main id="mainStudio"><div class="main-view-body" id="box"></div></main><main id="mainTasks"></main><textarea id="msg"></textarea></body></html>`;

const RET = (runs, more) => ({runs, quiet: 0, unchecked: 0, failed: 0, minutes: null, label: 'missing', high: false, last_ok: null, ...more});
const TOTAL = (runs, more) => ({runs, quiet: 0, unchecked: 0, failed: 0, minutes_confirmed: 0, minutes_estimated: 0, no_value: 0, high: 0, ...more});
const TASK = (id, more) => ({id, store: 'default', name: 'Taak ' + id, bot: 'default', bot_label: 'Algemene bot', state: 'ok', enabled: true, schedule: '0 8 * * 1',
  next_run_at: '2099-01-04T07:00:00Z', last_run_at: '2026-12-20T07:00:00Z', streak: 0, mine: true, can_repair: true, error: '', value: {label: 'missing', per: 'run', minutes: null}, return: RET(0), removable: true, ...more});
const BOOK = more => ({id: 'pb_a', title: 'Aanmaningen versturen', summary: 'Klanten krijgen een nette aanmaning.', category: 'Debiteuren', team: 'debt', status: 'published', visibility: 'org', editable: true,
  trigger: '', stats: {}, links: {bots: ['finbot'], skills: ['aanmaning'], tasks: ['Oude taaknaam']}, value: {minutes_before: 60, minutes_now: 10, per_month: 4},
  steps: [{title: 'Maak de lijst', actor: 'Finance Bot', text: 'Ouder dan 30 dagen.', prompt: 'Maak een lijst', media: []},
    {title: 'Kijk na en verstuur', actor: 'jij', text: 'Controleer de bedragen.', prompt: '', media: []},
    {title: 'Boek het', actor: 'Administratie', text: '', prompt: '', media: []}], ...more});

async function open(t, {scripts = ['studio_tasks.js'], tasks = [], links = {}, book = BOOK(), more = {}, clock = false, css = false, viewport = {width: 1200, height: 900}} = {}) {
  const browser = await chromium.launch({executablePath: process.env.CHROMIUM_PATH || '/usr/bin/chromium'});
  t.after(() => browser.close());
  const page = await browser.newPage({viewport});
  page.setDefaultTimeout(3000);
  page.errors = [];
  page.on('pageerror', e => page.errors.push(e.message));
  t.after(() => assert.deepEqual(page.errors, []));
  await page.route('http://localhost/**', r => r.fulfill({contentType: 'text/html', body: PAGE}));
  if (clock) await page.clock.install();
  await page.goto('http://localhost/');
  await page.evaluate(seed => {
    // db is the server: tasks, links per "kind:id", and what the next answer to a path or op has to be.
    const db = window.db = {tasks: [], links: {}, titles: {'playbook:pb_a': 'Aanmaningen versturen', 'playbook:pb_b': 'Bank bijwerken', 'usecase:uc_a': 'Debiteuren'},
      can_create: true, suggestions: {items: [], ai: {state: 'done'}}, total: null, days: 28, hidden: 0, missing: [], backlog: [], next: {}, hold: {}, ...seed};
    const targets = () => Object.fromEntries(Object.entries(db.links).filter(([, jobs]) => jobs.length).map(([key, jobs]) => {
      const [kind, id] = key.split(':');
      return [key, {kind, id, title: db.titles[key], jobs: jobs.filter(job => db.tasks.some(row => row.id === job)), hidden: db.hidden, missing: db.missing, can_link: true}];
    }));
    const full = task => ({...task, linked: Object.keys(db.links).filter(key => db.links[key].includes(task.id)).map(key => ({kind: key.split(':')[0], id: key.split(':')[1], title: db.titles[key], can_link: true}))});
    const views = {
      index: () => ({can_create: db.can_create, active_store: S.activeProfile, targets: targets(), tasks: Object.fromEntries(db.tasks.map(task => [task.id, task]))}),
      jobs: () => ({can_create: db.can_create, tasks: db.tasks.map(full).sort((a, b) => a.name.localeCompare(b.name))}),
      target: q => { const key = q.kind + ':' + q.id, tasks = db.tasks.filter(task => (db.links[key] || []).includes(task.id));
        return {target: {kind: q.kind, id: q.id, title: db.titles[key], can_link: true}, tasks, hidden: db.hidden, missing: db.missing, days: db.days,
          total: db.total || {runs: 0, quiet: 0, unchecked: 0, failed: 0, minutes_confirmed: 0, minutes_estimated: 0, no_value: tasks.length, high: 0}}; },
      overview: () => ({can_create: true, days: 28, linked: 0, unlinked: 0, failing: 0, total: db.total, groups: []}),
      suggestions: () => db.suggestions, proposals: () => ({items: [], dropped: 0, scan: {state: 'idle'}}),
      target_options: () => ({targets: Object.entries(db.titles).map(([key, title]) => ({kind: key.split(':')[0], id: key.split(':')[1], title, can_link: true}))})
    };
    const drop = body => { db.links[body.kind + ':' + body.id] = (db.links[body.kind + ':' + body.id] || []).filter(id => id !== body.job_id); };
    const ops = {
      link: body => { drop(body); (db.links[body.kind + ':' + body.id] ??= []).push(body.job_id); return {ok: true}; },
      unlink: body => { if (body.ref) db.missing = db.missing.filter(ref => ref !== body.ref); else drop(body); return {ok: true}; },
      repair: body => ({session_id: 'chat1', profile: 'finbot', text: 'De taak mislukt steeds.'}), workout: () => ({usecase: 'uc_new'}),
      suggest: () => { db.suggestions.ai = {state: 'running'}; return {ok: true, ai: db.suggestions.ai}; }
    };
    const posts = {
      '/api/crons/create': body => { const task = {id: 'made' + (db.tasks.length + 1), store: 'default', bot: 'default', bot_label: 'Algemene bot', state: 'ready', enabled: body.enabled, schedule: body.schedule, next_run_at: null, last_run_at: null,
        streak: 0, mine: true, error: '', value: {label: 'missing'}, removable: true, return: {runs: 0, quiet: 0, unchecked: 0, failed: 0, minutes: null}, name: body.name}; db.tasks.push(task); return {ok: true, job: {id: task.id, name: task.name}}; },
      '/api/crons/assign': body => { db.tasks.find(task => task.id === body.job_id).bot = body.bot; return {ok: true}; },
      '/api/crons/resume': body => { const task = db.tasks.find(row => row.id === body.job_id && row.store === S.activeProfile); if (!task) throw Object.assign(new Error('Job not found'), {status: 404}); task.state = 'new'; task.enabled = true; return {ok: true, job: {id: task.id, next_run_at: '2099-01-04T07:00:00Z'}}; },
      '/api/studio/backlog': body => { db.backlog.push({id: 'b' + db.backlog.length, title: body.title, status: 'idea', editable: true}); return {ok: true}; },
      '/api/studio/playbook': body => ({...db.book, ...body}), '/api/value/job': () => ({ok: true})
    };
    const gets = {'/api/studio/playbook': () => structuredClone(db.book), '/api/studio/playbooks': () => ({playbooks: []}), '/api/studio/backlog': () => ({items: db.backlog})};
    Object.assign(window, {
      esc: v => String(v ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`), calls: [], toasts: [], opened: [], S: {activeProfile: 'default'}, _currentPanel: 'studio', _currentCronDetail: null,
      showToast: (text, _ms, type) => toasts.push([type || '', text]), switchPanel: async panel => { opened.push(panel); window._currentPanel = panel; },
      _cronCanCreate: () => true, _cronActiveBotName: () => 'default', _cronBotTitle: name => (window.profiles && {default: 'Algemene bot', finbot: 'Finance Bot'}[name]) || '', loadCronProfiles: async () => window.profiles = [{name: 'default'}, {name: 'finbot'}],
      SPLibrary: {openPlaybook: id => opened.push('playbook ' + id)},
      switchToProfile: async name => { opened.push('bot ' + name); if (db.stuck) return false; S.activeProfile = name; return true; }, closeMobileSidebar: () => opened.push('menu closed'),
      SPStudio: {icon: () => '<svg></svg>', openUseCase: id => opened.push('usecase ' + id), setTab: tab => opened.push('tab ' + tab)},
      openCronFromBot: async id => { opened.push('task ' + id); window._currentPanel = 'tasks'; window._currentCronDetail = db.tasks.find(task => task.id === id) || null; },
      openCronJobChat: async (id, profile) => { opened.push(`chat ${id} ${profile}`); S.session = {session_id: id}; },
      api: async (url, opts = {}) => {
        const body = opts.body && JSON.parse(opts.body), [path, query] = url.split('?'), q = Object.fromEntries(new URLSearchParams(query || ''));
        calls.push({path, view: q.view, method: opts.method || 'GET', retries: opts.retries, body});
        const key = path === '/api/studio/tasks' ? (body ? body.op : q.view) : path;
        if (db.hold[key]) await new Promise(resolve => { const go = db.hold[key]; delete db.hold[key]; go.push(resolve); });
        const next = (db.next[key] || []).shift();
        // "late": the work is done, the answer gets lost.
        const run = () => path === '/api/studio/tasks' ? (body ? (ops[body.op] || (() => ({ok: true})))(body) : views[q.view](q)) : body ? (posts[path] || (() => ({ok: true})))(body) : (gets[path] || (() => ({})))(q);
        if (next === 'late') { run(); throw new TypeError('Failed to fetch'); }
        if (next === 401) return undefined;
        if (next?.status) throw Object.assign(new Error(next.error), {status: next.status});
        if (next) throw Object.assign(new Error(typeof next === 'number' ? 'refused' : next), typeof next === 'number' ? {status: next} : {});
        return structuredClone(run());
      }
    });
  }, {tasks, links, book, ...more});
  if (css) for (const file of ['style.css', 'studio.css', 'studio_playbooks.css', 'studio_tasks.css', 'synthwave-skin.css']) await page.addStyleTag({path: path.join(STATIC, file)});
  for (const script of scripts) await page.addScriptTag({path: path.join(STATIC, script)});
  return page;
}
const panel = async (page, kind = 'playbook', id = 'pb_a') => {
  await page.evaluate(async ([kind, id]) => { box.innerHTML = `<div data-stk-panel="${kind}" data-stk-id="${id}"></div>`; await SPStudioTasks.mount(box); }, [kind, id]);
};
const text = (page, sel) => page.locator(sel).innerText();
const act = (page, name) => page.locator(`[data-stk-act="${name}"]`);
const posts = (page, path) => page.evaluate(path => calls.filter(c => c.method === 'POST' && (!path || c.path === path)).map(c => ({...c.body, retries: c.retries})), path);
const toasts = page => page.evaluate(() => toasts);
const rowOf = (page, name) => page.locator('.stk-row', {has: page.locator('.om-row-title', {hasText: new RegExp('^' + name + '$')})});

test('Dutch and English say the same things, without dashes', () => {
  const source = fs.readFileSync(path.join(STATIC, 'studio_tasks.js'), 'utf8');
  const [nl, en] = ['NL', 'EN'].map(name => vm.runInNewContext('(' + source.match(new RegExp(`const ${name} = (\\{[\\s\\S]*?\\n  \\});`))[1] + ')'));
  assert.deepEqual(Object.keys(nl).sort(), Object.keys(en).sort());
  const holes = s => (s.match(/\{\w+\}/g) || []).sort().join();
  for (const key of Object.keys(nl)) {
    assert.equal(holes(nl[key]), holes(en[key]), key);
    assert.doesNotMatch(nl[key] + en[key], /[\u2013\u2014]/, key);
  }
});

test('the return of a playbook is one honest sentence: what is unknown is never zero or a success', async t => {
  const page = await open(t, {tasks: [TASK('t1')], links: {'playbook:pb_a': ['t1']}});
  const sentence = async total => {
    await page.evaluate(total => { db.total = total; SPStudioTasks.invalidate(); }, total);
    await panel(page);
    return text(page, '.stk-return');
  };
  assert.equal(await sentence(TOTAL(12, {minutes_estimated: 540})), 'Laatste 28 dagen: 12 keer gewerkt, ongeveer 9 uur bespaard (schatting).');
  assert.equal(await sentence(TOTAL(1, {minutes_confirmed: 45})), 'Laatste 28 dagen: 1 keer gewerkt, 45 minuten bespaard.');
  assert.equal(await sentence(TOTAL(8, {minutes_confirmed: 60, minutes_estimated: 40, no_value: 1, quiet: 3, failed: 2})),
    'Laatste 28 dagen: 8 keer gewerkt, ongeveer 1,7 uur bespaard (deels een schatting). 3 keer was er niets te doen. 2 keer mislukt. Van 1 taak is de tijdwinst niet bekend.');
  assert.equal(await sentence(TOTAL(4, {no_value: 1})), 'Laatste 28 dagen: 4 keer gewerkt, tijdwinst nog niet bekend.');
  assert.equal(await sentence(TOTAL(4, {minutes_confirmed: 200})), 'Laatste 28 dagen: 4 keer gewerkt, 3,3 uur bespaard.');   // as on the task screen
  assert.equal(await sentence(TOTAL(3, {minutes_confirmed: 30, unchecked: 2})), 'Laatste 28 dagen: 1 keer gewerkt, 30 minuten bespaard. Van 2 keer weten we niet of er werk was. Die tellen niet mee.');
  assert.equal(await sentence(TOTAL(13244, {unchecked: 13244})), 'Laatste 28 dagen: 13.244 keer gedraaid, tijdwinst nog niet bekend. Van 13.244 keer weten we niet of er werk was. Die tellen niet mee.');
  assert.equal(await sentence(TOTAL(2)), 'Laatste 28 dagen: 2 keer gewerkt, geen tijd bespaard.');
  assert.equal(await sentence(TOTAL(4, {high: 1})), 'Laatste 28 dagen: 4 keer gewerkt, tijdwinst nog niet bekend. Bij 1 taak lijkt de tijdwaarde te hoog. Die telt niet mee.');
  assert.equal(await sentence(TOTAL(0, {quiet: 6})), 'Laatste 28 dagen: 6 keer gekeken, er was niets te doen.');
  assert.equal(await sentence(TOTAL(0, {failed: 5, no_value: 1})), 'Laatste 28 dagen: 5 keer mislukt.');
  assert.equal(await sentence(TOTAL(0, {no_value: 1})), 'Laatste 28 dagen: nog niet gedraaid.');
  await page.evaluate(() => { document.documentElement.lang = 'en'; });
  assert.equal(await sentence(TOTAL(3, {minutes_confirmed: 60, quiet: 1, failed: 1, unchecked: 1})),
    'Last 28 days: worked 2 times, saved 1 hour. Once there was nothing to do. Failed once. For 1 run we do not know if there was work. It is not counted.');
  assert.equal(await sentence(TOTAL(0, {quiet: 1})), 'Last 28 days: checked once, there was nothing to do.');
  assert.equal(await sentence(TOTAL(0, {failed: 1})), 'Last 28 days: failed once.');
});

test('a task shows its state in words, and can only be switched on by its owner', async t => {
  const page = await open(t, {links: {'playbook:pb_a': ['bad', 'mine', 'other', 'far', 'odd']}, more: {hidden: 2, missing: ['Verdwenen taak']}, tasks: [
    TASK('bad', {state: 'failing', streak: 4, error: 'Geen antwoord <img src=x>'}), TASK('mine', {state: 'ready', last_run_at: null, next_run_at: null}),
    TASK('other', {state: 'paused', mine: false, removable: false}), TASK('far', {state: 'ready', store: 'finbot'}), TASK('odd', {state: 'unknown'})]});
  await panel(page);
  assert.match(await text(page, '.stk-row >> nth=0'), /Mislukt steeds[\s\S]*4 keer achter elkaar mislukt[\s\S]*Geen antwoord <img src=x>/);
  assert.equal(await page.locator('#box img').count(), 0);
  assert.match(await rowOf(page, 'Taak mine').innerText(), /Klaar, staat nog uit[\s\S]*Nog niet gedraaid/);
  assert.match(await rowOf(page, 'Taak odd').innerText(), /Resultaat onbekend/);
  assert.equal(await rowOf(page, 'Taak odd').locator('.st-type.ok').count(), 0);
  assert.deepEqual(await act(page, 'on').evaluateAll(list => list.map(b => b.dataset.stkJob)), ['mine', 'far']);
  assert.equal(await rowOf(page, 'Taak other').locator('[data-stk-act=unlink]').count(), 0);
  assert.match(await text(page, '.stk-foot'), /Er horen nog 2 taken bij die jij niet mag zien\. Niet gevonden: Verdwenen taak\./);

  await act(page, 'on').first().focus();
  await page.keyboard.press('Enter');
  await page.waitForFunction(() => toasts.length);
  assert.deepEqual(await posts(page), [{job_id: 'mine', retries: 0}]);
  assert.match((await toasts(page))[0][1], /^De taak staat aan\. Volgende keer: /);
  await rowOf(page, 'Taak mine').locator('[data-stk-act=on]').waitFor({state: 'detached'});
  assert.deepEqual(await page.evaluate(() => [document.activeElement.dataset.stkAct, document.activeElement.dataset.stkJob]), ['open', 'mine']);   // the button is gone, the place is not

  await act(page, 'missing').click();
  await page.waitForFunction(() => !document.querySelector('[data-stk-act=missing]'));
  assert.deepEqual((await posts(page)).at(-1), {op: 'unlink', ref: 'Verdwenen taak', kind: 'playbook', id: 'pb_a', retries: 0});
});

test('a task of another bot is switched on after going to that bot, and stays off when that fails', async t => {
  const page = await open(t, {tasks: [TASK('far', {state: 'ready', store: 'finbot'})], links: {'playbook:pb_a': ['far']}, more: {stuck: true}});
  await panel(page);
  await act(page, 'on').click();
  await page.waitForFunction(() => toasts.length);
  assert.deepEqual(await toasts(page), [['error', 'De taak staat nog uit. Hij hoort bij Finance Bot en overschakelen naar die bot is niet gelukt.']]);
  assert.deepEqual(await posts(page), []);
  await page.evaluate(() => { db.stuck = false; });
  await act(page, 'on').click();
  await page.waitForFunction(() => toasts.length === 2);
  assert.match((await toasts(page))[1][1], /^De taak staat aan\. Volgende keer: .*\. Finance Bot is nu de actieve bot\.$/);
  assert.deepEqual(await posts(page), [{job_id: 'far', retries: 0}]);
  assert.deepEqual(await page.evaluate(() => opened), ['bot finbot', 'bot finbot', 'menu closed']);
});

test('unlinking can be undone', async t => {
  const page = await open(t, {tasks: [TASK('t1')], links: {'playbook:pb_a': ['t1']}});
  await panel(page);
  await act(page, 'unlink').click();
  await page.waitForFunction(() => document.activeElement?.dataset.stkAct === 'undo');
  assert.deepEqual(await page.evaluate(() => db.links['playbook:pb_a']), []);
  assert.match(await text(page, '#box'), /Er hoort nog geen taak bij dit playbook[\s\S]*Taak t1 is losgekoppeld\./);
  await page.keyboard.press('Enter');
  await page.waitForFunction(() => document.activeElement?.dataset.stkAct === 'unlink');
  assert.deepEqual(await page.evaluate(() => db.links['playbook:pb_a']), ['t1']);
  assert.deepEqual((await posts(page)).map(c => c.op), ['unlink', 'link']);
});

test('refused to unlink: says who can, and changes nothing on screen', async t => {
  const page = await open(t, {tasks: [TASK('t1')], links: {'playbook:pb_a': ['t1']}, more: {next: {unlink: [403]}}});
  await panel(page);
  await act(page, 'unlink').click();
  await page.waitForFunction(() => toasts.length);
  assert.deepEqual(await toasts(page), [['error', 'Alleen wie dit playbook mag bewerken, kan deze taak loskoppelen.']]);
  assert.equal(await page.locator('.stk-row').count(), 1);
  assert.equal(await act(page, 'undo').count(), 0);
});

for (const status of [401, 403]) test(`without access to tasks (${status}) nothing shows and nothing complains`, async t => {
  const page = await open(t, {tasks: [TASK('t1', {state: 'failing'})], links: {'playbook:pb_a': ['t1']}, more: {next: {index: [status, status, status], target: [status, status, status]}}});
  await page.evaluate(async () => {
    box.innerHTML = SPStudioTasks.planButton('pb_a') + '<div data-stk-panel="playbook" data-stk-id="pb_a"></div><span data-stk-badge="playbook:pb_a"></span><span data-stk-count="playbook:pb_a"></span>';
    await SPStudioTasks.mount(box); await SPStudioTasks.mount(box);
    mainTasks.innerHTML = SPStudioTasks.jobRowHtml({id: 't1', name: 'Taak'});
  });
  assert.equal((await text(page, '#box')).trim(), '');
  assert.equal(await page.locator('#mainTasks > *').count(), 0);
  assert.equal(await page.evaluate(() => SPStudioTasks.planButton('pb_a')), '');
  assert.equal(await page.evaluate(() => SPStudioTasks.allowed()), false);
  assert.deepEqual(await toasts(page), []);
  assert.equal(await page.evaluate(() => calls.filter(c => c.view === 'index').length), 1);
});

test('without the task screen nothing is asked: the server would keep every refusal as a request for access', async t => {
  const page = await open(t, {tasks: [TASK('t1')], links: {'playbook:pb_a': ['t1'], 'usecase:uc_a': ['t1']}});
  await page.evaluate(async () => {
    window.may = false; window.__GOV_ME__ = {}; window.SynthPulseWorkspace = {permitted: panel => panel !== 'tasks' || may};
    box.innerHTML = SPStudioTasks.planButton('pb_a') + '<div data-stk-panel="playbook" data-stk-id="pb_a"></div><div data-stk-panel="usecase" data-stk-id="uc_a"></div><span data-stk-badge="playbook:pb_a"></span>';
    await SPStudioTasks.mount(box); await SPStudioTasks.allowed();
    mainTasks.innerHTML = SPStudioTasks.jobRowHtml({id: 't1', name: 'Taak'});
  });
  assert.deepEqual(await page.evaluate(() => calls), []);
  assert.equal((await text(page, 'body')).trim(), '');
  await page.evaluate(async () => { may = true; await SPStudioTasks.mount(box); });
  assert.equal(await page.locator('.stk-row').count(), 2);
});

test('taking Scheduled tasks out of the own menu is not the same as having no right to it', async t => {
  const page = await open(t, {tasks: [TASK('t1')], links: {'playbook:pb_a': ['t1']}});
  await page.evaluate(() => {
    document.body.insertAdjacentHTML('beforeend', '<div class="rail"><button class="nav-tab nav-tab-hidden" data-panel="tasks"></button></div>');
    window.__GOV_ME__ = {hidden_nav: ['logs']};
  });
  await page.addScriptTag({path: path.join(STATIC, 'workspace-shell.js')});
  assert.deepEqual(await page.evaluate(() => [SynthPulseWorkspace.allowed('tasks'), SynthPulseWorkspace.permitted('tasks'), SynthPulseWorkspace.permitted('logs')]), [false, true, false]);
  await panel(page);
  assert.equal(await page.locator('.stk-row').count(), 1);
  assert.notEqual(await page.evaluate(() => SPStudioTasks.planButton('pb_a')), '');
});

for (const may of [true, false]) test(`opened while the rights are still loading: ${may ? 'the tasks follow by themselves' : 'still nothing is asked'}`, async t => {
  const page = await open(t, {tasks: [TASK('t1')], links: {'playbook:pb_a': ['t1']}});
  await page.evaluate(may => {
    window.may = may; window.SynthPulseWorkspace = {permitted: () => !!window.__GOV_ME__ && window.may};
    box.innerHTML = SPStudioTasks.planButton('pb_a') + '<div data-stk-panel="playbook" data-stk-id="pb_a"></div>';
    window.done = Promise.all([SPStudioTasks.mount(box), SPStudioTasks.allowed()]);
  }, may);
  await page.waitForTimeout(400);
  assert.deepEqual(await page.evaluate(() => calls), []);
  assert.equal(await page.evaluate(async () => { window.__GOV_ME__ = {}; return (await done)[1]; }), may);
  assert.equal(await page.locator('.stk-row').count(), may ? 1 : 0);
  assert.equal(await act(page, 'schedule').isVisible(), may);
  if (may) return;
  assert.deepEqual([await page.evaluate(() => calls), (await text(page, 'body')).trim()], [[], '']);
  await page.addStyleTag({content: '.sm-btn{display:flex}'});       // as in the app, where a button keeps its place unless told otherwise
  await page.addStyleTag({path: path.join(STATIC, 'studio_tasks.css')});
  assert.equal(await act(page, 'schedule').isVisible(), false);
  await page.evaluate(() => { may = true; return SPStudioTasks.mount(box); });   // the menu can change its mind, unlike the server
  assert.equal(await page.locator('.stk-row').count(), 1);
});

for (const late of ['good', 404]) test(`a late answer (${late}) never lands on another playbook`, async t => {
  const page = await open(t, {tasks: [TASK('t1'), TASK('t2')], links: {'playbook:pb_a': ['t1'], 'playbook:pb_b': ['t2']}});
  await page.evaluate(() => {
    window.held = []; db.hold.target = held;
    box.innerHTML = '<div data-stk-panel="playbook" data-stk-id="pb_a"></div>'; window.first = SPStudioTasks.mount(box);
    box.firstChild.dataset.stkId = 'pb_b'; window.second = SPStudioTasks.mount(box);
  });
  await page.evaluate(async late => { await second; if (late !== 'good') db.next.target = [late]; held.forEach(go => go()); await first; }, late);
  assert.match(await text(page, '#box'), /Taak t2/);
  assert.doesNotMatch(await text(page, '#box'), /Taak t1/);
});

test('a server error is said, and does not wipe what was already on screen', async t => {
  const page = await open(t, {tasks: [TASK('t1')], links: {'playbook:pb_a': ['t1']}, more: {next: {target: [500]}}});
  await panel(page);
  assert.equal(await text(page, '#box'), 'De taken laden niet. Probeer het opnieuw.');
  await panel(page);
  assert.equal(await page.locator('.stk-row').count(), 1);
  await page.evaluate(() => { db.next.target = [500]; SPStudioTasks.invalidate(); });
  await panel(page);
  assert.equal(await page.locator('.stk-row').count(), 1);
});

// ── "Plan dit in" ───────────────────────────────────────────────────────────

const planned = async (page, fill) => {
  await page.evaluate(() => { box.innerHTML = SPStudioTasks.planButton('pb_a'); });
  await act(page, 'schedule').click();
  await page.waitForSelector('[data-stk-form]');
  if (fill) await fill();
};
const submit = page => page.locator('.stk-dialog [type=submit]').click();

test('planning a playbook prepares one task switched off, with bot, value and link', async t => {
  const page = await open(t);
  await planned(page);
  assert.equal(await page.inputValue('[name=title]'), 'Aanmaningen versturen');
  assert.equal(await page.inputValue('[name=bot]'), 'finbot');
  const prompt = await page.inputValue('[name=prompt]');
  assert.match(prompt, /1\. Maak de lijst\n {3}Ouder dan 30 dagen\.\n {3}Opdracht bij deze stap: Maak een lijst/);
  assert.match(prompt, /2\. Kijk na en verstuur\n {3}Dit doet een medewerker\. Bereid het voor en laat het klaarstaan voor deze persoon\. Doe het niet zelf\./);
  assert.match(prompt, /3\. Boek het\n {3}Dit doet Administratie\. Bereid het voor/);
  assert.doesNotMatch(prompt.split('2. ')[0], /Doe het niet zelf/);
  await page.selectOption('[name=often]', 'monthly');
  await page.selectOption('[name=day]', '3');
  await page.fill('[name=time]', '16:05');
  await submit(page);
  await page.waitForSelector('[data-stk-made]');
  const [create, assign, link, ...rest] = await page.evaluate(() => calls.filter(c => c.method === 'POST'));
  assert.deepEqual(rest, []);
  assert.deepEqual([create.path, create.retries], ['/api/crons/create', 0]);
  assert.deepEqual({...create.body, prompt: ''}, {name: 'Aanmaningen versturen', prompt: '', schedule: '5 16 3 * *', deliver: 'local', enabled: false, category: 'Debiteuren',
    value: {task: 'Aanmaningen versturen', source: 'playbook', team: 'debt', before_minutes: 60, review_minutes: 10, per: 'run', confidence: 'estimated'}});
  assert.deepEqual([assign.path, assign.body, assign.retries], ['/api/crons/assign', {job_id: 'made1', owner_profile: 'default', bot: 'finbot'}, 0]);
  assert.deepEqual([link.body, link.retries], [{op: 'link', job_id: 'made1', store: 'default', kind: 'playbook', id: 'pb_a'}, 0]);
  assert.match(await text(page, '.stk-dialog'), /is klaargezet en staat nog uit\.[\s\S]*met Finance Bot[\s\S]*Gekoppeld aan dit playbook/);
  assert.equal(await page.evaluate(() => db.tasks[0].enabled), false);

  await act(page, 'made-on').click();
  await page.waitForFunction(() => document.querySelector('.stk-dialog h2').textContent === 'De taak staat aan');
  assert.equal(await page.evaluate(() => db.tasks[0].enabled), true);
  await page.keyboard.press('Escape');
  await page.waitForFunction(() => document.activeElement?.dataset.stkAct === 'schedule');
});

test('the instruction leaves the work of a person to that person, and names the skills', async t => {
  const page = await open(t, {book: BOOK({links: {bots: [], skills: ['aanmaning', 'brief']}, steps: [
    {title: 'Schrijf', actor: 'Super Agent met Offertebot', text: 'Schrijf de brief.'}, {title: 'Beslis', actor: 'Teamleider, met AI-samenvatting', text: 'Keur goed of stuur terug.'},
    {title: 'Verstuur', actor: 'Jij, na controle door de Super Agent', text: 'Verstuur vanuit je eigen mailbox.'}, {title: 'Loop na', actor: 'jij', text: 'Controleer de bedragen.', prompt: 'Laat de aanmaningen van vandaag zien'}]})});
  await planned(page);
  const prompt = await page.inputValue('[name=prompt]'), steps = prompt.split(/\n(?=\d\. )/).slice(1).map(step => step.split('\n\n')[0].split('\n').slice(1).map(line => line.trim()));
  const notYou = who => `Dit doet ${who}. Bereid het voor en laat het klaarstaan voor deze persoon. Doe het niet zelf.`;
  assert.deepEqual(steps, [['Schrijf de brief.'],
    [notYou('Teamleider, met AI-samenvatting'), 'Wat er moet gebeuren: Keur goed of stuur terug.'],
    [notYou('een medewerker, na controle door de Super Agent'), 'Wat er moet gebeuren: Verstuur vanuit je eigen mailbox.'],
    ['Opdracht bij deze stap: Laat de aanmaningen van vandaag zien', 'De rest van deze stap doet een medewerker, niet jij. Laat het voor deze persoon klaarstaan.', 'Wat er moet gebeuren: Controleer de bedragen.']]);
  assert.match(prompt, /\n\nGebruik hierbij deze skills: aanmaning, brief\.\n\n/);
});

test('a step with the name of a bot is work for the bot, also when the playbook does not list that bot', async t => {
  const own = ['Finance Bot', 'de Debiteuren Bot', 'finbot', 'Super Agents', 'AI-assistent', 'Automatisch', 'Algemene bot'];
  // When in doubt it stays with a person: the bot then prepares the step and leaves it ready.
  const people = ['Teamleider met Finance Bot', 'Beheerder van de bot', 'Controller (Finance Bot)', 'Senior AI Architect', 'Marketing en Finance',
    'Marcel', 'Assistent Marcel', 'Teamleider - Finance Bot', 'jij - Finance Bot', 'Teamleider | Finance Bot', 'Medewerker zonder bot', 'Super Agent (controle door Marie)'];
  const page = await open(t, {book: BOOK({links: {bots: [], skills: []}, steps: [...own, ...people].map(actor => ({title: actor, actor, text: 'Doe het werk.'}))})});
  await planned(page);
  const steps = (await page.inputValue('[name=prompt]')).split(/\n(?=\d+\. )/).slice(1);
  assert.deepEqual(steps.map(step => /Doe het niet zelf/.test(step)), [...own.map(() => false), ...people.map(() => true)]);
});

test('the dialog says what choosing a bot does, and does not open for someone who left the playbook', async t => {
  const page = await open(t);
  await planned(page);
  assert.match(await text(page, '.stk-dialog'), /Verantwoordelijk voor deze taak\. De taak komt bij deze bot te staan, op de Bots-pagina en in het takenfilter\. Hij draait vanuit Algemene bot\./);
  await page.keyboard.press('Escape');
  await page.evaluate(() => { window.held = []; db.hold['/api/studio/playbook'] = held; });
  await act(page, 'schedule').click();
  await page.waitForFunction(() => held.length);
  await page.evaluate(async () => { box.innerHTML = 'Een ander scherm'; held[0](); await new Promise(done => setTimeout(done, 100)); });
  assert.equal(await page.locator('dialog').count(), 0);
  assert.deepEqual(await toasts(page), []);
});

test('a playbook of a team that was removed can still be planned', async t => {
  const page = await open(t, {book: BOOK({team: 'weg'})});
  await planned(page);
  await page.evaluate(() => { db.next['/api/crons/create'] = [{status: 400, error: 'Unknown team'}]; });
  await submit(page);
  await page.waitForSelector('[data-stk-made]');
  assert.deepEqual((await posts(page, '/api/crons/create')).map(body => body.value.team), ['weg', undefined]);
  assert.equal(await page.evaluate(() => db.tasks.length), 1);
});

test('a playbook without a time value says so instead of inventing one', async t => {
  const page = await open(t, {book: BOOK({value: {}, team: '', links: {}})});
  await planned(page);
  assert.equal(await page.inputValue('[name=bot]'), 'default');
  await submit(page);
  await page.waitForSelector('[data-stk-made]');
  const [create, link] = await posts(page);
  assert.deepEqual(create.value, {task: 'Aanmaningen versturen', source: 'playbook', unknown: true, unknown_reason: 'Het playbook heeft nog geen tijdwaarde'});
  assert.equal(link.op, 'link');   // the open bot needs no assigning
});

test('when a later step fails the task is not made again: only that step is repeated', async t => {
  const page = await open(t, {more: {next: {'/api/crons/assign': [500], link: [500]}}});
  await planned(page);
  await submit(page);
  await page.waitForSelector('[data-stk-made]');
  assert.match(await text(page, '.stk-dialog'), /is klaargezet en staat nog uit[\s\S]*Finance Bot kiezen is niet gelukt\. De taak staat nu bij Algemene bot[\s\S]*Koppelen aan dit playbook is niet gelukt/);
  await page.evaluate(() => { db.next.link = [500]; });
  await act(page, 'made-retry').click();
  await page.waitForFunction(() => !/Finance Bot kiezen is niet gelukt/.test(document.querySelector('.stk-dialog').innerText));
  assert.match(await text(page, '.stk-dialog'), /Koppelen aan dit playbook is niet gelukt/);
  await act(page, 'made-retry').click();
  await page.waitForFunction(() => !document.querySelector('[data-stk-act="made-retry"]'));
  const order = await page.evaluate(() => calls.filter(c => c.method === 'POST').map(c => c.body.op || c.path.split('/').pop()));
  assert.deepEqual(order, ['create', 'assign', 'link', 'assign', 'link', 'link']);
});

test('a lost answer never leads to a second task', async t => {
  const page = await open(t, {tasks: [TASK('old', {name: 'Aanmaningen versturen', state: 'ready'})], more: {next: {'/api/crons/create': ['late']}}});
  await planned(page);
  await page.evaluate(() => { db.next.jobs = ['Failed to fetch']; });   // looking for it fails as well
  await submit(page);
  await page.waitForFunction(() => /weten niet zeker/.test(document.querySelector('[data-stk-say]').textContent));
  assert.equal((await posts(page, '/api/crons/create')).length, 1);
  await submit(page);
  await page.waitForSelector('[data-stk-made]');
  assert.equal((await posts(page, '/api/crons/create')).length, 1);
  assert.deepEqual(await page.evaluate(() => db.links['playbook:pb_a']), ['made2']);   // the new one, not the old namesake
});

for (const there of [true, false]) test(`changed after a lost answer: the task is ${there ? 'there already and is shown as it is' : 'not there, so the new version is made'}`, async t => {
  const page = await open(t, {more: {next: {'/api/crons/create': [there ? 'late' : 'Failed to fetch']}}});
  await planned(page);
  await page.evaluate(() => { db.next.jobs = ['Failed to fetch']; });
  await submit(page);
  await page.waitForFunction(() => /weten niet zeker/.test(document.querySelector('[data-stk-say]').textContent));
  await page.fill('[name=title]', 'Andere naam');
  await page.selectOption('[name=often]', 'monthly');
  await submit(page);
  await page.waitForSelector('[data-stk-made]');
  const stored = await page.evaluate(() => db.tasks.map(task => [task.name, task.schedule])), said = await text(page, '.stk-dialog');
  assert.deepEqual(stored, [there ? ['Aanmaningen versturen', '0 8 * * 1-5'] : ['Andere naam', '0 8 1 * *']]);
  assert.ok(said.includes(`${stored[0][0]} is klaargezet`) && said.includes(stored[0][1]), said);
  assert.equal(/De taak stond er al, zoals je hem de eerste keer had ingevuld/.test(said), there);
});

test('a schedule that is not right gets one plain sentence, before and after asking the server', async t => {
  const page = await open(t, {more: {next: {}}});
  await page.evaluate(() => { const real = api; api = async (url, opts) => { if (url === '/api/crons/create') { calls.push({method: 'POST', path: url}); throw Object.assign(new Error('Invalid cron expression'), {status: 400}); } return real(url, opts); }; });
  await planned(page, () => page.selectOption('[name=often]', 'own'));
  const said = async cron => { await page.fill('[name=cron]', cron); await submit(page); await page.waitForFunction(() => document.querySelector('.stk-error') && !document.querySelector('[data-stk-busy]')); return text(page, '[data-stk-say]'); };
  assert.equal(await said('elke dag'), 'Dit schema klopt niet. Gebruik vijf velden, bijvoorbeeld 0 8 * * 1-5.');
  assert.equal(await page.locator('[data-stk-words]').textContent(), '');   // not "Elke dag", as if it is right
  assert.deepEqual(await posts(page), []);
  assert.equal(await said('99 99 * * *'), 'Dit schema klopt niet. Gebruik vijf velden, bijvoorbeeld 0 8 * * 1-5.');
  assert.equal((await posts(page)).length, 1);
});

// The place on screen where a message is, and what is on top there.
const inView = (page, sel) => page.evaluate(sel => {
  const el = document.querySelector(sel), box = el.getBoundingClientRect(), dialog = el.closest('dialog').getBoundingClientRect();
  return box.height > 0 && box.top >= dialog.top && box.bottom <= Math.min(dialog.bottom, innerHeight) && document.elementFromPoint(box.left + 5, box.top + box.height / 2) === el;
}, sel);
for (const [width, height] of [[1366, 768], [390, 844]]) test(`an error in a dialog is in view at ${width}x${height}`, async t => {
  const tasks = Array.from({length: 30}, (_, i) => TASK('t' + i));
  const page = await open(t, {tasks, css: true, viewport: {width, height}, more: {next: {link: [500], '/api/crons/create': [403]}}});
  await planned(page);
  await submit(page);
  await page.waitForSelector('[data-stk-say].stk-error');
  assert.ok(await inView(page, '[data-stk-say]'));
  await page.keyboard.press('Escape');
  await panel(page);
  await act(page, 'pick-task').click();
  await page.click('.stk-option');
  await page.waitForSelector('[data-stk-say].stk-error');
  assert.ok(await inView(page, '[data-stk-say]'));
  await page.locator('.stk-option').last().scrollIntoViewIfNeeded();
  assert.ok(await inView(page, '[data-stk-say]'));
});

test('a refused task is reported with the reason, and the form stays filled in', async t => {
  const page = await open(t);
  await page.evaluate(() => { const real = api; api = async (url, opts) => { if (url === '/api/crons/create') { calls.push({method: 'POST', path: url}); throw Object.assign(new Error('Er zijn al te veel taken.'), {status: 400}); } return real(url, opts); }; });
  await planned(page, () => page.fill('[name=title]', 'Mijn naam'));
  await submit(page);
  await page.waitForFunction(() => document.querySelector('[data-stk-say]').classList.contains('stk-error'));
  assert.equal(await text(page, '[data-stk-say]'), 'De taak is niet klaargezet. Er zijn al te veel taken.');
  assert.equal(await page.inputValue('[name=title]'), 'Mijn naam');
  assert.equal(await page.locator('.stk-dialog [type=submit]').isEnabled(), true);
});

// ── Use case ────────────────────────────────────────────────────────────────

test('a use case shows what it gives back and asks only the owner if an estimate is right', async t => {
  const guess = {label: 'estimated', per: 'run', minutes: 50};
  const page = await open(t, {links: {'usecase:uc_a': ['t1', 't2', 't3']}, more: {total: TOTAL(6, {minutes_estimated: 300, failed: 1})},
    tasks: [TASK('t1', {value: guess, return: RET(6, {minutes: 300, label: 'estimated'})}), TASK('t2', {value: guess, mine: false}), TASK('t3', {value: {...guess, label: 'confirmed'}})]});
  await panel(page, 'usecase', 'uc_a');
  assert.deepEqual(await page.locator('.pbx-tile-value').allInnerTexts(), ['6', '5 uur', '1']);
  assert.match(await rowOf(page, 'Taak t1').innerText(), /6 keer gewerkt, ongeveer 5 uur bespaard \(schatting\)[\s\S]*Geschat: 50 minuten winst per keer/);
  assert.deepEqual(await act(page, 'guess').evaluateAll(list => list.map(b => b.dataset.stkJob + b.dataset.stkAnswer)), ['t1yes', 't1less', 't1more']);
  await page.click('[data-stk-answer=less]');
  await page.waitForFunction(() => toasts.length);
  assert.deepEqual(await posts(page, '/api/value/job'), [{action: 'confirm', job_id: 't1', store: 'default', answer: 'less', retries: 0}]);
  await page.evaluate(() => { db.total = null; db.tasks[0].state = 'new'; SPStudioTasks.invalidate(); });
  await panel(page, 'usecase', 'uc_a');
  assert.equal(await page.locator('.pbx-tile-value >> nth=1').innerText(), '·');   // not "0"
});

test('the tile with the time saved never says "not run" about a task that did run', async t => {
  const page = await open(t, {tasks: [TASK('t1')], links: {'usecase:uc_a': ['t1']}});
  const tile = async total => { await page.evaluate(total => { db.total = total; SPStudioTasks.invalidate(); }, total); await panel(page, 'usecase', 'uc_a'); return page.locator('.pbx-tile-tag >> nth=1').innerText(); };
  assert.equal(await tile(TOTAL(0, {quiet: 40})), 'geen tijd bespaard');
  assert.equal(await tile(TOTAL(0, {failed: 12, no_value: 1})), 'nog niet bekend');
  assert.equal(await tile(TOTAL(3, {unchecked: 3})), 'nog niet bekend');
  assert.equal(await page.locator('.pbx-tile-value >> nth=0').innerText(), '·');   // times worked: not 3, and not 0
  assert.equal(await tile(TOTAL(0, {no_value: 1})), 'nog niet gedraaid');
});

test('an estimate that looks too high cannot be confirmed with one click', async t => {
  const value = {label: 'estimated', per: 'run', minutes: 120};
  const page = await open(t, {links: {'usecase:uc_a': ['t1', 't2']}, more: {total: TOTAL(82, {minutes_estimated: 240, high: 1})},
    tasks: [TASK('t1', {value, return: RET(80, {minutes: 9600, label: 'estimated', high: true})}), TASK('t2', {value, return: RET(2, {minutes: 240, label: 'estimated'})})]});
  await panel(page, 'usecase', 'uc_a');
  assert.match(await text(page, '#box'), /Bij 1 taak lijkt de tijdwaarde te hoog\. Die telt niet mee\./);
  assert.deepEqual(await act(page, 'guess').evaluateAll(list => [...new Set(list.map(b => b.dataset.stkJob))]), ['t2']);
});

// ── The section ─────────────────────────────────────────────────────────────

const MATCH = (id, title, why = ['bank']) => ({kind: 'playbook', id, title, why, same_bot: false, by: 'words'});
const section = async page => { await page.evaluate(() => SPStudioTasks.render(box)); await page.waitForSelector('.stk-page-tiles'); };

test('a suggestion is only linked by a click, with a choice when there are more', async t => {
  const page = await open(t, {tasks: [TASK('t1'), TASK('t2')], more: {suggestions: {ai: {state: 'done'}, items: [
    {job: TASK('t1'), matches: [MATCH('pb_a', 'Aanmaningen versturen'), MATCH('pb_b', 'Bank bijwerken', ['bank', 'boeken'])]}, {job: TASK('t2'), matches: [{...MATCH('pb_a', 'Aanmaningen versturen', []), same_bot: true, by: 'ai'}]}]}}});
  await section(page);
  await page.waitForSelector('.stk-found');
  assert.deepEqual(await posts(page), []);
  assert.equal(await page.locator('.stk-found >> nth=1').locator('.stk-match .om-row-sub').innerText(), 'Zelfde bot · gekozen door AI');
  await page.selectOption('[data-stk-choose=t1]', 'pb_b');
  assert.match(await page.locator('.stk-found >> nth=0').innerText(), /Zelfde woorden: bank, boeken/);
  await act(page, 'accept').first().click();
  await page.waitForFunction(() => document.activeElement?.dataset.stkAct === 'undo');
  assert.deepEqual(await page.evaluate(() => db.links), {'playbook:pb_b': ['t1']});
  await page.waitForFunction(() => /Bank bijwerken/.test(document.querySelector('[data-stk-part=linked]').innerText));
  assert.equal(await page.locator('.stk-found').count(), 1);
  await act(page, 'reject').click();
  await page.waitForFunction(() => /hoort niet bij/.test(document.querySelector('.stk-undo').innerText));
  assert.deepEqual((await posts(page)).map(c => [c.op, c.job_id, c.id]), [['link', 't1', 'pb_b'], ['reject', 't2', 'pb_a']]);
});

test('a double click links one task, not also the one that moves up', async t => {
  const page = await open(t, {tasks: [TASK('t1'), TASK('t2')], more: {suggestions: {ai: {state: 'done'}, items: ['t1', 't2'].map(id => ({job: TASK(id), matches: [MATCH('pb_a', 'Aanmaningen versturen')]}))}}});
  await section(page);
  await page.waitForSelector('.stk-found');
  const {x, y} = await act(page, 'accept').first().boundingBox();
  await page.mouse.click(x + 5, y + 5);
  await page.waitForFunction(() => document.querySelectorAll('.stk-found').length === 1);
  await page.evaluate(([x, y]) => { const next = document.querySelector('[data-stk-act=accept]'); next.style.cssText = `position:fixed;left:${x}px;top:${y}px`; }, [x, y]);   // whatever the layout is: under the pointer
  await page.mouse.down({clickCount: 2}); await page.mouse.up({clickCount: 2});
  await page.waitForTimeout(100);
  assert.deepEqual((await posts(page)).map(c => [c.op, c.job_id]), [['link', 't1']]);
});

test('after the last suggestion no question without a task stays behind', async t => {
  const page = await open(t, {tasks: [TASK('t1'), TASK('t2')], more: {suggestions: {ai: {state: 'done'}, items: [{job: TASK('t1'), matches: [MATCH('pb_a', 'Aanmaningen versturen')]}]}}});
  await page.evaluate(() => { const real = api; api = async (url, opts) => { if (JSON.parse(opts?.body || '{}').op === 'suggest') return {ok: true, ai: {state: 'done'}}; return real(url, opts); }; });
  await section(page);
  await page.waitForFunction(() => /Hoort deze taak bij dit playbook\?/.test(document.querySelector('[data-stk-part=suggest]').innerText));
  await page.evaluate(() => { db.suggestions.items = []; return SPStudioTasks.render(box); });
  await page.waitForSelector('.stk-ai');
  assert.deepEqual(await page.locator('[data-stk-part=suggest]').locator('h3, p, span, button').allInnerTexts(), ['Voorstellen om te koppelen', 'Er zijn nu geen voorstellen.', 'AI heeft je taken bekeken.', 'Zoek opnieuw met AI']);
  await act(page, 'suggest').click();
  await page.waitForFunction(() => /Er is niets nieuws om te vergelijken\./.test(document.querySelector('.stk-ai').innerText));
});

test('the AI starts by itself once, and only for someone who can link something', async t => {
  const page = await open(t, {tasks: [TASK('t1')], more: {suggestions: {items: [], ai: {state: 'idle'}}}});
  const asked = async change => {
    await page.evaluate(change => { calls.length = 0; db.suggestions.ai = {state: 'idle'}; db.can_create = true; db.links = {}; Object.assign(db, change); }, change);
    await section(page); await page.waitForTimeout(80);
    return (await posts(page)).map(c => c.op);
  };
  assert.deepEqual(await asked({}), ['suggest']);
  assert.match(await text(page, '.stk-ai'), /AI vergelijkt je taken/);
  assert.deepEqual(await asked({can_create: false}), []);
  assert.equal(await text(page, '[data-stk-part=suggest]'), '');
  assert.deepEqual(await asked({links: {'playbook:pb_a': ['t1']}}), []);
  for (const state of ['done', 'failed']) assert.deepEqual(await asked({suggestions: {items: [], ai: {state}}}), []);
  await page.evaluate(() => { calls.length = 0; db.suggestions.ai = {state: 'idle'}; db.next.suggest = [500]; });
  await section(page); await page.waitForTimeout(80);
  await act(page, 'pick-target').evaluate(b => b.closest('details').open = true);
  assert.deepEqual([(await posts(page)).length, await toasts(page)], [1, []]);   // nobody asked for it, so a failure is not a message
});

test('the search with AI polls only while it runs', async t => {
  const page = await open(t, {tasks: [TASK('t1')], clock: true});
  await section(page);
  await act(page, 'suggest').click();
  await page.waitForSelector('.st-pulse', {state: 'attached'});
  const asked = () => page.evaluate(() => calls.filter(c => c.view === 'suggestions').length);
  const before = await asked();
  await page.clock.runFor(3100);
  await page.waitForFunction(n => calls.filter(c => c.view === 'suggestions').length === n + 1, before);
  await page.evaluate(item => { db.suggestions = {items: [item], ai: {state: 'done', checked: 1}}; }, {job: TASK('t1'), matches: [MATCH('pb_a', 'Aanmaningen versturen')]});
  await page.clock.runFor(3100);
  await page.waitForSelector('.stk-found');
  assert.match(await text(page, '.stk-ai'), /AI heeft je taken bekeken\./);
  await page.clock.runFor(20000);
  assert.equal(await asked(), before + 2);
});

test('a click at the moment the AI changes the list links nothing', async t => {
  const item = id => ({job: TASK(id), matches: [MATCH('pb_a', 'Aanmaningen versturen')]});
  const page = await open(t, {tasks: [TASK('t1'), TASK('t2')], clock: true, more: {suggestions: {ai: {state: 'running'}, items: [item('t1')]}}});
  await section(page);
  await page.waitForSelector('.stk-found');
  await page.evaluate(items => {
    db.suggestions = {items, ai: {state: 'done'}};
    new MutationObserver((_, seen) => { if (document.querySelectorAll('.stk-found').length === 2) { seen.disconnect(); document.querySelector('[data-stk-act=accept]').click(); window.clicked = true; } }).observe(box, {childList: true, subtree: true});
  }, [item('t2'), item('t1')]);
  await page.clock.runFor(3100);
  await page.waitForFunction(() => window.clicked);
  await page.clock.runFor(1000);
  assert.deepEqual(await posts(page), []);
  await act(page, 'accept').first().click();
  await page.waitForFunction(() => document.querySelectorAll('.stk-found').length === 1);
  assert.deepEqual((await posts(page)).map(c => [c.op, c.job_id]), [['link', 't2']]);
});

test('the section shows every task once, finds what is not linked, and stays quiet once another screen is open', async t => {
  const page = await open(t, {tasks: [TASK('t1', {state: 'failing', streak: 3}), TASK('t2'), TASK('t3', {name: 'Offerte nabellen'}), TASK('t4')],
    links: {'playbook:pb_a': ['t1', 't2'], 'usecase:uc_a': ['t1', 't2']}, more: {total: TOTAL(6, {minutes_confirmed: 240})}});
  await section(page);
  await page.waitForFunction(() => /4 uur/.test(box.innerText));
  assert.deepEqual(await page.locator('.stk-page-tiles .pbx-tile-value').allInnerTexts(), ['2', '2', '1', '4 uur']);
  assert.match(await page.locator('.stk-page-tiles .pbx-tile >> nth=3').innerText(), /^Bespaard door gekoppelde taken\s*4 uur\s*laatste 28 dagen · bevestigd$/);
  const names = part => page.locator(`[data-stk-part=${part}] .om-row-title`).allInnerTexts(), chips = part => page.locator(`[data-stk-part=${part}] .stk-chip`).allInnerTexts().then(list => list.map(s => s.trim()));
  assert.deepEqual([await names('failing'), await names('linked')], [['Taak t1'], ['Taak t2']]);
  for (const part of ['failing', 'linked']) assert.deepEqual(await chips(part), ['Aanmaningen versturen', 'Debiteuren']);
  assert.equal(await act(page, 'unlink').count(), 0);
  assert.equal(await page.locator('[data-stk-part=failing] .om-badge').count(), 0);
  assert.match(await text(page, '[data-stk-part=failing]'), /Laatste keer [^\n]* · 3 keer achter elkaar mislukt$/m);
  await page.locator('[data-stk-part=linked] .stk-chip-open').first().click();
  assert.deepEqual(await page.evaluate(() => opened), ['playbook pb_a']);
  await page.click('[data-stk-rest] summary');
  await page.fill('[data-stk-find-rest]', 'offerte');
  assert.deepEqual(await page.locator('[data-stk-rest] .om-row-title').allInnerTexts(), ['Offerte nabellen']);
  await page.locator('[data-stk-rest] [data-stk-act="pick-target"]').click();
  await page.waitForSelector('.stk-option');
  await page.fill('[data-stk-find]', 'bank');
  assert.deepEqual(await page.locator('.stk-option strong').allInnerTexts(), ['Bank bijwerken']);
  await page.click('.stk-option');
  await page.waitForFunction(() => !document.querySelector('.stk-dialog'));
  assert.deepEqual(await page.evaluate(() => db.links['playbook:pb_b']), ['t3']);
  assert.equal(await page.inputValue('[data-stk-find-rest]'), 'offerte');
  assert.deepEqual(await names('linked'), ['Offerte nabellen', 'Taak t2']);

  await panel(page, 'usecase', 'uc_a');   // another Studio screen in the same box
  await act(page, 'unlink').first().click();
  await page.waitForFunction(() => document.activeElement?.dataset.stkAct === 'undo');
  assert.deepEqual(await toasts(page), [['success', 'Offerte nabellen hoort nu bij Bank bijwerken.']]);
});

test('linking the row under the keyboard goes back to the search field of that list', async t => {
  const page = await open(t, {tasks: [TASK('t1'), TASK('t2')]});
  await section(page);
  await page.click('[data-stk-rest] summary');
  await page.locator('[data-stk-rest] [data-stk-act="pick-target"]').first().focus();
  await page.keyboard.press('Enter');
  await page.locator('.stk-option').first().focus();
  await page.keyboard.press('Enter');
  await page.waitForFunction(() => !document.querySelector('.stk-dialog'));
  assert.equal(await page.evaluate(() => document.activeElement.dataset.stkFindRest), '');
});

test('many linked tasks: twelve first, then all', async t => {
  const tasks = Array.from({length: 14}, (_, i) => TASK('t' + i));
  const page = await open(t, {tasks, links: {'playbook:pb_a': tasks.map(task => task.id)}});
  await section(page);
  const rows = page.locator('[data-stk-part=linked] .stk-row');
  assert.equal(await rows.count(), 12);
  assert.equal(await text(page, '[data-stk-act=all]'), 'Toon alle 14');
  await act(page, 'all').click();
  assert.equal(await rows.count(), 14);
  await act(page, 'all').click();
  assert.equal(await rows.count(), 12);
});

test('a failing task offers only what this person can do, and can still be linked', async t => {
  const bad = more => ({state: 'failing', streak: 3, ...more});
  const page = await open(t, {tasks: [TASK('all', bad()), TASK('own', bad({can_repair: false})), TASK('none', bad({can_repair: false, mine: false}))]});
  await section(page);
  const buttons = name => page.locator('[data-stk-part=failing] .stk-row', {hasText: 'Taak ' + name}).locator('button').evaluateAll(list => list.map(b => b.dataset.stkAct));
  assert.deepEqual([await buttons('all'), await buttons('own'), await buttons('none')], [['repair', 'workout', 'open'], ['workout', 'open'], ['open']]);
  assert.equal(await page.locator('[data-stk-rest] [data-stk-act=pick-target]').count(), 3);
});

test('someone who can only look is not told to plan something', async t => {
  const page = await open(t, {more: {can_create: false, total: TOTAL(0)}});
  await page.evaluate(() => { window.held = []; db.hold.overview = held; return SPStudioTasks.render(box); });
  await page.evaluate(async () => { held[0](); await new Promise(done => setTimeout(done, 100)); });   // the figures come last and say nothing here
  assert.match(await text(page, '#box'), /Er zijn geen geplande taken die jij mag zien\./);
  assert.equal(await page.locator('#box button').count(), 0);
});

test('no access to the section: a sentence, no retry button', async t => {
  const page = await open(t, {more: {next: {index: [403]}}});
  await page.evaluate(() => SPStudioTasks.render(box));
  assert.match(await text(page, '#box'), /Je hebt geen toegang tot geplande taken/);
  assert.equal(await act(page, 'retry').count(), 0);
});

// ── Opening, repairing, the task screen ─────────────────────────────────────

test('repair waits in the message box, work out opens the use case, a lost task is said', async t => {
  const page = await open(t, {tasks: [TASK('t1', {state: 'failing', store: 'finbot'})]});
  await page.fill('#msg', 'Mijn eigen begin');
  assert.equal(await page.evaluate(() => SPStudioTasks.repair({id: 't1', store: 'finbot'})), true);
  assert.equal(await page.inputValue('#msg'), 'Mijn eigen begin\n\nDe taak mislukt steeds.');
  assert.equal(await page.evaluate(() => SPStudioTasks.workout({id: 't1', store: 'finbot'})), true);
  assert.equal(await page.evaluate(() => SPStudioTasks.openTask({id: 't1', store: 'finbot', bot: 'finbot'})), true);
  assert.deepEqual(await page.evaluate(() => opened), ['chat chat1 finbot', 'usecase uc_new', 'task t1']);
  assert.deepEqual((await posts(page)).map(c => [c.op, c.store, c.lang, c.retries]), [['repair', 'finbot', 'nl', 0], ['workout', 'finbot', 'nl', 0]]);
  assert.equal(await page.evaluate(() => SPStudioTasks.openTask({id: 'weg', store: 'default', bot: 'default'})), false);
  await page.evaluate(() => { db.next.repair = [403]; });
  assert.equal(await page.evaluate(() => SPStudioTasks.repair({id: 't1', store: 'finbot'})), false);
  assert.deepEqual((await toasts(page)).map(row => row[1]), ['Deze taak bestaat niet meer, of je mag hem niet zien.', 'Je kunt deze taak niet in een chat herstellen. Dat kan alleen de eigenaar van de taak die de bot mag gebruiken.']);
});

test('the task screen shows where a task belongs and opens it', async t => {
  const page = await open(t, {tasks: [TASK('t1')], links: {'usecase:uc_a': ['t1']}});
  await page.evaluate(() => { mainTasks.innerHTML = SPStudioTasks.jobRowHtml({id: 't1', name: 'Taak t1'}); });
  await page.waitForSelector('.stk-chip');
  assert.match(await text(page, '[data-stk-jobrow]'), /Hoort bij[\s\S]*Debiteuren[\s\S]*Koppel aan playbook/);
  await page.evaluate(() => { _currentPanel = 'tasks'; });
  await page.click('.stk-chip-open');
  await page.waitForFunction(() => opened.length === 2);
  assert.deepEqual(await page.evaluate(() => opened), ['studio', 'usecase uc_a']);
  await page.evaluate(() => { db.can_create = false; db.links = {}; SPStudioTasks.invalidate(); mainTasks.innerHTML = SPStudioTasks.jobRowHtml({id: 't1', name: 'Taak t1'}); });
  await page.waitForFunction(() => calls.filter(c => c.view === 'index').length === 2);
  assert.equal(await page.locator('[data-stk-jobrow]').isVisible(), false);   // nothing to say and nothing to do
});

// ── The hooks in the other Studio files ─────────────────────────────────────

const LIBRARY = ['studio_playbook_view.js', 'studio_tasks.js', 'studio_library.js'];

test('saving a playbook leaves its old task links alone', async t => {
  const page = await open(t, {scripts: LIBRARY});
  await page.evaluate(async () => { SPStudio.setTab = () => SPLibrary.render(box, 'playbooks', []); await SPLibrary.openPlaybook('pb_a'); });
  await page.click('[data-pb-edit]');
  assert.equal(await page.locator('[data-pb-l=tasks]').count(), 0);
  await page.fill('[data-pb-l=skills]', 'aanmaning, brief');
  await page.click('[data-pb-save]');
  await page.waitForFunction(() => calls.some(c => c.path === '/api/studio/playbook' && c.method === 'POST'));
  const [saved] = await posts(page, '/api/studio/playbook');
  assert.deepEqual(saved.links, {bots: ['finbot'], skills: ['aanmaning', 'brief']});   // without the key the server keeps what it has
});

test('the playbook page has the block and the button, and saving after unlinking does not bring the task back', async t => {
  const page = await open(t, {scripts: LIBRARY, tasks: [TASK('t1', {name: 'Oude taaknaam'})], links: {'playbook:pb_a': ['t1']}});
  await page.evaluate(async () => { SPStudio.setTab = () => SPLibrary.render(box, 'playbooks', []); await SPLibrary.openPlaybook('pb_a'); });
  await page.waitForSelector('.stk-row');
  assert.equal(await page.locator('.pb-toolbar [data-stk-act=schedule]').count(), 1);
  assert.equal(await page.locator('.pbx-links [data-pbx-link=task]').count(), 0);
  await act(page, 'unlink').click();
  await page.waitForSelector('.stk-undo');
  await page.click('[data-pb-edit]');
  await page.click('[data-pb-save]');
  await page.waitForFunction(() => calls.some(c => c.path === '/api/studio/playbook' && c.method === 'POST'));
  assert.equal('tasks' in (await posts(page, '/api/studio/playbook'))[0].links, false);
});

test('an idea that is being typed survives a repaint of the backlog', async t => {
  const page = await open(t, {scripts: ['studio_tasks.js', 'studio_proposals.js', 'studio_library.js']});
  await page.evaluate(() => {
    const real = SPStudioProposals.mount;
    SPStudioProposals.mount = (root, o) => { window.reload = o.reload; return real(root, o); };
    return SPLibrary.render(box, 'backlog', []);
  });
  await page.fill('[data-bl-add] [name=title]', 'half getypt');
  await page.evaluate(() => { db.backlog.push({id: 'x', title: 'Idee van een ander', status: 'idea'}); return reload(); });
  await page.waitForFunction(() => /Idee van een ander/.test(box.innerText));
  assert.equal(await page.inputValue('[data-bl-add] [name=title]'), 'half getypt');
  assert.equal(await page.evaluate(() => document.activeElement.name), 'title');
  await page.keyboard.press('Enter');
  await page.waitForFunction(() => /half getypt/.test(box.innerText));
  assert.equal(await page.inputValue('[data-bl-add] [name=title]'), '');
});

const CASE = {id: 'uc_a', title: 'Debiteuren', phase: 'build', team: '', editable: true, opportunities: [], notes: [], process: {}, build_log: [], playbook: {version: 1, components: [
  {key: 'a', type: 'task', include: true, name: 'Aanmaningen', prompt: 'Doe dit', schedule: '0 7 * * 1-5', before_minutes: 30, review_minutes: 5},
  {key: 'b', type: 'task', include: true, name: 'Overzicht', prompt: 'Doe dat', schedule: '0 9 * * 1', before_minutes: 0}]}};
const studio = async (t, more) => {
  const page = await open(t, {scripts: ['studio_tasks.js', 'studio_portfolio.js', 'studio.js'], more});
  await page.evaluate(doc => {
    document.body.insertAdjacentHTML('beforeend', '<div id="panelStudio"></div>');
    mainStudio.innerHTML = ''; window.usecase = doc;
    const real = api;
    api = async (url, opts = {}) => {
      if (!url.startsWith('/api/studio/usecase')) return real(url, opts);
      if (url.startsWith('/api/studio/usecases')) return {usecases: [{id: doc.id, title: doc.title, phase: doc.phase}], teams: []};
      if (opts.body) Object.assign(usecase, JSON.parse(opts.body));
      return structuredClone(usecase);
    };
  }, CASE);
  return page;
};

test('building a use case remembers and links its tasks, and says what did not work', async t => {
  const page = await studio(t, {next: {link: [null, 500]}});
  await page.evaluate(async () => { await SPStudio.load(); await SPStudio.openUseCase('uc_a'); });
  await page.click('[data-st-build]');
  await page.waitForFunction(() => usecase.build_log.length === 2);
  const made = await posts(page, '/api/crons/create');
  assert.deepEqual(made.map(c => [c.name, c.enabled, c.retries]), [['Aanmaningen', false, 0], ['Overzicht', false, 0]]);
  assert.deepEqual(await page.evaluate(() => usecase.build_log.map(row => [row.status, row.job_id, row.store, row.error || ''])),
    [['ok', 'made1', 'default', ''], ['ok', 'made2', 'default', 'Gemaakt, maar nog niet gekoppeld aan deze use case.']]);
  assert.deepEqual(await page.evaluate(() => db.links), {'usecase:uc_a': ['made1']});
});

test('a use case shows its tasks in every step, and what they give back only when measuring', async t => {
  const page = await studio(t, {tasks: [TASK('t1', {value: {label: 'estimated', per: 'run', minutes: 50}})], links: {'usecase:uc_a': ['t1']}});
  const show = phase => page.evaluate(async phase => { usecase.phase = phase; await SPStudio.load(); await SPStudio.openUseCase('uc_a'); }, phase);
  await show('design');
  await page.waitForSelector('.stk-row');
  assert.match(await text(page, '.stk-panel'), /^Taken bij deze use case[\s\S]*Taak t1[\s\S]*Volgende keer[\s\S]*Openen[\s\S]*Laatste 28 dagen: nog niet gedraaid\.$/);
  assert.equal(await page.locator('.stk-panel .pbx-tile, .stk-guess').count(), 0);
  await show('measure');
  await page.waitForSelector('.stk-panel .pbx-tile');
  assert.equal(await page.locator('[data-stk-panel]').count(), 1);
  assert.match(await text(page, '#mainStudio'), /Hier zie je daarna wat deze use case echt oplevert\. In Management tellen ook de keren mee waarin er niets te doen was\./);
  await page.evaluate(() => { db.links = {}; SPStudioTasks.invalidate(); });
  await show('design');
  await page.waitForFunction(() => !document.querySelector('.stk-panel'));
  assert.equal(await page.locator('[data-stk-panel]').innerHTML(), '');   // no block to say that there is nothing
});

test('the section is in the Studio menu only for someone who may see tasks', async t => {
  const item = '#panelStudio [data-st-hub=jobs]';
  const page = await studio(t);
  await page.evaluate(() => SPStudio.load());
  await page.waitForSelector(item);
  await page.click(item);
  await page.waitForFunction(() => /Nog geen geplande taken/.test(mainStudio.innerText));
  const denied = await studio(t, {next: {index: [403]}});
  await denied.evaluate(() => SPStudio.load());
  await denied.evaluate(() => SPStudioTasks.allowed());
  assert.equal(await denied.locator('#panelStudio [data-st-hub=backlog]').count(), 1);
  assert.equal(await denied.locator(item).count(), 0);
});
