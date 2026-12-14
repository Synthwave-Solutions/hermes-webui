/* Role-aware workspace presentation. Effective API permissions remain server-owned.
   Additional navigation is a personal disclosure; it never reveals denied tabs. */
(function () {
  'use strict';
  const kinds = new Set(['member', 'operator', 'engineer', 'admin']);
  function text(key) { return typeof t === 'function' ? t(key) : key; }
  function preferenceKey() {
    return 'synthpulse-workspace-more:' + String((window.__GOV_ME__ || {}).email || 'local');
  }
  function allowed(panel) {
    const nav = document.querySelector('.rail .nav-tab[data-panel="' + panel + '"]');
    return Array.isArray(window.__GOV_ME__?.hidden_nav) && nav && !nav.hidden && !nav.disabled &&
      !nav.classList.contains('nav-tab-hidden') && !window.__GOV_ME__.hidden_nav.includes(panel) &&
      (!window.SynthPulseModules || window.SynthPulseModules.canOpen(panel));
  }
  function finishEntry() { delete document.documentElement.dataset.workspaceEntry; }
  // Admins keep Studio as their start page; everyone else (business partners)
  // starts in their conversations. Mirrors api.ownership.identity_is_admin.
  function isAdmin(me) {
    if (!me) return false;
    if (typeof me.is_admin === 'boolean') return me.is_admin;
    if (me.is_bootstrap_admin) return true;
    const perms = Array.isArray(me.permissions) ? me.permissions : [];
    if (perms.includes('*') || perms.includes('governance:write')) return true;
    const roles = Array.isArray(me.roles) ? me.roles : [];
    return roles.includes('owner') || roles.includes('admin');
  }
  function startTarget(target, me) {
    return target === 'overview' && !isAdmin(me) ? 'conversations' : target;
  }
  function applyStart() {
    const entry = document.documentElement.dataset.workspaceEntry;
    if (!entry || !Array.isArray(window.__GOV_ME__?.hidden_nav) || !window.SPStudio) return;
    const target = startTarget(entry, window.__GOV_ME__);
    if (target === 'conversations' && allowed('chat')) switchPanel('conversations');
    else if (target === 'overview' && allowed('studio')) switchPanel('studio');
    else finishEntry();
  }
  // Deep link used by messaging confirmations: /?open=skills|tasks|prompts|memory
  // opens that screen instead of pointing people at a file path. Runs once,
  // only for screens this person may open, then cleans the address bar.
  const DEEP_LINKS = {skills: 'skills', tasks: 'tasks', memory: 'memory', prompts: 'studio:prompts',
                      chats: 'conversations', gesprekken: 'conversations'};
  let deepLinkDone = false;
  function applyDeepLink() {
    if (deepLinkDone || !Array.isArray(window.__GOV_ME__?.hidden_nav)) return;
    deepLinkDone = true;
    let url;
    try { url = new URL(location.href); } catch (_) { return; }
    const target = DEEP_LINKS[String(url.searchParams.get('open') || '').toLowerCase()];
    if (!target) return;
    url.searchParams.delete('open');
    try { history.replaceState(history.state, '', url.pathname + (url.search || '') + url.hash); } catch (_) {}
    finishEntry();
    const [panel, tab] = target.split(':');
    if (panel === 'conversations') { if (allowed('chat')) switchPanel('conversations'); return; }
    if (!allowed(panel)) return;
    if (tab && window.SPStudio) window.SPStudio.setTab(tab);
    switchPanel(panel);
  }
  async function openHome() {
    if (!allowed('studio')) return;
    if (_currentPanel !== 'studio' && !(await switchPanel('studio'))) return;
    if (_currentPanel !== 'studio') return;
    window.SPStudio.setTab('home');
    closeMobileSidebar();
    if (window.HermesPWA.workspaceView() !== 'overview') history.pushState(null, '', document.baseURI);
  }
  function expanded() {
    try { return localStorage.getItem(preferenceKey()) === '1'; } catch (_) { return false; }
  }
  function toggle() {
    const next = !expanded();
    try { localStorage.setItem(preferenceKey(), next ? '1' : '0'); } catch (_) { /* storage unavailable */ }
    sync(next);
  }
  function sync(forcedExpanded) {
    const me = window.__GOV_ME__ || {};
    const view = me.workspace_navigation || {};
    const kind = kinds.has(view.kind) ? view.kind : me.nav_audience === 'admin' ? 'admin' : 'member';
    document.documentElement.dataset.workspaceKind = kind;
    const secondary = new Set(Array.isArray(view.secondary) ? view.secondary : []);
    const more = typeof forcedExpanded === 'boolean' ? forcedExpanded : expanded();
    const active = document.querySelector('.rail .nav-tab.active[data-panel]');
    let hasAdditional = false;
    document.querySelectorAll('.rail .nav-tab[data-panel], .sidebar-nav .nav-tab[data-panel]').forEach(el => {
      const additional = kind !== 'admin' && secondary.has(el.dataset.panel);
      if (additional && !el.hidden && !el.classList.contains('nav-tab-hidden')) hasAdditional = true;
      // Keep an active secondary destination in reach when the disclosure closes.
      el.classList.toggle('workspace-secondary-hidden', additional && !more && el.dataset.panel !== active?.dataset.panel);
    });
    document.querySelectorAll('.workspace-more').forEach(button => {
      button.hidden = !hasAdditional;
      button.setAttribute('aria-expanded', String(more));
      button.setAttribute('aria-label', text(more ? 'workspace_less' : 'workspace_more'));
      button.dataset.tooltip = text(more ? 'workspace_less' : 'workspace_more');
      button.querySelector('span').textContent = text(more ? 'workspace_less' : 'workspace_more');
    });
    const badge = document.getElementById('workspaceRoleBadge');
    if (badge) {
      badge.textContent = text('workspace_kind_' + kind);
      badge.title = text('workspace_role_hint');
    }
    const home = document.getElementById('workspaceHome');
    if (home) home.disabled = !allowed('studio');
    if (new URLSearchParams(location.search).has('open')) applyDeepLink();
    else applyStart();
    if (window.SPNavGroups) window.SPNavGroups.sync();
  }
  function start() {
    for (const selector of ['.rail', '.sidebar-nav']) {
      const nav = document.querySelector(selector);
      if (!nav) continue;
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'workspace-more';
      button.hidden = true;
      button.innerHTML = '<svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><circle cx="5" cy="12" r="1.5"/><circle cx="12" cy="12" r="1.5"/><circle cx="19" cy="12" r="1.5"/></svg><span></span>';
      button.addEventListener('click', toggle);
      nav.insertBefore(button, nav.querySelector('.rail-spacer, [data-panel="settings"]'));
    }
    sync();
    document.addEventListener('click', event => {
      if (event.target.closest('.nav-tab[data-panel]')) requestAnimationFrame(() => sync());
    });
    new MutationObserver(() => sync()).observe(document.documentElement, {attributes: true, attributeFilter: ['lang']});
  }
  document.getElementById('workspaceHome')?.addEventListener('click', openHome);
  window.SynthPulseWorkspace = {sync, allowed, openHome, finishEntry, startTarget};
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
