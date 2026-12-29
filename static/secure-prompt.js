/* Private credential card above the composer. The values go straight to the waiting
   tool: never into the transcript, drafts, storage, toasts or the console. */
(() => {
  const FIELDS = {
    save_login: [['identifier', 'vault_username', 'Email or username', 'text'], ['password', 'vault_password', 'Password', 'password']],
    code: [['code', 'secure_prompt_code', 'Verification code', 'text']],
    unlock: [['password', 'vault_master_password', 'Master password', 'password']]
  };
  let card = null, shown = '', expiry = null;
  const text = (key, fallback) => _hubText(key, fallback);
  const activeSid = () => S.session?.session_id || '';

  function close() {
    clearTimeout(expiry);
    card?.querySelector('form')?.reset();
    card?.remove();
    card = null; shown = '';
  }

  function render(sid, prompt) {
    if (shown === prompt.id && card?.isConnected) return;
    close();
    const host = document.getElementById('composerWrap');
    if (!host || !FIELDS[prompt.kind]) return;
    shown = prompt.id;
    card = _hubNode('section', 'secure-prompt');
    card.setAttribute('aria-labelledby', 'securePromptTitle');
    const title = _hubNode('strong', '', prompt.kind === 'save_login' ? text('secure_prompt_login', 'Sign in to')
      : prompt.kind === 'unlock' ? text('vault_unlock', 'Unlock') : text('secure_prompt_code_for', 'Verification code for'));
    title.id = 'securePromptTitle';
    title.append(' ', prompt.site || '');
    const form = _hubNode('form', ''); form.autocomplete = 'off';
    const status = _hubNode('p', 'intg-muted'); status.setAttribute('role', 'status');
    for (const [name, key, fallback, type] of FIELDS[prompt.kind]) {
      const label = _hubNode('label', 'vault-field', text(key, fallback)), input = _hubNode('input', '');
      input.name = name; input.type = type; input.required = true; input.maxLength = 4096; input.spellcheck = false;
      input.autocomplete = name === 'code' ? 'one-time-code' : type === 'password' ? 'new-password' : 'off';
      label.append(input); form.append(label);
    }
    const save = _hubNode('button', 'sm-btn primary', prompt.kind === 'save_login' ? text('vault_save', 'Save') : text('secure_prompt_continue', 'Continue'));
    save.type = 'submit';
    const decline = _hubButton(text('secure_prompt_decline', 'Not now'), () => send({decline:true}));
    const actions = _hubNode('div', 'intg-hub-actions'); actions.append(decline, save);
    form.append(status, actions);
    card.append(title, _hubNode('p', 'intg-muted', prompt.kind === 'save_login'
      ? text('secure_prompt_login_hint', 'Saved encrypted in your own vault, only for') + ' ' + prompt.origin + '. ' + text('secure_prompt_private', 'The bot does not see the password.')
      : text('secure_prompt_once_hint', 'Used once. The bot does not see what you enter here.')), form);

    async function send(answer) {
      const id = prompt.id;
      save.disabled = decline.disabled = true;
      try {
        await api('/api/secure-prompt/respond', {method:'POST', body:JSON.stringify({session_id:sid, id, ...answer}), timeoutToast:false});
        if (shown === id) close();
      } catch (error) {
        if (shown !== id) return;
        save.disabled = decline.disabled = false;
        status.textContent = error?.status === 409 ? text('secure_prompt_expired', 'This request has expired. Ask the bot to try again.')
          : text('vault_action_error', 'Could not complete this action. Check your details and try again.');
      }
    }
    form.addEventListener('submit', event => {
      event.preventDefault();
      const values = Object.fromEntries(new FormData(form));
      form.reset();
      send({values});
    });
    host.prepend(card);
    expiry = setTimeout(() => { if (shown === prompt.id) close(); }, Math.max(0, prompt.expires_at * 1000 - Date.now()));
    if (document.activeElement !== document.getElementById('msg')) form.elements[0].focus({preventScroll:true});
  }

  // The server decides what is open: a replayed or late event can never revive a card.
  async function sync(sid) {
    if (sid !== activeSid()) return;
    if (card && card.dataset.sid !== sid) close();
    try {
      const {pending} = await api('/api/secure-prompt/pending?' + new URLSearchParams({session_id:sid}), {timeoutToast:false});
      if (sid !== activeSid()) return;
      if (!pending) return close();
      render(sid, pending);
      if (card) card.dataset.sid = sid;
    } catch (_) { /* the next event or chat switch retries */ }
  }
  window.SynthPulseSecurePrompt = {sync};
})();
