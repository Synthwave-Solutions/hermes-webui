/* The bot directory and the Studio organisation chart share a personal notification feed. */
(() => {
  'use strict';
  const pending = new Map(), selections = new WeakMap();
  const scope = () => JSON.stringify([window.__GOV_ME__?.email, typeof S !== 'undefined' && S.activeProfile]);
  function request(key) {
    if (!pending.has(key)) pending.set(key, api('/api/me/findings?surface=org', {timeoutToast:false}).finally(() => pending.delete(key)));
    return pending.get(key);
  }
  function mount(root, before) {
    if (!window.SynthPulseWorkspace?.allowed('chat')) return;
    const view = window.SPReportView, w = view.label;
    const section = document.createElement('section');
    section.className = 'wp-card wp-findings sp-org-updates';
    section.setAttribute('aria-label', w('bot_updates'));
    section.innerHTML = `<header class="wp-card-head"><h3>${esc(w('bot_updates'))}</h3><select hidden aria-label="${esc(w('org_filter'))}"></select></header>
      <div class="wp-findings-list"></div><p class="wp-findings-note" role="status"></p><button type="button" class="om-link sp-feed-more" hidden></button>`;
    root.insertBefore(section, before || null);
    const select = section.querySelector('select'), list = section.querySelector('.wp-findings-list');
    const note = section.querySelector('[role=status]'), more = section.querySelector('.sp-feed-more');
    const key = scope(), previous = selections.get(root);
    const selection = previous?.key === key ? previous : {key, bot:'', limit:3};
    selections.set(root, selection);
    let rows = [], signature = null, busy = false;

    function draw() {
      const matches = rows.filter(row => !select.value || row.responsible === select.value);
      list.innerHTML = matches.slice(0, selection.limit).map((row, i) => view.card(row, i)).join('');
      list.hidden = !matches.length;
      note.hidden = !!matches.length;
      note.textContent = matches.length ? '' : w('org_empty');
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
        button.innerHTML = li('bell', 13) + '<span>' + items.count + '</span>';
        button.title = w('org_count',{bot:items.label, n:items.count});
        button.setAttribute('aria-label',button.title);
        button.onclick = event => {
          event.stopPropagation(); select.value = bot; select.onchange();
          section.scrollIntoView({block:'nearest'}); select.focus({preventScroll:true});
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
        const stamp = JSON.stringify(data.findings);
        if (stamp === signature) return;
        signature = stamp;
        rows = data.findings.map(row => ({...row, ...window.SPJobReports.result(row.body, row)}));
        const groups = new Map();
        for (const row of rows) {
          if (!groups.has(row.responsible)) groups.set(row.responsible, {label:row.bot, count:0});
          groups.get(row.responsible).count++;
        }
        select.replaceChildren(new Option(w('all_bots'), ''));
        for (const [bot, group] of [...groups].sort((a,b) => a[1].label.localeCompare(b[1].label))) select.add(new Option(group.label, bot));
        select.value = groups.has(selection.bot) ? selection.bot : '';
        selection.bot = select.value;
        select.hidden = !groups.size;
        badges(groups); draw();
      } catch (_) {
        if (!section.isConnected || key !== scope()) return;
        signature = null; rows = []; draw(); badges(new Map()); select.hidden = true;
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
  window.SPOrgUpdates = {mount};
})();
