/* Handled updates and live Scout activity, shared by Studio, the bot directory and the org chart. */
(() => {
  'use strict';
  const en = () => document.documentElement.lang.toLowerCase().startsWith('en');
  const t = (nl, english) => en() ? english : nl;
  const H = value => String(value ?? '').replace(/[&<>"']/g, c =>
    ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[c]));
  const scope = () => JSON.stringify([window.__GOV_ME__?.email, typeof S !== 'undefined' && S.activeProfile]);
  const allowed = () => !!window.SynthPulseWorkspace?.allowed('chat');
  const CHECK = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>';

  // Hidden at once here. The server stays the source for every next load.
  const hidden = new Set();
  const filter = rows => rows.filter(row => !hidden.has(row.id));
  const changed = () => document.dispatchEvent(new CustomEvent('sp-finding-handled'));
  function doneButton(row, attribute) {
    if (!row.id) return '';
    if (row.handled) return `<button type="button" class="om-link sp-done is-done" ${attribute} title="${H(t('Zet terug bij je meldingen', 'Return to your updates'))}">${CHECK}${H(t('Afgehandeld · Zet terug', 'Handled · Restore'))}</button>`;
    const name = t('Markeer als afgehandeld', 'Mark as handled') + ' · ' + row.bot;
    return `<button type="button" class="om-link sp-done" ${attribute} title="${H(name)}" aria-label="${H(name)}">${CHECK}${H(t('Afgehandeld','Handled'))}</button>`;
  }
  let bar, barTimer;
  function closeBar() { clearTimeout(barTimer); bar?.remove(); bar = null; }
  function undoBar(row) {
    closeBar();
    const key = scope();
    bar = document.createElement('div');
    bar.className = 'sp-undo';
    bar.setAttribute('role', 'status');
    bar.innerHTML = `<span>${H(t('Afgehandeld', 'Handled'))} · ${H(row.bot)}</span><button type="button" class="om-link">${H(t('Ongedaan maken', 'Undo'))}</button>`;
    bar.querySelector('button').onclick = () => { closeBar(); if (key === scope()) void mark(row, false); };
    document.body.append(bar);
    barTimer = setTimeout(closeBar, 8000);
  }
  async function mark(row, value = !row?.handled) {
    if (!row?.id || !allowed()) return;
    row.handled = value;
    if (value) { hidden.add(row.id); undoBar(row); changed(); } else hidden.delete(row.id);
    try {
      await api('/api/me/findings/handled', {method:'POST', body:JSON.stringify({id:row.id, handled:value})});
    } catch (_) {
      row.handled = !value;
      if (value) { hidden.delete(row.id); closeBar(); } else hidden.add(row.id);
      if (typeof showToast === 'function') showToast(t('Opslaan is niet gelukt. Probeer het opnieuw.', 'Could not save. Please try again.'), null, 'error');
    }
    changed();
  }

  const BOTS = 'article[data-report-bot], .bot-org-chip[data-name], .oc-node[data-bot], .om-row[data-bot]';
  let running = [], owner = '', at = 0, skew = 0, busy = false, shown = false;
  const visible = node => node.getClientRects().length > 0;
  function since(row) {
    if (!row.started_at) return '';
    const minutes = Math.floor((Date.now()/1000 + skew - row.started_at) / 60);
    return minutes < 1 ? t('zojuist gestart', 'just started') : t(`al ${minutes} min`, `${minutes} min so far`);
  }
  const doing = row => row.activity === 'chat' ? t('werkt aan je bericht', 'working on your message') : t('zoekt nieuwe updates', 'looking for updates');
  function set(node, html) { if (node.dataset.html !== html) { node.dataset.html = html; node.innerHTML = html; } }
  function paint() {
    if (owner !== scope() || !allowed()) running = [];
    if (!running.length && !shown) return;
    shown = running.length > 0;
    for (const host of document.querySelectorAll('[data-scout-activity]')) {
      host.hidden = !running.length;
      set(host, running.length ? `<span class="sp-activity-title">${H(t('Nu bezig', 'Working now'))}</span>` + running.map((row, i) =>
        `<button type="button" data-scout-open="${i}" title="${H(t("Open gesprek", "Open conversation") + (row.job_name ? " · " + row.job_name : ""))}"><i class="sp-pulse" aria-hidden="true"></i><strong>${H(row.bot)}</strong><span>${H([doing(row), since(row)].filter(Boolean).join(' · '))}</span></button>`).join('') : '');
      host.onclick = event => {
        const button = event.target.closest('[data-scout-open]'), row = button && running[Number(button.dataset.scoutOpen)];
        if (!row) return;
        event.stopPropagation();
        void window.SPReportView?.discuss(row, button, false);
      };
    }
    for (const slot of document.querySelectorAll('[data-scout-slot]')) {
      const row = running.find(item => item.session_id === slot.dataset.scoutSlot);
      slot.hidden = !row;
      set(slot, row ? `<i class="sp-pulse" aria-hidden="true"></i>${H(t('Bezig', 'Working'))}` : '');
      slot.title = row ? doing(row) : '';
    }
    for (const node of document.querySelectorAll(BOTS)) {
      const row = running.find(item => item.responsible === (node.dataset.reportBot || node.dataset.bot || node.dataset.name));
      let badge = node.querySelector(':scope > .sp-busy');
      if (!row) { badge?.remove(); continue; }
      if (!badge) {
        badge = document.createElement('span');
        badge.className = 'sp-busy';
        node.append(badge);
      }
      set(badge, `<i class="sp-pulse" aria-hidden="true"></i>${H(t('Scout bezig', 'Scout working'))}`);
    }
  }
  async function refresh() {
    if (busy || !allowed()) return;
    busy = true;
    const key = scope();
    try {
      const data = await api('/api/me/scouts-running', {timeoutToast:false, retries:0, cache:'no-store'});
      if (key !== scope()) return;
      running = Array.isArray(data?.running) ? data.running : [];
      skew = Number(data?.now) ? data.now - Date.now()/1000 : 0;
      owner = key;
    } catch (_) {
      // Never keep claiming that a Scout is busy when that cannot be checked.
      running = [];
    } finally { busy = false; at = Date.now(); }
    paint();
  }
  setInterval(() => {
    if (document.hidden || !allowed()) return;
    if (Date.now() - at >= 6000 && [...document.querySelectorAll('[data-scout-activity], [data-scout-host], ' + BOTS)].some(node =>
      visible(node.hidden ? node.parentElement : node))) void refresh();
    else paint();
  }, 1500);
  window.SPScoutStatus = {filter, mark, doneButton, refresh, paint};
})();
