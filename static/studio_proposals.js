/* Proposals on the backlog: ideas found in this person's own work.

   Only this person sees them. "Bewaren" moves one to the shared backlog for the
   audience they picked; "Niet nodig" takes it away. The backlog repaints often,
   so what is known stays in this module: html() paints it at once and mount()
   asks the server again only when the answer is older than a minute, or every
   few seconds while a search is running. What a search finds while the block is
   on the screen waits behind one line, so the backlog below it stays in place. */
(function(){
  'use strict';
  const NL = {
    title: 'Voorstellen voor jou',
    from: 'Gevonden in je gesprekken, je Scouts en het werk dat je zelf hebt opgegeven. Alleen jij ziet ze, totdat je er één bewaart.',
    keep_for: 'Bewaren voor', everyone: 'Hele organisatie', choose: 'Kies wie dit mag zien',
    sees_none: 'Wat je bewaart, komt in de backlog. Kies eerst wie het dan mag zien.',
    sees_team: 'Wat je bewaart, komt in de backlog. Iedereen in {team}, de afdelingsleiding en beheerders kunnen het dan zien.',
    sees_org: 'Wat je bewaart, komt in de backlog. De hele organisatie kan het dan zien.',
    pain: 'Nu', why: 'Waarom', goal: 'Doel', impact: 'Impact', effort: 'Moeite', keep: 'Bewaren', drop: 'Niet nodig',
    kept: 'Bewaard in de backlog', dropped: '{title} is weggehaald.', undo: 'Ongedaan maken', stale: 'Dit voorstel is er niet meer.',
    src_chats: 'Uit {n} van je gesprekken', src_chat: 'Uit je gesprekken', src_scout: 'Uit de Scout van {name}', src_scouts: 'Uit je Scouts', src_intake: 'Uit je eigen werk',
    all: 'Toon alle {n}', less: 'Toon minder',
    running: 'We zoeken ideeën in je werk van de laatste 30 dagen.',
    ready_one: '1 nieuw voorstel staat klaar.', ready_many: '{n} nieuwe voorstellen staan klaar.', show: 'Tonen',
    failed: 'Het zoeken naar ideeën is niet gelukt.', retry: 'Opnieuw zoeken',
    nothing: 'We vonden nu geen nieuwe ideeën in je werk.',
    search: 'Zoek ideeën', search_hint: 'We zoeken in je eigen werk. Alleen jij ziet wat we vinden.',
    act_failed: 'Dat lukte niet. Probeer het later opnieuw.', act_denied: 'Je mag dit niet doen. Vraag je beheerder om toegang.'
  };
  const EN = {
    title: 'Proposals for you',
    from: 'Found in your chats, your Scouts and the work you told us about. Only you see them, until you keep one.',
    keep_for: 'Keep for', everyone: 'Whole organisation', choose: 'Choose who may see this',
    sees_none: 'What you keep goes to the backlog. First choose who may then see it.',
    sees_team: 'What you keep goes to the backlog. Everyone in {team}, the department managers and administrators can then see it.',
    sees_org: 'What you keep goes to the backlog. The whole organisation can then see it.',
    pain: 'Now', why: 'Why', goal: 'Goal', impact: 'Impact', effort: 'Effort', keep: 'Keep', drop: 'Not needed',
    kept: 'Saved to the backlog', dropped: '{title} was taken away.', undo: 'Undo', stale: 'This proposal is no longer there.',
    src_chats: 'From {n} of your chats', src_chat: 'From your chats', src_scout: 'From the Scout of {name}', src_scouts: 'From your Scouts', src_intake: 'From your own work',
    all: 'Show all {n}', less: 'Show less',
    running: 'We are looking for ideas in your work of the last 30 days.',
    ready_one: '1 new proposal is ready.', ready_many: '{n} new proposals are ready.', show: 'Show',
    failed: 'The search for ideas did not work.', retry: 'Search again',
    nothing: 'We found no new ideas in your work right now.',
    search: 'Find ideas', search_hint: 'We look in your own work. Only you see what we find.',
    act_failed: 'That did not work. Try again later.', act_denied: 'You may not do this. Ask your admin for access.'
  };
  const lang = () => ((document.documentElement.lang || 'nl').toLowerCase().startsWith('en') ? 'en' : 'nl');
  const w = (k, vars) => Object.entries(vars || {}).reduce((s, [key, v]) => s.replace('{' + key + '}', () => String(v)), (lang() === 'en' ? EN : NL)[k] || NL[k] || k);
  const H = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const toast = (m, type) => { if (typeof showToast === 'function') showToast(m, undefined, type); };
  const ic = (key, size) => window.SPStudio?.icon?.(key, size) || '';
  const TASKS = '/api/studio/tasks';
  const post = body => api(TASKS, { method: 'POST', retries: 0, timeoutToast: false, body: JSON.stringify(body) });
  const FRESH_MS = 60000, POLL_MS = 5000, UNDO_MS = 10000, FEW = 4;

  // el: the block on the screen now. html: what was last painted in it. next: a newer answer that waits to be shown.
  const P = { el: null, html: '', data: null, next: null, at: 0, loading: false, turn: 0, denied: false, asked: false, all: false,
    team: null, teams: [], reload: null, busy: new Set(), gone: new Set(), undo: null, undoTimer: 0, timer: 0 };

  // '' is the whole organisation, null is nobody chosen yet.
  const team = () => P.team ?? (P.data.team || null);
  const visible = () => P.data.items.filter(it => !P.gone.has(it.id));
  const fresh = data => data.items.filter(it => !P.gone.has(it.id) && !P.data.items.some(old => old.id === it.id));

  // ── What the block shows ──────────────────────────────────────────────────
  function source(it){
    if (it.source === 'scout') return it.evidence_label ? w('src_scout', { name: it.evidence_label }) : w('src_scouts');
    if (it.source === 'chats') return it.evidence_count > 0 ? w('src_chats', { n: it.evidence_count }) : w('src_chat');
    return w('src_intake');
  }
  function row(it){
    const busy = P.busy.has(it.id);
    const button = (key, icon, off) => `<button type="button" class="sm-btn" data-stp-${key} aria-label="${H(w(key))}: ${H(it.title)}"${off ? ' disabled' : ''}>${icon ? ic(icon, 15) : ''}${H(w(key))}</button>`;
    return `<li class="om-row stp-row" data-stp-id="${H(it.id)}"><div class="om-row-main"><div class="om-row-title">${H(it.title)}</div>
      ${['pain', 'why', 'goal'].filter(key => it[key]).map(key => `<div class="stp-why"><b>${H(w(key))}:</b> ${H(it[key])}</div>`).join('')}
      <div class="om-chips"><span class="om-chip">${H(w('impact'))} ${H(it.impact)} · ${H(w('effort'))} ${H(it.effort)}</span><span class="stp-source">${H(source(it))}</span></div></div>
      <div class="om-row-actions">${button('keep', 'check', busy || team() === null)}${button('drop', '', busy)}</div></li>`;
  }
  function audience(){
    const key = team(), known = P.teams.find(t => t.key === key);
    // A default team that is not in the list stays visible: falling back to the first option would widen the audience.
    const options = [...(key === null ? [{ key, name: w('choose') }] : []), { key: '', name: w('everyone') }, ...P.teams, ...(key && !known ? [{ key, name: key }] : [])];
    return `<div class="stp-audience"><label>${H(w('keep_for'))} <select class="om-select" data-stp-team>${options.map(t => `<option value="${H(t.key)}"${t.key === key ? ' selected' : ''}>${H(t.name)}</option>`).join('')}</select></label>
      <p>${H(key ? w('sees_team', { team: known ? known.name : key }) : w(key === null ? 'sees_none' : 'sees_org'))}</p></div>`;
  }
  const retry = () => `<button type="button" class="om-link" data-stp-search>${H(w('retry'))}</button>`;
  function stateLine(rows){
    const state = P.data.state, n = P.next ? fresh(P.next).length : 0;
    if (n) return `<p class="stp-line" role="status"><span>${H(w(n === 1 ? 'ready_one' : 'ready_many', { n }))}</span> <button type="button" class="om-link" data-stp-show>${H(w('show'))}</button></p>`;
    if (state === 'running') return `<p class="stp-line" role="status"><span class="om-dot new st-pulse" aria-hidden="true"></span><span>${H(w('running'))}</span></p>`;
    if (state === 'failed') return `<p class="stp-line" role="status">${H(w('failed'))} ${retry()}</p>`;
    // Someone who pressed the button gets an answer, also when there is nothing to show.
    if (state === 'done' && P.asked && !rows && !P.gone.size) return `<p class="stp-line" role="status">${H(w('nothing'))}</p>`;
    return '';
  }
  function inner(){
    if (!P.data || P.denied) return '';
    const items = visible(), rows = (P.all ? items : items.slice(0, FEW)).map(row);
    if (P.undo) rows.splice(Math.min(P.undo.at, rows.length), 0, `<li class="om-row stp-undo"><span role="status">${H(w('dropped', { title: P.undo.item.title }))}</span><button type="button" class="om-link" data-stp-undo${P.busy.has(P.undo.item.id) ? ' disabled' : ''}>${H(w('undo'))}</button></li>`);
    const line = stateLine(rows.length);
    if (rows.length) return `<div class="om-card stp-card"><header class="stp-head"><div><h3>${H(w('title'))}</h3><p>${H(w('from'))}</p></div>${audience()}</header>${line}<ul class="stp-list">${rows.join('')}</ul>${items.length > FEW ? `<button type="button" class="om-link stp-more" data-stp-all aria-expanded="${P.all}">${H(w(P.all ? 'less' : 'all', { n: items.length }))}</button>` : ''}</div>`;
    if (P.data.state === 'idle') return `<p class="stp-line"><button type="button" class="sm-btn" data-stp-search>${ic('search', 15)}${H(w('search'))}</button> ${H(w('search_hint'))}</p>`;
    return line;
  }
  function showNext(){ if (P.next) { P.data = P.next; P.next = null; } }
  function html(){
    if (P.denied) return '';
    showNext();
    P.html = inner();
    return `<section class="stp" data-stp-block aria-label="${H(w('title'))}"${P.html ? '' : ' hidden'}>${P.html}</section>`;
  }
  // The same button or list after a repaint: its own attributes, in the row it stands in.
  function selectorOf(el){
    const id = el.closest('[data-stp-id]')?.dataset.stpId;
    return (id ? `[data-stp-id="${CSS.escape(id)}"] ` : '') + [...el.attributes].filter(a => a.name.startsWith('data-stp-')).map(a => `[${a.name}]`).join('');
  }
  function paint(){
    if (!P.el) return;
    const next = inner();
    // The same content stays in place, so a poll never closes an open list.
    if (next === P.html) return;
    const active = document.activeElement, same = P.el.contains(active) ? selectorOf(active) : '';
    P.html = next; P.el.innerHTML = next; P.el.hidden = !next;
    if (same) P.el.querySelector(same)?.focus({ preventScroll: true });
  }

  // ── Reading and searching ─────────────────────────────────────────────────
  // The server keeps every refusal as a request for access, so nothing is asked for someone without the task screen.
  async function mayAsk(){
    const shell = window.SynthPulseWorkspace, until = Date.now() + 15000;
    while (shell && window.__GOV_ME__ === undefined && Date.now() < until) await new Promise(done => setTimeout(done, 150));
    return !shell || shell.permitted('tasks');
  }
  async function load(direct){
    if (P.loading || P.denied) return;
    const turn = P.turn, asked = lang();
    P.loading = true; P.at = Date.now();
    try {
      if (!await mayAsk()) {      // rights can still come, so the next visit looks again
        P.data = P.next = null; P.at = 0; P.loading = false; paint();
        return;
      }
      const got = await api(TASKS + '?view=proposals&lang=' + asked, { timeoutToast: false, redirect401: false });
      if (got === undefined) P.denied = true;      // api() answers a 401 with undefined
      else if (turn === P.turn) {
        const data = { items: (Array.isArray(got?.items) ? got.items : []).filter(it => it?.id), state: got?.state || '', team: got?.team || '', lang: asked };
        if (direct || P.asked || !P.data || !fresh(data).length) { P.data = data; P.next = null; }
        else { P.next = data; P.data.state = data.state; }
      }
    } catch (e) { if ([401, 403, 404].includes(e?.status)) P.denied = true; }
    P.loading = false;
    paint(); poll();
  }
  function poll(){
    if (P.timer || P.denied || P.data?.state !== 'running' || !P.el?.isConnected) return;
    P.timer = setTimeout(() => {
      P.timer = 0;
      if (!P.el?.isConnected) return;
      if (document.hidden || !P.el.getClientRects().length) poll(); else void load();
    }, POLL_MS);
  }
  async function search(){
    const before = P.data.state;
    P.turn++; P.asked = true; P.data.state = 'running'; paint();
    try { const got = await post({ op: 'propose', lang: lang() }); P.data.state = got?.state || 'running'; }
    catch (e) { P.data.state = before; actionFailed(e); }
    if (P.data.state === 'running') poll(); else if (P.data.state !== before) await load();
    paint();
  }

  // ── Keep, drop, undo ──────────────────────────────────────────────────────
  function actionFailed(e){
    const status = e?.status;
    toast(status === 403 ? w('act_denied') : status >= 500 || !e?.message ? w('act_failed') : e.message, 'error');
  }
  // Gives 'done', 'gone' when the server no longer offers this idea, or '' when it did not work.
  async function act(id, body){
    P.busy.add(id); paint();
    try { await post(body); return 'done'; }
    catch (e) {
      if (e?.status !== 404) { actionFailed(e); return ''; }
      toast(w('stale'), 'info'); return 'gone';
    }
    finally { P.busy.delete(id); paint(); }
  }
  async function keep(id){
    const { pain, why, goal, impact, effort } = P.data.items.find(it => it.id === id);
    const how = await act(id, { op: 'keep', id, team: team(), seen: { pain, why, goal, impact, effort } });
    if (!how) return;
    P.gone.add(id); paint();
    if (how === 'done') toast(w('kept'), 'success');
    await P.reload?.();
  }
  function setUndo(undo){
    clearTimeout(P.undoTimer);
    P.undo = undo;
    // Someone who reached the undo button with the keyboard keeps it until they leave it.
    if (undo) P.undoTimer = setTimeout(function expire(){
      if (P.el?.querySelector('[data-stp-undo]:focus-visible')) { P.undoTimer = setTimeout(expire, UNDO_MS); return; }
      P.undo = null; paint();
    }, UNDO_MS);
  }
  async function drop(id){
    const at = visible().findIndex(it => it.id === id), item = visible()[at];
    const how = item && await act(id, { op: 'drop', id });
    if (!how) return;
    P.gone.add(id); if (how === 'done') setUndo({ item, at });
    paint();
  }
  async function undrop(){
    const { item, at } = P.undo;
    if (await act(item.id, { op: 'undrop', id: item.id }) !== 'done') return;
    P.gone.delete(item.id);
    for (const data of [P.data, P.next]) if (data && !data.items.some(it => it.id === item.id)) data.items.splice(at, 0, item);
    setUndo(null); paint();
  }

  document.addEventListener('change', ev => {
    if (!ev.target.matches?.('[data-stp-team]') || !P.el?.contains(ev.target)) return;
    P.team = ev.target.value; paint();
  });
  document.addEventListener('click', async ev => {
    const b = ev.target.closest?.('button');
    // After the first click of a double click another idea can lie under the pointer.
    if (!b || !P.el?.contains(b) || ev.detail > 1) return;
    const id = b.closest('[data-stp-id]')?.dataset.stpId, keyboard = b.matches(':focus-visible');
    let next = '';
    if (b.hasAttribute('data-stp-keep')) { await keep(id); next = '[data-stp-keep]'; }
    else if (b.hasAttribute('data-stp-drop')) { await drop(id); next = P.gone.has(id) ? '[data-stp-undo]' : `[data-stp-id="${CSS.escape(id)}"] [data-stp-drop]`; }
    else if (b.hasAttribute('data-stp-undo') && P.undo) { const back = P.undo.item.id; await undrop(); next = P.undo ? '[data-stp-undo]' : `[data-stp-id="${CSS.escape(back)}"] [data-stp-drop]`; }
    else if (b.hasAttribute('data-stp-all')) { P.all = !P.all; paint(); }
    else if (b.hasAttribute('data-stp-show')) { showNext(); paint(); next = '[data-stp-id] button:enabled'; }
    else if (b.hasAttribute('data-stp-search')) await search();
    // The pressed button was repainted: give a keyboard user the next sensible one.
    if (keyboard && next) P.el?.querySelector(next)?.focus({ preventScroll: true });
  });

  function mount(root, o){
    const el = root?.querySelector('[data-stp-block]') || null, arrived = el !== P.el;
    P.el = el;
    P.teams = o?.teams || []; P.reload = o?.reload || null;
    if (!P.el) return;
    paint();
    if (!P.at || P.data && P.data.lang !== lang() || Date.now() - P.at > FRESH_MS) void load(arrived); else poll();
  }
  window.SPStudioProposals = { html, mount };
})();
