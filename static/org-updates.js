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
        <div class="sp-bot-message"><small>${esc(row.job_name || w(row.kind === 'scout' ? 'job_scout' : 'job_task'))}${row.failed || row.status === 'ok' ? ' · '+esc(w(row.failed ? 'job_failed' : 's_done')) : ''}</small>
          ${row.failed ? '<p class="wp-finding-preview">'+esc(row.body)+'</p>' : view.brief(row.body)}
          ${view.facts(row)}</div>
        <footer>${window.SPScoutStatus?.doneButton(row,'data-finding-done') || ''}${view.scoutControl(row)}<button type="button" class="om-link" data-read>${esc(w('findings_read'))}</button>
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
      if (button.hasAttribute('data-finding-done')) void window.SPScoutStatus.mark(row);
      if (button.hasAttribute('data-finding-live')) void view.listenFinding(row);
      if (button.hasAttribute('data-read')) view.read(row, anchor || button, rows);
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
        if (directoryState?.root.getClientRects().length) void directoryState.refresh();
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
  // Both charts and the directory read the same personal reports and refresh while visible.
  function watchFeeds(host, update, failed, dispose) {
    const key = scope();
    let signature, busy = false, again = false;
    const active = () => host.isConnected && key === scope() && window.SynthPulseWorkspace?.allowed('chat');
    async function refresh() {
      if (busy) { again = true; return; }
      if (!active()) return;
      busy = true;
      try {
        const data = {...await request(key)};
        if (!active()) return;
        if (!Array.isArray(data.findings)) throw new Error();
        for (const feed of ['findings','scout_findings']) data[feed] = window.SPScoutStatus?.filter(data[feed] || []) || data[feed];
        const stamp = JSON.stringify(data);
        if (stamp !== signature) {
          update({alerts:data.findings.map(project), scouts:(data.scout_findings || []).map(project)});
          signature = stamp;
        }
      } catch (_) {
        if (active()) { signature = undefined; failed(refresh); }
      } finally {
        busy = false;
        if (again) { again = false; void refresh(); }
      }
    }
    const handled = () => { void refresh(); };
    document.addEventListener('sp-finding-handled', handled);
    function tick() {
      if (!active()) { document.removeEventListener('sp-finding-handled', handled); dispose(); return; }
      if (!document.hidden && host.getClientRects().length) void refresh();
      setTimeout(tick, 60000);
    }
    void refresh();
    setTimeout(tick, 60000);
    return refresh;
  }

  let directoryState;
  function mountDirectory(root) {
    const key = scope();
    if (directoryState && (directoryState.root !== root || directoryState.key !== key || !window.SynthPulseWorkspace?.allowed('chat'))) {
      directoryState.dispose();
    }
    if (!window.SynthPulseWorkspace?.allowed('chat')) return;
    if (directoryState) { directoryState.draw(); return; }
    const w = window.SPReportView.label;
    const summary = root.querySelector('.bot-directory-summary');
    const total = document.createElement('div');
    total.className = 'bot-update-buttons';
    summary.append(total);
    const strips = new Map();
    let feeds = {alerts:[], scouts:[]};
    const byBot = new Map();
    function buttons(host, rows, bot) {
      for (const [feed, reports] of Object.entries(rows)) {
        let button = host.querySelector('[data-updates="'+feed+'"]');
        if (!reports.length) { button?.remove(); continue; }
        if (!button) {
          button = document.createElement('button');
          button.type = 'button'; button.className = 'sp-update-count'; button.dataset.updates = feed;
          button.setAttribute('aria-haspopup','dialog'); button.setAttribute('aria-expanded','false');
          host.append(button);
        }
        const label = feed === 'alerts' ? w('org_notifications') : w('directory_scouts');
        const name = w(feed === 'alerts' ? 'org_count' : 'scout_count', {bot,n:reports.length});
        button.setAttribute('aria-label',name); button.title = name;
        button.innerHTML = li(feed === 'alerts' ? 'bell' : 'file-text',14) + esc(label) + '<b>'+reports.length+'</b>';
        button.onclick = () => {
          if (key !== scope() || !window.SynthPulseWorkspace?.allowed('chat')) { dispose(); return; }
          if (openBubble?.anchor === button) closeBubble(true);
          else showBubble(reports,button);
        };
      }
    }
    function draw() {
      const shown = new Set();
      for (const card of root.querySelectorAll('article[data-report-bot]')) {
        const bot = card.dataset.reportBot;
        shown.add(bot);
        const rows = byBot.get(bot);
        if (!rows) continue;
        let strip = strips.get(bot);
        if (!strip) {
          strip = document.createElement('div'); strip.className = 'bot-update-buttons bot-card-updates'; strips.set(bot,strip);
        }
        if (strip.parentNode !== card) card.querySelector('.bot-directory-footer').before(strip);
        buttons(strip, rows, (rows.alerts[0] || rows.scouts[0]).bot);
        const latest = rows.scouts.find(row => row.body?.trim());
        strip.querySelector('[data-finding-live]')?.remove();
        if (latest) {
          strip.insertAdjacentHTML('beforeend', window.SPReportView.scoutControl(latest));
          strip.querySelector('[data-finding-live]')?.addEventListener('click', event => {
            event.stopPropagation();
            if (key === scope()) void window.SPReportView.listenFinding(latest);
          });
        }
      }
      for (const [bot,strip] of strips) {
        if (!shown.has(bot) || !byBot.has(bot)) {
          strip.remove(); strips.delete(bot);
        }
      }
      buttons(total,{alerts:feeds.alerts.filter(r => shown.has(r.responsible)), scouts:feeds.scouts.filter(r => shown.has(r.responsible))},w('visible_bots'));
      if (openBubble?.anchor && !openBubble.anchor.isConnected) closeBubble();
    }
    function dispose() {
      for (const strip of strips.values()) strip.remove();
      total.remove();
      if (directoryState?.dispose === dispose) directoryState = null;
      if (openBubble?.anchor && !openBubble.anchor.isConnected) closeBubble();
    }
    const refresh = watchFeeds(total, next => {
      feeds = next; byBot.clear();
      for (const [feed, rows] of Object.entries(feeds)) {
        for (const row of rows) {
          if (!byBot.has(row.responsible)) byBot.set(row.responsible, {alerts:[],scouts:[]});
          byBot.get(row.responsible)[feed].push(row);
        }
      }
      total.querySelector('[data-retry]')?.remove(); draw();
    }, retry => {
      feeds = {alerts:[], scouts:[]}; byBot.clear(); draw();
      if (total.querySelector('[data-retry]')) return;
      const button = document.createElement('button'); button.type = 'button'; button.className = 'om-link'; button.dataset.retry = '';
      button.textContent = w('retry_updates'); button.onclick = retry; total.append(button);
    }, dispose);
    directoryState = {root,key,draw,refresh,dispose};
  }
  function mount(root, before) {
    if (!window.SynthPulseWorkspace?.allowed('chat')) return;
    const view = window.SPReportView, w = view.label;
    const section = document.createElement('section');
    section.className = 'wp-card wp-findings sp-org-updates';
    section.setAttribute('aria-label', w('bot_updates'));
    section.innerHTML = `<header class="wp-card-head"><h3>${esc(w('bot_updates'))}</h3><select hidden aria-label="${esc(w('org_filter'))}"></select></header>
      <div class="om-seg sp-org-feed-picker" role="group" hidden aria-label="${esc(w('bot_updates'))}"><button type="button" data-feed="alerts">${esc(w('org_notifications'))}</button><button type="button" data-feed="scouts">${esc(w('findings'))}</button></div>
      <div class="sp-activity" data-scout-activity role="group" hidden></div>
      <div class="wp-findings-list"></div><p class="wp-findings-note" role="status"></p><button type="button" class="om-link sp-feed-more" hidden></button>`;
    root.insertBefore(section, before || null);
    const select = section.querySelector('select'), list = section.querySelector('.wp-findings-list');
    const note = section.querySelector('[role=status]'), more = section.querySelector('.sp-feed-more');
    const picker = section.querySelector('.sp-org-feed-picker');
    const key = scope(), previous = selections.get(root);
    const selection = previous?.key === key ? previous : {key, bot:'', feed:'alerts', limit:3};
    selections.set(root, selection);
    let feeds = {alerts:[], scouts:[]};

    function draw() {
      for (const button of picker.querySelectorAll('button')) button.setAttribute('aria-pressed', String(button.dataset.feed === selection.feed));
      const matches = feeds[selection.feed].filter(row => !select.value || row.responsible === select.value);
      list.innerHTML = matches.slice(0, selection.limit).map((row, i) => view.card(row, i)).join('');
      window.SPScoutStatus?.paint();
      list.hidden = !matches.length;
      note.hidden = !!matches.length;
      note.textContent = matches.length ? '' : w(selection.feed === 'scouts' ? 'findings_empty' : 'org_empty');
      more.hidden = matches.length <= selection.limit;
      more.textContent = w('more', {n:Math.min(3, matches.length-selection.limit)});
      list.onclick = event => {
        const button = event.target.closest('button'), card = button?.closest('[data-finding-index]');
        if (!card || key !== scope() || !window.SynthPulseWorkspace?.allowed('chat')) return;
        const row = matches[Number(card.dataset.findingIndex)];
        if (button.hasAttribute('data-finding-done')) void window.SPScoutStatus.mark(row);
        if (button.hasAttribute('data-finding-live')) void view.listenFinding(row);
        if (button.hasAttribute('data-finding-read')) view.read(row, button, matches);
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
    note.textContent = w('loading');
    watchFeeds(section, next => {
      feeds = next;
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
    }, refresh => {
      feeds = {alerts:[], scouts:[]}; picker.hidden = true; draw(); badges(new Map()); select.hidden = true;
      note.textContent = w('failed') + ' ';
      const retry = document.createElement('button'); retry.type = 'button'; retry.className = 'om-link';
      retry.textContent = w('retry'); retry.onclick = refresh; note.append(retry);
    }, () => { if (section.isConnected) { badges(new Map()); section.remove(); } });
  }
  window.SPOrgUpdates = {mount, mountDirectory, notify, closeBubble};
})();
