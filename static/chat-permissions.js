// Per-chat permissions. Always act on the session that opened the picker.
(() => {
  const paths = {
    ask: 'M12 3 4 6v6q0 6 8 10 8-4 8-10V6z M8.7 12l2.2 2.2 4.7-5',
    restricted: 'M5 10h14v11H5z M8 10V7a4 4 0 0 1 8 0v3 M12 14v3',
    yolo: 'M14 2 4 14h7l-1 8 10-12h-7z',
    check: 'm5 12 4 4L19 6',
    close: 'M6 6l12 12M18 6 6 18',
    down: 'm6 9 6 6 6-6',
  };
  const modes = ['restricted', 'ask', 'yolo'];
  const icon = key => '<svg aria-hidden="true" width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="'+paths[key]+'"/></svg>';
  const current = () => S.session?.session_id || '';
  const endpoint = '/api/session/yolo';
  let active, info, revision = 0, picker;
  const read = sid => api(endpoint + (sid ? '?session_id='+encodeURIComponent(sid) : '?draft=1'),
    {cache:"no-store", timeoutMs:10000, timeoutToast:false, retries:1});
  function effective(data, sid) {
    if (!data || !modes.includes(data.mode)) throw new Error('Invalid permission state');
    if (sid) return data;
    const shared = S._pendingParticipants?.some(id => !id.startsWith('bot:'));
    const can_yolo = data.can_yolo && !shared;
    let mode = S._pendingPermissionMode || data.mode;
    if (mode === 'yolo' && !can_yolo) {
      mode = 'ask';
      if (S._pendingPermissionMode) S._pendingPermissionMode = mode;
    }
    return {...data, can_yolo, mode, inherited:data.inherited && !S._pendingPermissionMode};
  }
  function paint() {
    const button = document.getElementById('yoloPill');
    if (!button) return;
    const mode = info?.mode;
    if (typeof _yoloEnabled !== 'undefined') _yoloEnabled = mode === 'yolo';
    const label = info?.inherited ? t('permission_default') : mode ? t('permission_'+mode) : t('chat_permissions');
    button.dataset.permission = mode || 'unknown';
    button.innerHTML = icon(mode || 'ask')+'<span></span>'+icon('down');
    button.querySelector('span').textContent = mode === 'yolo' ? t('yolo_pill_label') : label;
    const title = mode ? t('chat_permissions')+' · '+label : label;
    button.setAttribute('aria-label', title);
    button.setAttribute(button.hasAttribute('data-tooltip') ? 'data-tooltip' : 'title', title);
    button.style.display = S.session?.read_only || S.session?.is_read_only ? 'none' : '';
  }
  async function sync(force=false) {
    const sid = current();
    if (active !== sid) {
      picker?.close();
      active = sid;
      info = null;
      if (sid) S._pendingPermissionMode = null;
      paint();
    } else if (!force) return;
    const mine = ++revision;
    try {
      const data = await read(sid);
      if (mine !== revision || sid !== current()) return;
      info = effective(data, sid);
    } catch (_) {
      if (mine !== revision || sid !== current()) return;
      info = null;
    }
    paint();
  }
  function publish(data, sid) {
    if (sid !== current()) return;
    revision++;
    active = sid;
    info = data;
    if (sid && S.session) S.session.permission_mode = data.mode === 'yolo' ? null : data.mode;
    paint();
  }
  async function open(anchor, session=S.session) {
    const sid = session?.session_id || '';
    const origin = current();
    picker?.close();
    const box = document.createElement('dialog');
    picker = box;
    box.className = 'chat-permissions';
    box.setAttribute('aria-labelledby', 'chatPermissionsTitle');
    box.innerHTML = '<header><h2 id="chatPermissionsTitle"></h2><button type="button" class="cp-close">'+icon('close')+'</button></header>'+
      '<p class="cp-chat"></p><form><fieldset></fieldset><p role="status"></p><button class="cp-save" disabled></button></form>';
    const get = selector => box.querySelector(selector);
    get('h2').textContent = t('permission_title');
    get('.cp-chat').textContent = session?.title || '';
    const close = get('.cp-close'), list = get('fieldset'), save = get('.cp-save');
    const status = get('[role=status]');
    list.setAttribute('aria-label', t('chat_permissions'));
    close.setAttribute('aria-label', t('permission_close'));
    status.textContent = t('permission_wait');
    save.textContent = t('permission_apply');
    let saving = false;
    function place() {
      if (innerWidth <= 560) { box.style.left = box.style.top = ''; return; }
      const r = anchor.getBoundingClientRect();
      const clamp = (x, max) => Math.max(10, Math.min(x, max - 10));
      box.style.left = clamp(r.left, innerWidth-box.offsetWidth)+'px';
      const y = r.bottom+8+box.offsetHeight <= innerHeight-10 ? r.bottom+8 : r.top-box.offsetHeight-8;
      box.style.top = clamp(y, innerHeight-box.offsetHeight)+'px';
    }
    close.onclick = () => box.close();
    box.onclick = e => {
      const r = box.getBoundingClientRect();
      if (e.target === box && (e.clientX<r.left || e.clientX>r.right || e.clientY<r.top || e.clientY>r.bottom)) box.close();
    };
    anchor.setAttribute('aria-expanded','true');
    box.onclose = () => {
      window.removeEventListener('resize',place);
      if (picker === box) {
        picker = null;
        anchor.setAttribute('aria-expanded','false');
        if (anchor.isConnected && origin === current()) anchor.focus({preventScroll:true});
      }
      box.remove();
    };
    document.body.append(box);
    box.showModal();
    place();
    window.addEventListener('resize',place);
    try {
      const result = await read(sid);
      if (!box.open || current() !== origin) return box.close();
      const data = effective(result, sid);
      publish(data, sid);
      const initial = data.inherited ? null : data.mode;
      let selection = initial;
      if (data.inherited) get('h2').textContent += ' · '+t('permission_default');
      const allow = data.can_yolo && !(typeof yoloHiddenForRole === 'function' && yoloHiddenForRole());
      for (const key of modes) {
        if (key === 'yolo' && !allow && data.mode !== key) continue;
        const row = document.createElement('label');
        row.innerHTML = '<input type="radio" name="permission">'+icon(key)+'<span><strong></strong><small></small></span>'+icon('check');
        row.querySelector('strong').textContent = t('permission_'+key);
        row.querySelector('small').textContent = t('permission_'+key+'_hint');
        const input = row.querySelector('input');
        input.value = key;
        input.checked = selection === key;
        input.disabled = !data.editable || (key === 'yolo' && !allow);
        input.onchange = () => {
          selection = key;
          save.disabled = selection === initial;
          save.textContent = t(key === 'yolo' ? 'permission_enable' : 'permission_apply');
          status.textContent = t(allow ? 'permission_rules' : 'permission_locked');
          status.classList.remove('cp-error');
        };
        list.append(row);
      }
      status.textContent = t(!data.editable ? 'permission_readonly' : allow ? 'permission_rules' : 'permission_locked');
      save.hidden = !data.editable;
      place();
      list.querySelector('input:checked')?.focus({preventScroll:true});
      get('form').onsubmit = async event => {
        event.preventDefault();
        if (saving || !selection || save.disabled || current() !== origin) return;
        saving = list.disabled = save.disabled = true;
        try {
          if (sid) {
            const updated = await api(endpoint, {method:'POST', retries:0,
              body:JSON.stringify({session_id:sid, mode:selection})});
            if (!updated.ok || updated.mode !== selection) throw new Error('Permission not saved');
            publish(updated, sid);
          } else {
            S._pendingPermissionMode = selection;
            publish(effective(data, sid), sid);
          }
          box.close();
        } catch (e) {
          if (sid === current()) sync(true);
          status.textContent = t(e.status === 409 ? 'permission_busy' : 'permission_failed');
          status.classList.add('cp-error');
          saving = list.disabled = save.disabled = false;
          place();
        }
      };
    } catch (_) {
      status.textContent = t('permission_error');
      status.classList.add('cp-error');
      save.hidden = true;
      place();
    }
  }
  window.ChatPermissions = {open, sync, icon:icon('ask')};
  window.addEventListener('focus', () => { if (active !== undefined && !picker) sync(true); });
})();
