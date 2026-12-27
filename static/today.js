/* Start of the day on the Studio overview, plus counters in the navigation.

   Adds to the overview (static/workplace.js) what a first visit needs:
   - one place to ask, with three starters that fill the field;
   - "Wacht op jou": what is waiting for this person right now, and below it
     their own scheduled tasks that keep failing, each with a way forward.
   The same counts show as a small badge on My approvals and Governance in the
   rail, so waiting work is visible from every screen. Failing tasks are left out
   of those badges: neither screen lists them.

   Nothing is stored here. Every list comes from routes the viewer may already
   read; a source the viewer may not read is left out. */
(function(){
  'use strict';
  const NL = {
    briefing:'Dagbriefing', live:'Luister & bespreek', incomplete:'Een deel van de informatie is niet beschikbaar.',
    scouts:'Laatste Scout-briefings', no_scouts:'Er zijn geen Scout-briefings.',
    ask_title: 'Waar kan ik je mee helpen?', ask_placeholder: 'Bijvoorbeeld: maak een offerte voor…', ask_send: 'Stel je vraag',
    ask_hint: 'Voorbeelden om mee te beginnen',
    s1: 'Vat mijn mail van vandaag samen', s2: 'Wat staat er vandaag in mijn agenda?', s3: 'Plan mijn week',
    wait_title: 'Wacht op jou', wait_none: 'Niets wacht op jou.', wait_all: 'Alles bekijken', view: 'Bekijk',
    wait_review: 'Klaar voor jouw controle', wait_input: 'Heeft jouw antwoord nodig', wait_screen: 'Vraagt je om mee te kijken',
    wait_access_one: '1 toegangsverzoek wacht op een besluit', wait_access_many: '{n} toegangsverzoeken wachten op een besluit',
    wait_mine_one: 'Je eigen verzoek wacht op goedkeuring', wait_mine_many: 'Je {n} eigen verzoeken wachten op goedkeuring',
    sub_none: 'Niets wacht op jou.', sub_one: 'Eén ding wacht op jou.', sub_many: '{n} dingen wachten op jou.',
    badge_one: '1 wacht op jou', badge_many: '{n} wachten op jou',
    fail_title: 'Taken die steeds mislukken', fail_streak: '{n} keer achter elkaar mislukt', fail_streak_max: 'meer dan 99 keer achter elkaar mislukt',
    fail_open: 'Open taak', fail_repair: 'Herstellen', fail_workout: 'Uitwerken in Studio', fail_hide: 'Verbergen',
    fail_all: 'Toon alle {n}', fail_less: 'Toon minder', fail_rest: 'Nog {n} bij Geplande taken',
    fail_hidden: '{name} is verborgen.', undo: 'Ongedaan maken',
    fail_brief: 'Taken die steeds mislukken: {n}. Namen: {names}', fail_brief_more: 'Taken die steeds mislukken: {n}. De eerste drie: {names}',
    act_failed: 'Dat lukte niet. Probeer het later opnieuw.', act_denied: 'Je mag dit niet doen. Vraag je beheerder om toegang.'
  };
  const EN = {
    briefing:'Daily briefing', live:'Listen & discuss', incomplete:'Some information is currently unavailable.',
    scouts:'Latest Scout briefings', no_scouts:'There are no Scout briefings.',
    ask_title: 'What can I help you with?', ask_placeholder: 'For example: draft a quote for…', ask_send: 'Ask your question',
    ask_hint: 'Examples to start with',
    s1: 'Summarise my email today', s2: 'What is on my calendar today?', s3: 'Plan my week',
    wait_title: 'Waiting on you', wait_none: 'Nothing is waiting on you.', wait_all: 'View all', view: 'View',
    wait_review: 'Ready for your review', wait_input: 'Needs your answer', wait_screen: 'Asks you to take a look',
    wait_access_one: '1 access request is waiting for a decision', wait_access_many: '{n} access requests are waiting for a decision',
    wait_mine_one: 'Your own request is waiting for approval', wait_mine_many: 'Your {n} own requests are waiting for approval',
    sub_none: 'Nothing is waiting on you.', sub_one: 'One thing is waiting on you.', sub_many: '{n} things are waiting on you.',
    badge_one: '1 waiting on you', badge_many: '{n} waiting on you',
    fail_title: 'Tasks that keep failing', fail_streak: 'failed {n} times in a row', fail_streak_max: 'failed more than 99 times in a row',
    fail_open: 'Open task', fail_repair: 'Repair', fail_workout: 'Work out in Studio', fail_hide: 'Hide',
    fail_all: 'Show all {n}', fail_less: 'Show less', fail_rest: '{n} more under Scheduled tasks',
    fail_hidden: '{name} is hidden.', undo: 'Undo',
    fail_brief: 'Tasks that keep failing: {n}. Names: {names}', fail_brief_more: 'Tasks that keep failing: {n}. The first three: {names}',
    act_failed: 'That did not work. Try again later.', act_denied: 'You may not do this. Ask your admin for access.'
  };
  function lang(){ try { return String(localStorage.getItem('hermes-lang') || document.documentElement.lang || 'nl').slice(0, 2); } catch (_e) { return 'nl'; } }
  function w(key, vars){
    let s = (lang() === 'en' ? EN : NL)[key] || NL[key] || key;
    Object.entries(vars || {}).forEach(([k, v]) => { s = s.replace('{' + k + '}', () => String(v)); });
    return s;
  }
  const H = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const allowed = panel => !!(window.SynthPulseWorkspace && window.SynthPulseWorkspace.allowed(panel));
  const mayTasks = () => !!(window.SynthPulseWorkspace && window.SynthPulseWorkspace.permitted('tasks'));
  const get = url => (typeof api === 'function' ? api(url, { timeoutToast: false, redirect401: false }) : Promise.reject()).catch(() => null);

  const state = { items: null, failing: [], failingTotal: 0, canAct: false, mine: 0, decide: 0, at: 0, loading: null };
  // The decision queue is admin only. A non-admin got a 403 on every refresh
  // (about 600 governance denials a day for iFlair, Stephen and Hrishi,
  // 19-11-2026), so after the first refusal it is not asked again this page.
  let queueDenied = false;
  const queueGet = () => queueDenied ? Promise.resolve(null)
    : (typeof api === 'function' ? api('/api/governance/approvals', { timeoutToast: false, redirect401: false }) : Promise.reject())
      .catch(e => { const st = e && (e.status || e.statusCode || (e.response && e.response.status));
        if (st === 403 || /403|forbidden|permission/i.test(String((e && e.message) || ''))) queueDenied = true; return null; });
  // Same for the failing tasks: someone without tasks is refused once, not every
  // two minutes. api() answers a 401 with undefined instead of an error. Without
  // the Tasks screen it is not asked at all: a refusal can end up as a request for
  // access in that person's name. The navigation may still be loading, so this is
  // looked up for every request.
  const TASKS = '/api/studio/tasks';
  let failingDenied = false;
  const failingGet = () => failingDenied || !mayTasks() ? Promise.resolve(null)
    : (typeof api === 'function' ? api(TASKS + '?view=attention', { timeoutToast: false, redirect401: false }) : Promise.reject())
      .then(r => { if (r === undefined) failingDenied = true; return r; })
      .catch(e => { if (e && [401, 403, 404].includes(e.status)) failingDenied = true; return null; });
  let root = null;

  function botLabel(name){
    try { if (name && typeof _cronBotTitle === 'function') return _cronBotTitle(name); } catch (_e) { /* fall through */ }
    return name || '';
  }
  const scope = () => JSON.stringify([window.__GOV_ME__?.email, typeof S !== 'undefined' && S.activeProfile]);
  async function load(force){
    // A forced refresh follows a change: an answer that was already on its way is too old for it.
    while (state.loading) { await state.loading; if (!force) return state; }
    if (!force && state.items && state.scope === scope() && Date.now() - state.at < 20000) return state;
    state.loading = (async () => {
      const key = scope();
      const board = typeof _botWorkQuery === 'function' ? _botWorkQuery() : '';
      const [tasks, screens, mine, queue, failing] = await Promise.all([
        get('/api/kanban/waiting' + board), get('/api/bot-screen/status'),
        get('/api/governance/approvals/mine'), queueGet(), failingGet()]);
      if (key !== scope()) return;
      state.scope = key;
      state.partial = !tasks || !screens || !mine || (!failing && !failingDenied && mayTasks());
      state.failing = ((failing && failing.items) || []).filter(r => r && r.job && r.job.id).map(r => ({ ...r.job, canRepair: !!r.can_repair }));
      state.failingTotal = Math.max(state.failing.length, Number(failing && failing.total) || 0);
      state.canAct = !!(failing && failing.can_act);
      const items = [];
      ((screens && screens.screens) || []).filter(r => r && r.state === 'waiting' && r.rights && r.rights.control).forEach(r =>
        items.push({ title: botLabel(r.bot), sub: r.reason || w('wait_screen'), go: 'approvals', bot: botLabel(r.bot) }));
      ((tasks && tasks.tasks) || []).forEach(task =>
        items.push({ title: task.title || task.id, go: 'approvals', bot: botLabel(task.assignee),
          sub: [botLabel(task.assignee), w(task.status === 'blocked' ? 'wait_input' : 'wait_review')].filter(Boolean).join(' · ') }));
      state.mine = ((mine && mine.requests) || []).filter(r => String((r && r.status) || '').toLowerCase() === 'pending').length;
      state.decide = Array.isArray(queue && queue.pending) ? queue.pending.length : 0;
      if (state.decide) items.unshift({ title: w(state.decide === 1 ? 'wait_access_one' : 'wait_access_many', { n: state.decide }), sub: '', go: 'governance' });
      if (state.mine) items.push({ title: w(state.mine === 1 ? 'wait_mine_one' : 'wait_mine_many', { n: state.mine }), sub: '', go: 'approvals', mine: true });
      state.items = items; state.at = Date.now();
      return state;
    })();
    try { return await state.loading; } finally { state.loading = null; }
  }
  // What needs this person: their own pending requests are shown, but only work
  // that asks for an action from them counts.
  const waiting = () => state.items ? state.items.length - (state.mine ? 1 : 0) : 0;
  function count(){ return waiting() + state.failingTotal; }
  function approvalsCount(){ return Math.max(0, waiting() - (state.decide ? 1 : 0)); }

  function badge(panel, n){
    document.querySelectorAll('.nav-tab[data-panel="' + panel + '"]').forEach(tab => {
      let el = tab.querySelector('.sp-nav-count');
      // Never a badge of zero or less.
      if (!(n > 0)) { if (el) el.remove(); return; }
      if (!el) { el = document.createElement('span'); el.className = 'sp-nav-count'; tab.appendChild(el); }
      el.textContent = n > 99 ? '99+' : String(n);
      el.title = w(n === 1 ? 'badge_one' : 'badge_many', { n });
    });
  }
  function paintBadges(){
    if (!state.items) return;
    // All open access requests share one line in the list, so take off one, not their number.
    badge('approvals', approvalsCount());
    badge('governance', state.decide);
  }

  // Two initials on a steady colour per bot, so the same bot is recognisable at a glance.
  const TINTS = ['#0F7B4F', '#7C3AED', '#0A8FD6', '#C2410C', '#334155', '#BE185D'];
  function avatar(name){
    if (!name) return '';
    const text = String(name).trim(), hash = [...text].reduce((n, ch) => (n * 31 + ch.charCodeAt(0)) >>> 0, 7);
    return '<span class="sp-today-av" aria-hidden="true" style="background:' + TINTS[hash % TINTS.length] + '">' + H(text.slice(0, 2).toUpperCase()) + '</span>';
  }
  function waitingHtml(){
    if (!state.items) return '<p class="sp-today-note" aria-busy="true">…</p>';
    if (!state.items.length) return (state.failing.length ? '' : '<p class="sp-today-note">' + H(w('wait_none')) + '</p>') + failingHtml();
    return '<ul class="sp-today-list">' + state.items.slice(0, 4).map(it =>
      '<li>' + avatar(it.bot) + '<span class="sp-today-item"><span class="sp-today-item-title">' + H(it.title) + '</span>' +
      (it.sub ? '<span class="sp-today-item-sub">' + H(it.sub) + '</span>' : '') + '</span>' +
      '<button type="button" class="sm-btn" data-today-go="' + H(it.go) + '">' + H(w('view')) + '</button></li>').join('') + '</ul>' +
      (state.items.length > 4 ? '<button type="button" class="om-link sp-today-more" data-today-go="approvals">' + H(w('wait_all')) + '</button>' : '') + failingHtml();
  }

  // ── Tasks that keep failing ───────────────────────────────────────────────
  const FEW = 3, UNDO_MS = 10000;
  const busy = new Set();
  let showAll = false, hidden = null, hiddenTimer = 0;
  const jobBot = job => job.bot_label || botLabel(job.bot);
  const streak = n => n > 99 ? w('fail_streak_max') : w('fail_streak', { n });
  // Someone who may only read tasks can open the task and nothing else.
  function failingRow(job){
    const off = busy.has(job.id) ? ' disabled' : '';
    const act = (kind, cls, label, body) => '<button type="button" class="' + cls + '" data-today-act="' + kind + '" data-today-job="' + H(job.id) + '" title="' + H(label) + '" aria-label="' + H(label + ': ' + job.name) + '"' + off + '>' + body + '</button>';
    return '<li><span class="sp-today-item">' +
      act('openTask', 'sp-today-task', w('fail_open'), '<span class="sp-today-item-title">' + H(job.name) + '</span>') +
      '<span class="sp-today-item-sub">' + H([jobBot(job), job.streak ? streak(job.streak) : ''].filter(Boolean).join(' · ')) + '</span></span>' +
      (state.canAct ? act('hide', 'sm-btn sp-today-hide', w('fail_hide'), window.SPStudio?.icon?.('close', 15) || '×') +
        '<span class="sp-today-acts">' + (job.canRepair ? act('repair', 'sm-btn', w('fail_repair'), H(w('fail_repair'))) : '') + act('workout', 'sm-btn', w('fail_workout'), H(w('fail_workout'))) + '</span>' : '') + '</li>';
  }
  function failingHtml(){
    const rows = state.failing, rest = state.failingTotal - rows.length;
    if (!rows.length && !hidden) return '';
    return '<section class="sp-today-failing" aria-label="' + H(w('fail_title')) + '">' +
      (rows.length ? '<h4>' + H(w('fail_title')) + '<span class="sp-today-failing-n">' + state.failingTotal + '</span></h4>' +
        '<ul class="sp-today-list">' + (showAll ? rows : rows.slice(0, FEW)).map(failingRow).join('') + '</ul>' : '') +
      (rows.length > FEW ? '<button type="button" class="om-link sp-today-more" data-today-all aria-expanded="' + showAll + '">' + H(w(showAll ? 'fail_less' : 'fail_all', { n: rows.length })) + '</button>' : '') +
      (rest > 0 && (showAll || rows.length <= FEW) ? '<button type="button" class="om-link sp-today-more" data-today-go="tasks">' + H(w('fail_rest', { n: rest })) + '</button>' : '') +
      (hidden ? '<p class="sp-today-undo" role="status"><span>' + H(w('fail_hidden', { name: hidden.name })) + '</span><button type="button" class="om-link" data-today-undo>' + H(w('undo')) + '</button></p>' : '') + '</section>';
  }
  const tasksPost = body => api(TASKS, { method: 'POST', retries: 0, timeoutToast: false, body: JSON.stringify(body) });
  function actionFailed(e){
    const status = e && e.status;
    const text = status === 403 ? w('act_denied') : status >= 500 || !(e && e.message) ? w('act_failed') : e.message;
    if (typeof showToast === 'function') showToast(text, undefined, 'error');
  }
  const focusOn = sel => root && root.querySelector(sel)?.focus({ preventScroll: true });
  const actSel = (kind, id) => '[data-today-act="' + kind + '"][data-today-job="' + CSS.escape(id) + '"]';
  function setHidden(job){
    clearTimeout(hiddenTimer);
    hidden = job;
    // Someone who reached the undo button with the keyboard keeps it until they leave it.
    if (job) hiddenTimer = setTimeout(function expire(){
      if (root && root.querySelector('[data-today-undo]:focus-visible')) { hiddenTimer = setTimeout(expire, UNDO_MS); return; }
      hidden = null; paintWaiting();
    }, UNDO_MS);
  }
  async function actOnTask(b){
    const kind = b.dataset.todayAct, job = state.failing.find(row => row.id === b.dataset.todayJob);
    if (!job || busy.has(job.id)) return;
    const keyboard = b.matches(':focus-visible');
    busy.add(job.id); paintWaiting();
    let next = actSel(kind, job.id);
    try {
      if (kind === 'hide') {
        await tasksPost({ op: 'dismiss', job_id: job.id });
        setHidden(job);
        await refresh(true);
        next = '[data-today-undo]';
      } else {
        const tasks = window.SPStudioTasks;
        if (!tasks?.[kind]) throw new Error(w('act_failed'));
        await tasks[kind](job);
      }
    } catch (e) { actionFailed(e); }
    busy.delete(job.id); paintWaiting();
    if (keyboard && root.isConnected) focusOn(next);
  }
  async function undoHide(b){
    const job = hidden, keyboard = b.matches(':focus-visible');
    if (!job) return;
    b.disabled = true;
    try { await tasksPost({ op: 'restore', job_id: job.id }); }
    catch (e) { b.disabled = false; actionFailed(e); return; }
    setHidden(null);
    await refresh(true);
    if (keyboard) focusOn(actSel('openTask', job.id));
  }

  const selectorOf = el => [...el.attributes].filter(a => a.name.startsWith('data-')).map(a => '[' + a.name + '="' + CSS.escape(a.value) + '"]').join('');
  let painted = null;
  function paintWaiting(){
    if (!root) return;
    const box = root.querySelector('[data-today-waiting]'), html = waitingHtml();
    // An unchanged list stays as it is. In a changed one the same button gets the focus back.
    if (box && html !== painted) {
      const active = document.activeElement, same = box.contains(active) ? selectorOf(active) : '';
      const at = same ? [...box.querySelectorAll(same)].indexOf(active) : 0;
      box.innerHTML = html; painted = html;
      if (same) box.querySelectorAll(same)[at]?.focus({ preventScroll: true });
    }
    const n = root.querySelector('[data-today-count]'), total = state.items ? state.items.length + state.failingTotal : 0;
    if (n) { n.textContent = total ? String(total) : ''; n.hidden = !total; }
    const sub = document.querySelector('[data-today-sub]');
    if (sub && state.items) { const c = count(); sub.textContent = w(c === 0 ? 'sub_none' : c === 1 ? 'sub_one' : 'sub_many', { n: c }); sub.hidden = false; }
  }
  async function refresh(force){
    await load(force);
    paintWaiting(); paintBadges();
  }

  async function dailyBriefing(button){
    if (!allowed('chat') || !window.SPLive || button.disabled) return;
    const key = scope();
    button.disabled = true;
    try {
      const [, feed] = await Promise.all([load(true), get('/api/me/findings?surface=scouts')]);
      if (!button.isConnected || key !== scope() || !allowed('chat')) return;
      const reports = Array.isArray(feed?.findings) ? feed.findings : null;
      const notes = [];
      if (state.scope !== key || state.partial || !reports) notes.push(w('incomplete'));
      if (state.scope === key) {
        notes.push(w('wait_title'));
        for (const item of state.items) notes.push([item.title, item.sub].filter(Boolean).join(' · '));
        if (!state.partial && !state.items.length && !state.failing.length) notes.push(w('wait_none'));
        if (state.failing.length) notes.push(w(state.failingTotal > FEW ? 'fail_brief_more' : 'fail_brief', { n: state.failingTotal, names: state.failing.slice(0, FEW).map(job => job.name).join(', ') }));
      }
      if (reports) {
        notes.push(w(reports.length ? 'scouts' : 'no_scouts'));
        for (const row of reports) {
          const date = new Date(row.at * 1000).toLocaleString(lang());
          notes.push([row.bot, row.job_name, date, row.body.slice(0, 900)].filter(Boolean).join(' · '));
        }
      }
      await window.SPLive.start({mode:'today', title:w('briefing'), context:notes.join('\n'), listen:true});
    } finally { button.disabled = false; }
  }

  async function ask(text){
    text = String(text || '').trim();
    if (!text || typeof switchPanel !== 'function') return;
    await switchPanel('chat');
    // A question from the overview starts its own conversation, never a reply in an open one.
    if (typeof S !== 'undefined' && S.session && Array.isArray(S.messages) && S.messages.length && typeof newSession === 'function') await newSession(false);
    const composer = document.getElementById('msg');
    if (!composer || composer.disabled || composer.readOnly) return;
    composer.value = text;
    composer.dispatchEvent(new Event('input', { bubbles: true }));
    composer.focus();
    if (typeof send === 'function') await send();
  }

  function build(){
    const el = document.createElement('div');
    el.className = 'sp-today';
    const askHtml = allowed('chat') ? '<section class="wp-card sp-today-ask" aria-labelledby="spTodayAskTitle">' +
      '<div class="sp-surfer-question"><h3 id="spTodayAskTitle">' + H(w('ask_title')) + '</h3>' +
      '<sp-surfer id="studioSurfer"></sp-surfer></div>' +
      '<form class="sp-today-form" data-today-form><label class="sr-only" for="spTodayInput">' + H(w('ask_title')) + '</label>' +
      '<input id="spTodayInput" type="text" autocomplete="off" maxlength="4000" placeholder="' + H(w('ask_placeholder')) + '">' +
      '<button type="submit" class="sm-btn primary" aria-label="' + H(w('ask_send')) + '" title="' + H(w('ask_send')) + '">' +
      '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M22 2 11 13"/><path d="M22 2 15 22l-4-9-9-4z"/></svg></button></form>' +
      (window.SPLive ? '<button type="button" class="sm-btn" data-today-live>' + H(w('briefing') + ' · ' + w('live')) + '</button>' : '') +
      '<div class="sp-today-starters" role="group" aria-label="' + H(w('ask_hint')) + '">' + ['s1', 's2', 's3'].map(k =>
        '<button type="button" class="sp-today-starter" data-today-starter>' + H(w(k)) + '</button>').join('') + '</div></section>' : '';
    el.innerHTML = askHtml + '<section class="wp-card sp-today-waiting" aria-labelledby="spTodayWaitTitle">' +
      '<header class="wp-card-head"><h3 id="spTodayWaitTitle">' + H(w('wait_title')) + '</h3><span class="sp-nav-count sp-today-count" data-today-count hidden></span></header>' +
      '<div data-today-waiting>' + waitingHtml() + '</div></section>';
    el.classList.toggle('sp-today-single', !askHtml);
    el.addEventListener('submit', ev => {
      if (!ev.target.matches('[data-today-form]')) return;
      ev.preventDefault();
      const input = el.querySelector('#spTodayInput'), text = input.value;
      input.value = '';
      void ask(text);
    });
    el.addEventListener('click', ev => {
      const b = ev.target.closest('button');
      // After the first click of a double click another row can lie under the pointer.
      if (!b || ev.detail > 1) return;
      if (b.hasAttribute('data-today-live')) { void dailyBriefing(b); return; }
      if (b.hasAttribute('data-today-starter')) {
        const input = el.querySelector('#spTodayInput');
        el.querySelector('#studioSurfer')?.play?.();
        input.value = b.textContent; input.focus(); input.setSelectionRange(input.value.length, input.value.length);
        return;
      }
      if (b.dataset.todayAct) { void actOnTask(b); return; }
      if (b.hasAttribute('data-today-undo')) { void undoHide(b); return; }
      if (b.hasAttribute('data-today-all')) { showAll = !showAll; paintWaiting(); return; }
      if (b.dataset.todayGo && typeof switchPanel === 'function') {
        const panel = b.dataset.todayGo;
        void switchPanel((panel === 'tasks' ? mayTasks() : allowed(panel)) ? panel : 'approvals');
      }
    });
    return el;
  }
  // The overview repaints while its lists arrive. The same node moves into every
  // repaint, so a half-typed question and the caret survive.
  function mount(slot){
    if (!slot) return;
    if (!root || root.dataset.lang !== lang()) { root = build(); root.dataset.lang = lang(); painted = null; }
    const input = root.querySelector('#spTodayInput');
    const focused = input && document.activeElement === input ? [input.selectionStart, input.selectionEnd] : null;
    slot.replaceChildren(root);
    if (focused) { input.focus({ preventScroll: true }); input.setSelectionRange(focused[0], focused[1]); }
    paintWaiting();
    void refresh(false);
  }

  window.SPToday = { mount, refresh, count, approvalsCount };
  // Badges stay current without opening the overview: on load, when the tab
  // becomes visible again and after every panel switch that may have changed them.
  function tick(){ if (!document.hidden) void refresh(false); }
  if (document.readyState === 'complete') setTimeout(tick, 2500); else window.addEventListener('load', () => setTimeout(tick, 2500));
  document.addEventListener('visibilitychange', tick);
  setInterval(tick, 120000);
})();
