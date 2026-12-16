/* Admin-only views: the colleague view (Collega's) and presentation mode.

   Colleague view: admins see only their own chats in the main list. Here they
   switch colleagues on (all off by default, remembered per admin) and those
   colleagues' chats load with ?colleague= into a separate list below the main
   list, each row labelled with the person's name. Opening one shows a
   read-only banner and disables the composer; the server audits every look
   and refuses writes.

   Presentation mode (admins): one click in the titlebar, remembered in
   localStorage, and switched on automatically while the browser captures the
   screen (getDisplayMedia). While on, the body has the class
   'presentation-mode' and window.SynthPulsePresentation.active is true.
   Hidden while on:
   - the Collega's view and the colleague read-only banner,
   - every element marked [data-admin-only],
   - admin-only navigation: Governance, Insights, MSP, Logs, Files, Todos and
     Kanban entries ([data-panel=...]),
   - the workspace role badge (#workspaceRoleBadge).
   Requests: ?colleague= and ?all_people= are stripped from every /api/ call,
   so no colleague items reach skill, prompt, task or chat lists.
   A small 'Presentatiemodus' chip shows while it is on; clicking it turns the
   mode off (also after an automatic switch-on).
   Cosmetic only: the server enforces access on every request. */
(function (root) {
  'use strict';

  const PRESENTATION_KEY = 'synthpulse-presentation-mode';
  const COLLEAGUE_KEY_PREFIX = 'synthpulse-colleague-view:';
  const REFRESH_MS = 60000;

  function tx(key, fallback, arg) {
    try {
      if (typeof t === 'function') {
        const value = arguments.length > 2 ? t(key, arg) : t(key);
        if (value && value !== key) return value;
      }
    } catch (_) { /* i18n not ready */ }
    return typeof fallback === 'function' ? fallback(arg) : fallback;
  }
  function readStorage(key) {
    try { return localStorage.getItem(key); } catch (_) { return null; }
  }
  function writeStorage(key, value) {
    try {
      if (value === null) localStorage.removeItem(key);
      else localStorage.setItem(key, value);
    } catch (_) { /* storage unavailable */ }
  }
  function me() { return root.__GOV_ME__ || null; }
  // S and _currentPanel are top-level bindings of other classic scripts.
  function appState() { try { return typeof S !== 'undefined' ? S : null; } catch (_) { return null; } }
  function currentPanel() { try { return typeof _currentPanel !== 'undefined' ? _currentPanel : null; } catch (_) { return null; } }
  function myEmail() { return String((me() || {}).email || '').trim().toLowerCase(); }

  // Same rule as api.ownership.identity_is_admin (served as is_admin by
  // /api/governance/me); the permission fallback covers an older server.
  function isAdmin(who) {
    who = who || me();
    if (!who) return false;
    if (typeof who.is_admin === 'boolean') return who.is_admin;
    if (who.is_bootstrap_admin) return true;
    const perms = Array.isArray(who.permissions) ? who.permissions : [];
    if (perms.includes('*') || perms.includes('governance:write')) return true;
    const roles = Array.isArray(who.roles) ? who.roles : [];
    return roles.includes('owner') || roles.includes('admin');
  }
  // The colleague view needs a real signed-in admin; a single-user install
  // without sign-in already sees everything.
  function canUseColleagueView() {
    const who = me();
    return isAdmin(who) && !!myEmail() && String(who.method || '') !== 'auth_disabled';
  }

  // ── Presentation mode ──────────────────────────────────────────────────
  const presentation = {
    active: false,
    manual: readStorage(PRESENTATION_KEY) === '1',
    captures: 0,
  };

  function presentationActive() { return presentation.manual || presentation.captures > 0; }

  function applyPresentation() {
    const active = presentationActive();
    const changed = active !== presentation.active;
    presentation.active = active;
    root.SynthPulsePresentation.active = active;
    if (document.body) document.body.classList.toggle('presentation-mode', active);
    const chip = document.getElementById('presentationModeChip');
    if (chip) chip.hidden = !active;
    const toggle = document.getElementById('btnPresentationMode');
    if (toggle) {
      toggle.setAttribute('aria-pressed', active ? 'true' : 'false');
      toggle.classList.toggle('active', active);
    }
    try { root.dispatchEvent(new CustomEvent('synthpulse:presentation', { detail: { active } })); } catch (_) {}
    syncColleagueView();
    if (changed) refreshListsForPresentation();
  }

  // Lists already loaded (skills, saved prompts, Studio prompts, slash
  // command skills) were fetched with the other view; fetch them again so the
  // screen matches the mode right away, not only after a reload.
  function refreshListsForPresentation() {
    try { _skillsData = null; } catch (_) { /* panels.js not loaded */ }
    try { _cronSkillsCache = null; } catch (_) {}
    try { if (typeof root.invalidateSlashSkillCaches === 'function') root.invalidateSlashSkillCaches(); } catch (_) {}
    try { if (root.SPSavedPrompts && typeof root.SPSavedPrompts.invalidate === 'function') root.SPSavedPrompts.invalidate(); } catch (_) {}
    const popup = document.getElementById('savedPromptsPopup');
    if (popup && popup.style.display !== 'none' && typeof root.toggleSavedPromptsPopup === 'function') {
      popup.style.display = 'none';
      void root.toggleSavedPromptsPopup();
    }
    const panel = currentPanel();
    if (panel === 'skills' && typeof root.loadSkills === 'function') {
      void Promise.resolve(root.loadSkills()).then(() => {
        let detail = null;
        try { detail = typeof _currentSkillDetail !== 'undefined' ? _currentSkillDetail : null; } catch (_) {}
        let rows = [];
        try { rows = Array.isArray(_skillsData) ? _skillsData : []; } catch (_) {}
        // An open skill that this view may not list goes back to the library.
        if (detail && !rows.some(r => r && r.name === detail.name) && typeof root.showSkillLibrary === 'function') root.showSkillLibrary();
      }).catch(() => {});
    }
    if (panel === 'studio' && document.querySelector('#panelStudio [data-pr-tab]') && root.SPStudio && typeof root.SPStudio.setTab === 'function') {
      root.SPStudio.setTab('prompts');
    }
  }

  function setPresentation(on) {
    presentation.manual = !!on;
    if (!on) presentation.captures = 0;  // turning off also ends the automatic switch-on
    writeStorage(PRESENTATION_KEY, on ? '1' : null);
    applyPresentation();
  }

  root.SynthPulsePresentation = {
    active: presentationActive(),
    set: setPresentation,
    toggle: () => setPresentation(!presentationActive()),
    isAdmin,
  };

  // Strip colleague parameters from API calls while presenting, whichever
  // module builds the URL (chats, prompts, skills, tasks).
  function stripColleagueParams(input) {
    if (!presentationActive()) return input;
    try {
      const raw = typeof input === 'string' ? input : (input && input.url);
      if (!raw || raw.indexOf('api/') === -1) return input;
      const url = new URL(raw, document.baseURI || location.href);
      const lists = /\/api\/(skills|prompts)$/.test(url.pathname);
      if (!lists && !/[?&](colleague|all_people)=/.test(raw)) return input;
      url.searchParams.delete('colleague');
      url.searchParams.delete('all_people');
      // Skill and prompt lists: the server answers as for a business partner,
      // so admin-only skills and the admin review queues stay off screen.
      if (lists) url.searchParams.set('presentation', '1');
      if (typeof input === 'string') return url.toString();
      return new Request(url.toString(), input);
    } catch (_) { return input; }
  }
  if (typeof root.fetch === 'function' && !root.fetch.__synthpulsePresentation) {
    const originalFetch = root.fetch;
    const wrapped = function (input, init) { return originalFetch.call(this, stripColleagueParams(input), init); };
    wrapped.__synthpulsePresentation = true;
    root.fetch = wrapped;
  }

  // Best effort: presentation mode follows an active screen capture.
  try {
    const media = root.navigator && root.navigator.mediaDevices;
    if (media && typeof media.getDisplayMedia === 'function' && !media.getDisplayMedia.__synthpulsePresentation) {
      const originalCapture = media.getDisplayMedia.bind(media);
      const capture = async function (...args) {
        const stream = await originalCapture(...args);
        if (isAdmin()) {
          presentation.captures += 1;
          applyPresentation();
          let ended = false;
          const end = () => {
            if (ended) return;
            if (stream.getTracks().some(track => track.readyState !== 'ended')) return;
            ended = true;
            presentation.captures = Math.max(0, presentation.captures - 1);
            applyPresentation();
          };
          stream.getTracks().forEach(track => track.addEventListener('ended', end));
          if (typeof stream.addEventListener === 'function') stream.addEventListener('inactive', end);
        }
        return stream;
      };
      capture.__synthpulsePresentation = true;
      media.getDisplayMedia = capture;
    }
  } catch (_) { /* capture detection unavailable */ }

  function ensurePresentationControls() {
    if (!isAdmin()) return;
    if (!document.getElementById('btnPresentationMode')) {
      const anchor = document.getElementById('btnTitlebarNewChat');
      if (anchor && anchor.parentNode) {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.id = 'btnPresentationMode';
        btn.className = 'app-titlebar-presentation has-tooltip has-tooltip--bottom';
        const label = tx('presentation_mode_toggle', 'Presentation mode: hide colleague chats and admin items while you share your screen');
        btn.setAttribute('aria-label', label);
        btn.setAttribute('data-tooltip', label);
        btn.setAttribute('data-i18n-title', 'presentation_mode_toggle');
        btn.setAttribute('data-i18n-aria-label', 'presentation_mode_toggle');
        btn.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" width="16" height="16"><rect x="2" y="3" width="20" height="14" rx="2"/><path d="M8 21h8M12 17v4"/></svg>';
        btn.onclick = () => root.SynthPulsePresentation.toggle();
        anchor.parentNode.insertBefore(btn, anchor);
      }
    }
    if (!document.getElementById('presentationModeChip')) {
      const chip = document.createElement('button');
      chip.type = 'button';
      chip.id = 'presentationModeChip';
      chip.className = 'presentation-mode-chip';
      chip.hidden = true;
      chip.textContent = tx('presentation_mode', 'Presentation mode');
      chip.title = tx('presentation_mode_chip_title', 'Presentation mode is on. Colleague chats and admin items are hidden. Click to turn it off.');
      // The locale can switch after boot (server language setting): let
      // applyLocaleToDOM relabel the chip.
      chip.setAttribute('data-i18n', 'presentation_mode');
      chip.setAttribute('data-i18n-title', 'presentation_mode_chip_title');
      chip.onclick = () => setPresentation(false);
      document.body.appendChild(chip);
    }
    applyPresentation();
  }

  // ── Colleague view ─────────────────────────────────────────────────────
  const colleague = { people: [], rows: [], loading: false, error: false, timer: null, open: true };

  function colleagueKey() { return COLLEAGUE_KEY_PREFIX + myEmail(); }
  function selectedColleagues() {
    try {
      const raw = JSON.parse(readStorage(colleagueKey()) || '[]');
      return Array.isArray(raw) ? raw.map(e => String(e || '').trim().toLowerCase()).filter(Boolean) : [];
    } catch (_) { return []; }
  }
  function saveSelected(list) { writeStorage(colleagueKey(), list.length ? JSON.stringify(list) : null); }
  function personName(email) {
    const p = colleague.people.find(x => String(x.email || '').toLowerCase() === email);
    return (p && (p.display_name || p.email)) || email;
  }

  function section() { return document.getElementById('colleagueChats'); }

  function ensureSection() {
    let el = section();
    if (el) return el;
    const list = document.getElementById('sessionList');
    if (!list || !list.parentNode) return null;
    el = document.createElement('section');
    el.id = 'colleagueChats';
    el.className = 'colleague-view';
    el.setAttribute('data-admin-only', '');
    el.hidden = true;
    list.parentNode.insertBefore(el, list.nextSibling);
    return el;
  }

  function render() {
    const el = ensureSection();
    if (!el) return;
    const visible = canUseColleagueView() && !presentationActive();
    el.hidden = !visible;
    if (!visible) { el.replaceChildren(); return; }
    const selected = selectedColleagues();
    el.replaceChildren();

    const head = document.createElement('button');
    head.type = 'button';
    head.className = 'colleague-view-head';
    head.setAttribute('aria-expanded', colleague.open ? 'true' : 'false');
    head.textContent = tx('colleague_view_title', "Colleagues") +
      (selected.length ? ' (' + tx('colleague_view_on_count', n => n + ' on', selected.length) + ')' : '');
    head.onclick = () => { colleague.open = !colleague.open; render(); };
    el.appendChild(head);
    if (!colleague.open) return;

    const hint = document.createElement('p');
    hint.className = 'colleague-view-hint';
    hint.textContent = tx('colleague_view_hint', 'Switch on a colleague to see their conversations here. Every look is logged.');
    el.appendChild(hint);

    const people = document.createElement('div');
    people.className = 'colleague-view-people';
    for (const person of colleague.people) {
      const email = String(person.email || '').toLowerCase();
      const label = document.createElement('label');
      label.className = 'colleague-view-person';
      const box = document.createElement('input');
      box.type = 'checkbox';
      box.checked = selected.includes(email);
      box.onchange = () => {
        const next = selectedColleagues().filter(e => e !== email);
        if (box.checked) next.push(email);
        saveSelected(next);
        void refreshRows();
      };
      const name = document.createElement('span');
      name.textContent = person.display_name || email;
      label.append(box, name);
      people.appendChild(label);
    }
    el.appendChild(people);

    if (!selected.length) return;
    const list = document.createElement('div');
    list.className = 'colleague-view-list';
    list.setAttribute('role', 'list');
    if (colleague.error) {
      const note = document.createElement('p');
      note.className = 'colleague-view-hint';
      note.textContent = tx('colleague_view_failed', 'Colleague conversations could not be loaded.');
      list.appendChild(note);
    } else if (!colleague.rows.length && !colleague.loading) {
      const note = document.createElement('p');
      note.className = 'colleague-view-hint';
      note.textContent = tx('colleague_view_empty', 'No conversations for the colleagues you switched on.');
      list.appendChild(note);
    }
    const state = appState();
    const activeSid = state && state.session && state.session.session_id;
    for (const row of colleague.rows) {
      const item = document.createElement('button');
      item.type = 'button';
      item.className = 'colleague-chat-row' + (row.session_id === activeSid ? ' active' : '');
      item.setAttribute('role', 'listitem');
      item.dataset.sessionId = row.session_id;
      const who = document.createElement('span');
      who.className = 'colleague-chat-person';
      who.textContent = personName(String(row.colleague_email || row.owner_email || '').toLowerCase());
      const title = document.createElement('span');
      title.className = 'colleague-chat-title';
      title.textContent = row.display_title || row.title || row.session_id;
      item.append(who, title);
      item.onclick = () => openColleagueChat(row.session_id);
      list.appendChild(item);
    }
    el.appendChild(list);
  }

  async function openColleagueChat(sid) {
    if (typeof root.switchPanel === 'function' && currentPanel() !== 'chat') {
      try { await root.switchPanel('chat'); } catch (_) {}
    }
    if (typeof root.loadSession === 'function') await root.loadSession(sid);
    syncReadOnly();
    render();
  }

  async function loadPeople() {
    if (colleague.people.length) return;
    try {
      const data = await root.api('/api/people', { timeoutToast: false });
      const mine = myEmail();
      colleague.people = (Array.isArray(data && data.people) ? data.people : [])
        .filter(p => p && p.email && String(p.email).toLowerCase() !== mine && !String(p.email).startsWith('bot:'));
    } catch (_) { colleague.people = []; }
  }

  async function refreshRows() {
    if (!canUseColleagueView() || presentationActive()) { colleague.rows = []; render(); return; }
    const selected = selectedColleagues();
    if (!selected.length) { colleague.rows = []; colleague.error = false; render(); return; }
    colleague.loading = true;
    render();
    try {
      const qs = new URLSearchParams({ exclude_hidden: '1', colleague: selected.join(',') });
      const data = await root.api('/api/sessions?' + qs.toString(), { timeoutToast: false });
      const rows = (data && Array.isArray(data.sessions) ? data.sessions : []).filter(r => r && r.colleague_view && !r.archived);
      const seen = new Set();
      colleague.rows = rows.filter(r => !seen.has(r.session_id) && seen.add(r.session_id))
        .sort((a, b) => Number(b.last_message_at || b.updated_at || 0) - Number(a.last_message_at || a.updated_at || 0));
      colleague.error = false;
    } catch (_) {
      colleague.rows = [];
      colleague.error = true;
    } finally {
      colleague.loading = false;
      render();
    }
  }

  function syncColleagueView() {
    if (!section() && !canUseColleagueView()) { syncReadOnly(); return; }
    render();
    syncReadOnly();
  }

  // ── Read-only banner for a colleague's chat ─────────────────────────────
  let readOnlyFor = null;
  let leaving = false;
  function leaveColleagueChat() {
    if (leaving) return;
    leaving = true;
    readOnlyFor = undefined;  // forces the next sync to lift the read-only state
    const btn = document.getElementById('btnNewChat');
    Promise.resolve(btn ? btn.onclick ? btn.onclick() : btn.click() : null)
      .catch(() => {})
      .finally(() => { leaving = false; readOnlyFor = undefined; syncReadOnly(); });
  }
  function syncReadOnly() {
    const state = appState();
    const session = state && state.session;
    const owner = session && session.colleague_owner_email ? String(session.colleague_owner_email).toLowerCase() : null;
    if (owner && presentationActive()) {
      // Never leave a colleague's conversation on a shared screen: the banner
      // is hidden while presenting, so it would look like your own chat.
      leaveColleagueChat();
      return;
    }
    const key = owner ? owner + '|' + session.session_id : null;
    if (key === readOnlyFor) return;
    readOnlyFor = key;
    const wrap = document.getElementById('composerWrap');
    let banner = document.getElementById('colleagueReadOnlyBanner');
    const msg = document.getElementById('msg');
    const send = document.getElementById('btnSend');
    if (!owner) {
      if (banner) banner.remove();
      if (msg && msg.dataset.colleagueReadOnly) { msg.disabled = false; delete msg.dataset.colleagueReadOnly; }
      if (send && send.dataset.colleagueReadOnly) { send.disabled = false; delete send.dataset.colleagueReadOnly; }
      return;
    }
    if (!banner && wrap) {
      banner = document.createElement('div');
      banner.id = 'colleagueReadOnlyBanner';
      banner.className = 'colleague-read-only-banner';
      banner.setAttribute('role', 'status');
      wrap.insertBefore(banner, wrap.firstChild);
    }
    if (banner) banner.textContent = tx('colleague_chat_read_only_banner', n => 'You are viewing the conversation of ' + n + '. Read only.', personName(owner));
    if (msg) { msg.disabled = true; msg.dataset.colleagueReadOnly = '1'; }
    if (send) { send.disabled = true; send.dataset.colleagueReadOnly = '1'; }
  }

  // ── Boot ────────────────────────────────────────────────────────────────
  async function start() {
    const until = Date.now() + 20000;
    while (root.__GOV_ME__ === undefined && Date.now() < until) await new Promise(r => setTimeout(r, 200));
    try { if (root.i18nReady) await root.i18nReady; } catch (_) {}
    ensurePresentationControls();
    if (canUseColleagueView()) {
      await loadPeople();
      render();
      await refreshRows();
      colleague.timer = setInterval(() => {
        if (document.visibilityState === 'visible' && selectedColleagues().length) void refreshRows();
      }, REFRESH_MS);
    }
    // The open chat changes from many places; a light check keeps the banner right.
    setInterval(() => { syncReadOnly(); }, 1000);
    // The locale can switch after boot (server language setting): relabel.
    if (typeof root.MutationObserver === 'function' && document.documentElement) {
      new root.MutationObserver(() => { render(); readOnlyFor = null; syncReadOnly(); })
        .observe(document.documentElement, { attributes: true, attributeFilter: ['lang'] });
    }
  }

  root.SynthPulseColleagueView = { refresh: refreshRows, selected: selectedColleagues, isAdmin, canUse: canUseColleagueView };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => { applyPresentation(); void start(); });
  else { applyPresentation(); void start(); }
})(window);
