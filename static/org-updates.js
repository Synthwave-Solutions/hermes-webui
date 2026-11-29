/* The bot directory and the Studio organisation chart share a personal notification feed. */
(() => {
  'use strict';
  const pending = new Map(), selections = new WeakMap();
  const scope = () => JSON.stringify([window.__GOV_ME__?.email, typeof S !== 'undefined' && S.activeProfile]);
  function request(key) {
    if (!pending.has(key)) pending.set(key, api('/api/me/findings?surface=org', {timeoutToast:false}).finally(() => pending.delete(key)));
    return pending.get(key);
  }
  const project = row => ({...row, ...window.SPJobReports.result(row.body, row)});
  let openBubble;
  function closeBubble(restoreFocus = false) { openBubble?.close(restoreFocus); }
  function showBubble(rows, anchor) {
    if (!rows.length) return;
    closeBubble();
    const view = window.SPReportView, w = view.label, key = scope();
    const bubble = document.createElement('aside'), events = new AbortController();
    const on = (target, name, fn, options = {}) => target.addEventListener(name, fn, {...options, signal:events.signal});
    bubble.className = 'sp-bot-bubble';
    bubble.setAttribute('role', 'dialog');
    bubble.setAttribute('aria-label', w('bot_updates'));
    if (!anchor) bubble.setAttribute('aria-live', 'polite');
    let index = 0;
    function close(restore) {
      events.abort(); bubble.remove(); openBubble = null;
      anchor?.setAttribute('aria-expanded', 'false');
      if (restore && anchor?.isConnected) anchor.focus({preventScroll:true});
    }
    function position() {
      if (key !== scope() || !window.SynthPulseWorkspace?.allowed('chat') || (anchor && !anchor.isConnected)) { close(); return; }
      if (!anchor) return;
      const a = anchor.getBoundingClientRect(), height = bubble.offsetHeight;
      if (a.bottom <= 0 || a.top >= innerHeight) { close(); return; }
      const left = Math.max(8, Math.min(a.left + a.width / 2 - 38, innerWidth - bubble.offsetWidth - 8));
      const below = a.bottom + height + 12 <= innerHeight || a.top < height + 12;
      bubble.dataset.side = below ? 'below' : 'above';
      bubble.style.left = left + 'px';
      bubble.style.top = Math.max(8, Math.min(below ? a.bottom + 10 : a.top - height - 10, innerHeight - height - 8)) + 'px';
      bubble.style.setProperty('--tail', Math.max(18, Math.min(a.left + a.width / 2 - left, bubble.offsetWidth - 20)) + 'px');
    }
    function draw() {
      const row = rows[index];
      bubble.innerHTML = `<header>${view.author(row)}<button type="button" data-close aria-label="${esc(w('findings_close'))}">${li('x',17)}</button></header>
        <div class="sp-bot-message"><small>${esc(row.job_name || w(row.kind === 'scout' ? 'job_scout' : 'job_task'))}</small>${view.brief(row.body)}</div>
        <footer><button type="button" class="om-link" data-read>${esc(w('findings_read'))}</button>
        <button type="button" class="sm-btn" data-chat>${esc(w(row.session_id ? 'findings_chat' : 'view_result_task'))}</button></footer>
        ${rows.length > 1 ? `<nav><button type="button" data-step="-1" aria-label="${esc(w('bubble_prev'))}" ${index === 0 ? 'disabled' : ''}>${li('chevron-left',16)}</button><span aria-live="polite">${index + 1} / ${rows.length}</span><button type="button" data-step="1" aria-label="${esc(w('bubble_next'))}" ${index === rows.length - 1 ? 'disabled' : ''}>${li('chevron-right',16)}</button></nav>` : ''}`;
      position();
    }
    openBubble = {close, anchor, reading:() => bubble.contains(document.activeElement)};
    document.body.append(bubble);
    if (anchor) anchor.setAttribute('aria-expanded','true');
    draw();
    if (anchor) bubble.querySelector('[data-close]').focus({preventScroll:true});
    on(bubble,'click',event => {
      if (key !== scope() || !window.SynthPulseWorkspace?.allowed('chat')) { close(); return; }
      const button = event.target.closest('button');
      if (!button) return;
      if (button.dataset.step) {
        index += Number(button.dataset.step); draw();
        const next = bubble.querySelector('[data-step="'+button.dataset.step+'"]:enabled') || bubble.querySelector('[data-step]:enabled');
        next?.focus({preventScroll:true}); return;
      }
      const row = rows[index]; close(true);
      if (button.hasAttribute('data-read')) view.read(row, anchor || button);
      if (button.hasAttribute('data-chat')) void view.discuss(row, anchor || button);
    });
    on(document,'pointerdown',e => { if (!bubble.contains(e.target) && !anchor?.contains(e.target)) close(); }, {capture:true});
    on(document,'keydown',e => { if (e.key === 'Escape') { close(!!anchor); e.stopPropagation(); } }, {capture:true});
    on(window,'resize',position);
    on(window,'scroll',position,{capture:true,passive:true});
    on(window,'popstate',() => close());
    on(document,'visibilitychange',() => { if (document.hidden) close(); });
  }
  async function notify(completions, fallback, current) {
    const key = scope();
    let rows = [];
    if (!document.hidden && window.SynthPulseWorkspace?.allowed('chat')) {
      try {
        const result = await request(key);
        rows = result.findings || [];
      } catch (_) { /* Use the ordinary completion notice if the personal report is unavailable. */ }
    }
    if (!current() || key !== scope()) return;
    const matches = [];
    for (const c of completions) {
      if (openBubble?.anchor || openBubble?.reading()) { fallback(c); continue; }
      const active = (typeof S !== 'undefined' && S.activeProfile) || 'default';
      const owner = c.owner_profile || active;
      const store = owner === active && S.activeProfileIsDefault ? 'default' : owner;
      const row = rows.find(r => r.job_id === c.job_id && r.store === store && r.at === c.completed_at);
      if (row && !document.hidden && window.SynthPulseWorkspace?.allowed('chat')) matches.push(project(row));
      else fallback(c);
    }
    if (matches.length) showBubble(matches.sort((a,b) => b.at - a.at));
  }
  function mount(root, before) {
    if (!window.SynthPulseWorkspace?.allowed('chat')) return;
    const view = window.SPReportView, w = view.label;
    const section = document.createElement('section');
    section.className = 'wp-card wp-findings sp-org-updates';
    section.setAttribute('aria-label', w('bot_updates'));
    section.innerHTML = `<header class="wp-card-head"><h3>${esc(w('bot_updates'))}</h3><select hidden aria-label="${esc(w('org_filter'))}"></select></header>
      <div class="om-seg sp-org-feed-picker" role="group" hidden aria-label="${esc(w('bot_updates'))}"><button type="button" data-feed="alerts">${esc(w('org_notifications'))}</button><button type="button" data-feed="scouts">${esc(w('findings'))}</button></div>
      <div class="wp-findings-list"></div><p class="wp-findings-note" role="status"></p><button type="button" class="om-link sp-feed-more" hidden></button>`;
    root.insertBefore(section, before || null);
    const select = section.querySelector('select'), list = section.querySelector('.wp-findings-list');
    const note = section.querySelector('[role=status]'), more = section.querySelector('.sp-feed-more');
    const picker = section.querySelector('.sp-org-feed-picker');
    const key = scope(), previous = selections.get(root);
    const selection = previous?.key === key ? previous : {key, bot:'', feed:'alerts', limit:3};
    selections.set(root, selection);
    let feeds = {alerts:[], scouts:[]}, signature = null, busy = false;

    function draw() {
      for (const button of picker.querySelectorAll('button')) button.setAttribute('aria-pressed', String(button.dataset.feed === selection.feed));
      const matches = feeds[selection.feed].filter(row => !select.value || row.responsible === select.value);
      list.innerHTML = matches.slice(0, selection.limit).map((row, i) => view.card(row, i)).join('');
      list.hidden = !matches.length;
      note.hidden = !!matches.length;
      note.textContent = matches.length ? '' : w(selection.feed === 'scouts' ? 'findings_empty' : 'org_empty');
      more.hidden = matches.length <= selection.limit;
      more.textContent = w('more', {n:Math.min(3, matches.length-selection.limit)});
      list.onclick = event => {
        const button = event.target.closest('button'), card = button?.closest('[data-finding-index]');
        if (!card) return;
        const row = matches[Number(card.dataset.findingIndex)];
        if (button.hasAttribute('data-finding-read')) view.read(row, button);
        if (button.hasAttribute('data-finding-chat')) void view.discuss(row, button);
      };
    }
    picker.onclick = event => {
      const tab = event.target.closest('[data-feed]');
      if (tab) { selection.feed = tab.dataset.feed; selection.limit = 3; draw(); }
    };
    select.onchange = () => { selection.bot = select.value; selection.limit = 3; draw(); };
    more.onclick = () => {
      const first = list.children.length;
      selection.limit += 3; draw();
      list.children[first]?.querySelector('button')?.focus();
    };

    function badges(groups) {
      root.querySelectorAll('.bot-org-chip[data-name], .oc-node[data-bot], .om-row[data-bot]').forEach(node => {
        const bot = node.dataset.reportBot || node.dataset.bot;
        const items = groups.get(bot);
        const chip = node.classList.contains('bot-org-chip');
        let host = chip ? node.closest('.sp-update-pair') : node;
        let button = host?.querySelector(':scope > .sp-update-count');
        if (!items) {
          button?.remove();
          if (chip && host) host.replaceWith(node);
          return;
        }
        if (!host) {
          host = document.createElement('div'); host.className = 'sp-update-pair';
          node.replaceWith(host); host.append(node);
        }
        if (!button) {
          button = document.createElement('button'); button.className = 'sp-update-count'; button.type = 'button';
          host.append(button);
        }
        const feed = items.alerts ? 'alerts' : 'scouts';
        button.innerHTML = li(items.alerts ? 'bell' : 'file-text', 13) + '<span>' + items[feed] + '</span>';
        button.title = w(items.alerts ? 'org_count' : 'scout_count', {bot:items.label, n:items[feed]});
        button.setAttribute('aria-label',button.title);
        button.setAttribute('aria-haspopup','dialog');
        button.setAttribute('aria-expanded',String(openBubble?.anchor === button));
        button.onclick = event => {
          event.stopPropagation(); selection.feed = feed; select.value = bot; select.onchange();
          if (openBubble?.anchor === button) closeBubble(true);
          else showBubble(feeds[feed].filter(row => row.responsible === bot), button);
        };
      });
    }
    async function refresh() {
      if (busy) return;
      busy = true;
      try {
        const data = await request(key);
        if (!section.isConnected || key !== scope()) return;
        if (!Array.isArray(data.findings)) throw new Error();
        const stamp = JSON.stringify(data);
        if (stamp === signature) return;
        signature = stamp;
        feeds = {alerts:data.findings.map(project), scouts:(data.scout_findings || []).map(project)};
        picker.hidden = false;
        const groups = new Map();
        for (const [feed, rows] of Object.entries(feeds)) {
          for (const row of rows) {
            if (!groups.has(row.responsible)) groups.set(row.responsible, {label:row.bot, alerts:0, scouts:0});
            groups.get(row.responsible)[feed]++;
          }
        }
        select.replaceChildren(new Option(w('all_bots'), ''));
        for (const [bot, group] of [...groups].sort((a,b) => a[1].label.localeCompare(b[1].label))) select.add(new Option(group.label, bot));
        select.value = groups.has(selection.bot) ? selection.bot : '';
        selection.bot = select.value;
        select.hidden = !groups.size;
        badges(groups); draw();
      } catch (_) {
        if (!section.isConnected || key !== scope()) return;
        signature = null; feeds = {alerts:[], scouts:[]}; picker.hidden = true; draw(); badges(new Map()); select.hidden = true;
        note.textContent = w('failed') + ' ';
        const retry = document.createElement('button'); retry.type = 'button'; retry.className = 'om-link';
        retry.textContent = w('retry'); retry.onclick = refresh; note.append(retry);
      } finally { busy = false; }
    }
    note.textContent = w('loading');
    void refresh();
    function tick() {
      if (!section.isConnected) return;
      if (scope() !== key || !window.SynthPulseWorkspace?.allowed('chat')) {
        badges(new Map()); section.remove(); return;
      }
      if (!document.hidden && section.getClientRects().length) void refresh();
      setTimeout(tick, 60000);
    }
    setTimeout(tick, 60000);
  }
  window.SPOrgUpdates = {mount, notify, closeBubble};
})();
