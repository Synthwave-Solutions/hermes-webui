// Runs only in the opaque, network-disabled OpenUI frame.
(() => {
  'use strict';
  const origin = new URL(location.href).origin;
  const root = document.getElementById('kit-root');
  const post = (type, fields = {}) => parent.postMessage({iui:1, type, ...fields}, origin);
  let mounted = false;
  function failed() {
    root.textContent = document.documentElement.lang === 'en'
      ? 'Could not display this OpenUI card.' : 'Deze OpenUI-kaart kon niet worden getoond.';
    post('error', {message:root.textContent});
    post('rendered');
  }
  function show(msg) {
    mounted = true;
    document.documentElement.lang = msg.lang === 'en' ? 'en' : 'nl';
    const {React, createRoot, Renderer, openuiChatLibrary} = window.__OpenUI;
    function onAction(event) {
      if (event.type !== 'continue_conversation') return;
      const text = event.humanFriendlyMessage || event.message;
      if (typeof text === 'string' && text.trim() && text.length <= 300) post('prompt', {text});
    }
    const app = createRoot(root, {onUncaughtError:failed});
    app.render(React.createElement(Renderer, {
      library:openuiChatLibrary, response:msg.spec.source, isStreaming:false, onAction
    }));
    new ResizeObserver(() => {
      if (root.childElementCount) {
        post('height', {height:Math.ceil(root.getBoundingClientRect().height)});
        post('rendered');
      }
    }).observe(root);
    setTimeout(() => { if (!root.childElementCount && !root.textContent) failed(); }, 2500);
  }
  document.addEventListener('click', e => { if (e.target.closest('a')) e.preventDefault(); }, true);
  document.addEventListener('submit', e => e.preventDefault(), true);
  document.addEventListener('keydown', e => { if (e.key === 'Escape') post('key', {key:'Escape'}); });
  window.addEventListener('message', e => {
    const msg = e.data;
    if (e.source !== parent || e.origin !== origin || !msg || msg.iui !== 1) return;
    if (msg.type === 'theme') {
      const html = document.documentElement;
      html.dataset.openuiTheme = html.style.colorScheme = msg.mode === 'dark' ? 'dark' : 'light';
      const colors = msg.vars || {};
      html.style.setProperty('--openui-background', colors['--sw-surface'] || '');
      html.style.setProperty('--openui-foreground', colors['--sw-surface'] || '');
      html.style.setProperty('--openui-text-neutral-primary', colors['--sw-fg'] || '');
    } else if (msg.type === 'kit' && msg.kit === 'openui' && msg.final && !mounted) {
      try { show(msg); } catch { failed(); }
    }
  });
  if (parent !== window) post('ready');
})();
