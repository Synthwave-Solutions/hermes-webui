/* Small-screen views over the same scoped conversations and reports as the main client. */
function bindWatchLibrary({api, show, currentView, sid, reply, home}) {
  const el = id => document.getElementById(id);
  const threadUrl = id => {
    const url = new URL('session/' + encodeURIComponent(id), document.baseURI);
    url.searchParams.set('watch', '1');
    url.searchParams.set('view', 'chat');
    return url.href;
  };
  const validId = id => typeof id === 'string' && /^[\w.-]+$/.test(id) && !['.', '..'].includes(id);
  function date(at) {
    if (!at) return '';
    const stamp = typeof at === 'number' && at < 1e12 ? at * 1000 : at;
    const d = new Date(stamp);
    if (Number.isNaN(d.getTime())) return '';
    const today = d.toDateString() === new Date().toDateString();
    return d.toLocaleString('nl-NL', today ? {hour:'2-digit', minute:'2-digit'} : {day:'numeric', month:'short'});
  }
  function row(title, detail, link) {
    const r = document.createElement(link ? 'a' : 'button');
    r.className = 'row';
    if (link) r.href = link;
    const label = document.createElement('strong');
    label.textContent = title;
    const small = document.createElement('small');
    small.textContent = detail;
    r.append(label, small);
    return r;
  }
  let sessions = [], count = 10, chatRequest = 0, inboxRequest = 0, threadRequest = 0, offset = 0;
  function drawChats() {
    const term = el('chatSearch').value.trim().toLocaleLowerCase('nl');
    const rows = sessions.filter(s => (s.title || 'Gesprek').toLocaleLowerCase('nl').includes(term));
    const list = el('chatList');
    list.replaceChildren(...rows.slice(0, count).map(s => row(s.title || 'Gesprek', date(s.updated_at || s.created_at), threadUrl(s.session_id))));
    if (!rows.length) list.textContent = term ? 'Geen chat gevonden.' : 'Je hebt nog geen chats.';
    el('moreChats').hidden = rows.length <= count;
  }
  async function chats() {
    show('chats');
    const request = ++chatRequest;
    el('chatList').textContent = 'Chats ophalen…';
    el('moreChats').hidden = true;
    try {
      const data = await api('sessions?exclude_hidden=1&personal=1');
      if (currentView() !== 'chats' || request !== chatRequest) return;
      sessions = (data.sessions || []).filter(s => validId(s.session_id) && !s.archived);
      drawChats();
    } catch {
      if (request === chatRequest) el('chatList').textContent = 'Chats ophalen mislukt. Open Chats opnieuw.';
    }
  }
  function bubble(msg) {
    if (!['user','assistant'].includes(msg.role) || msg._hidden || msg.hidden || msg._partial) return null;
    const parts = Array.isArray(msg.content) ? msg.content.filter(p => p?.type === 'text').map(p => p.text).join('\n') : msg.content;
    if (typeof parts !== 'string') return null;
    const content = parts.replace(/<think\b[^>]*>[\s\S]*?(?:<\/think>|$)/gi,'').trim();
    if (!content) return null;
    const item = document.createElement('article');
    item.className = 'bubble' + (msg.role === 'user' ? ' mine' : '');
    const name = document.createElement('small');
    name.textContent = msg.role === 'user' ? 'Jij' : 'Agent';
    item.append(name, document.createTextNode(content));
    return item;
  }
  async function thread(older = false) {
    const id = sid();
    if (!validId(id)) return chats();
    const request = ++threadRequest;
    if (!older) {
      show('thread');
      offset = 0;
      el('messages').textContent = 'Gesprek ophalen…';
      el('reply').disabled = true;
      el('older').hidden = true;
    }
    el('older').disabled = true;
    try {
      const query = 'session?session_id=' + encodeURIComponent(id) + '&messages=1&msg_limit=8&resolve_model=0';
      const {session} = await api(query + (older ? '&msg_before=' + offset : ''));
      if (request !== threadRequest || currentView() !== 'thread' || sid() !== id) return;
      el('threadName').textContent = session.title || 'Gesprek';
      el('reply').disabled = !!session.read_only;
      const items = (session.messages || []).map(bubble).filter(Boolean);
      const list = el('messages');
      if (!older) list.replaceChildren();
      // The newest exchange is reachable immediately; earlier pages follow in reading order.
      list.append(...items.reverse());
      if (!list.childElementCount) list.textContent = 'Nog geen berichten.';
      offset = Number(session._messages_offset) || 0;
      el('older').hidden = !session._messages_truncated || !offset;
      el('older').disabled = false;
    } catch {
      if (request !== threadRequest) return;
      el('feedback').textContent = 'Dit gesprek kon niet worden opgehaald.';
      if (!older) el('messages').replaceChildren();
      el('older').disabled = false;
    }
  }
  let inboxSignature = null;
  async function inbox(refresh = false) {
    if (!refresh) {
      show('inbox');
      el('inboxList').textContent = 'Updates ophalen…';
      inboxSignature = null;
      pushStatus();
    }
    const request = ++inboxRequest;
    try {
      const {findings} = await api('me/findings?surface=watch');
      if (request !== inboxRequest || currentView() !== 'inbox') return;
      const signature = JSON.stringify(findings);
      if (signature === inboxSignature) return;
      const list = el('inboxList');
      const previous = inboxSignature === null ? null : new Set(Array.from(list.children, item => item.dataset.delivery));
      inboxSignature = signature;
      list.replaceChildren();
      for (const f of findings || []) {
        if (!validId(f.session_id)) continue;
        const type = f.kind === 'task' ? 'Taak' : 'Scout';
        const source = [type, f.bot, date(f.at)].filter(Boolean).join(' · ');
        const item = row(f.body || 'Nieuwe update', source);
        item.dataset.delivery = f.session_id + '/' + f.at;
        if (previous && !previous.has(item.dataset.delivery)) item.classList.add('new-finding');
        item.onclick = () => {
          show('finding');
          el('findingBot').textContent = f.bot || type;
          el('findingAt').textContent = [type, date(f.at)].filter(Boolean).join(' · ');
          el('findingBody').textContent = f.body;
          el('findingChat').href = threadUrl(f.session_id);
        };
        list.append(item);
      }
      if (!list.childElementCount) list.textContent = 'Nog geen updates van je scouts of taken.';
    } catch {
      if (request === inboxRequest && inboxSignature === null) el('inboxList').textContent = 'Meldingen ophalen mislukt. Open Meldingen opnieuw.';
    }
  }
  const supported = window.isSecureContext && 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window;
  const scope = new URL('static/watch-device/', document.baseURI).href;
  let enabled = false, pushBusy = false, pushRequest = 0;
  async function pushInfo(endpoint) {
    return api('me/watch-push', {headers: endpoint ? {'X-Watch-Endpoint':endpoint} : {}});
  }
  function pushLabel(value) {
    enabled = value;
    el('pushToggle').textContent = 'Polsmeldingen';
    el('pushToggle').setAttribute('aria-pressed', String(value));
  }
  async function pushStatus() {
    if (pushBusy) return;
    const request = ++pushRequest;
    const button = el('pushToggle'), hint = el('pushHint');
    button.hidden = true;
    if (!supported) { hint.textContent = 'Voor polsmeldingen: open deze pagina op je telefoon en zet browsermeldingen aan in Galaxy Wearable.'; return; }
    if (Notification.permission === 'denied') { hint.textContent = 'Sta meldingen toe in de browserinstellingen.'; return; }
    try {
      const reg = await navigator.serviceWorker.getRegistration(scope);
      const sub = reg?.scope === scope && await reg.pushManager.getSubscription();
      const data = await pushInfo(sub?.endpoint);
      if (request !== pushRequest) return;
      pushLabel(!!sub && data.enabled);
      button.hidden = false;
      hint.textContent = '';
    } catch { if (request === pushRequest) hint.textContent = 'Polsmeldingen zijn nu niet beschikbaar.'; }
  }
  el('pushToggle').onclick = async () => {
    if (pushBusy) return;
    pushBusy = true;
    ++pushRequest;
    const button = el('pushToggle'), hint = el('pushHint');
    button.disabled = true;
    try {
      if (!enabled && await Notification.requestPermission() !== 'granted') {
        hint.textContent = 'Voor polsmeldingen heeft de browser toestemming nodig.';
        return;
      }
      const reg = await navigator.serviceWorker.register(new URL('static/watch-notify.js', document.baseURI), {scope});
      if (!reg.active) {
        await new Promise((resolve, reject) => {
          const worker = reg.installing || reg.waiting;
          if (!worker) return reject(new Error());
          const limit = setTimeout(() => reject(new Error()), 12000);
          function changed() {
            if (!['activated','redundant'].includes(worker.state)) return;
            clearTimeout(limit);
            worker.removeEventListener('statechange', changed);
            if (worker.state === 'activated') resolve(); else reject(new Error());
          }
          worker.addEventListener('statechange', changed); changed();
        });
      }
      let sub = await reg.pushManager.getSubscription();
      if (enabled) {
        if (sub) {
          await api('me/watch-push', {body:{endpoint:sub.endpoint, enabled:false}});
          await sub.unsubscribe();
        }
        pushLabel(false);
      } else {
        const data = await pushInfo(sub?.endpoint);
        if (sub && !data.enabled) { await sub.unsubscribe(); sub = null; }
        const key = Uint8Array.from(atob(data.public_key.replace(/-/g,'+').replace(/_/g,'/')), c => c.charCodeAt(0));
        sub = sub || await reg.pushManager.subscribe({userVisibleOnly:true, applicationServerKey:key});
        await api('me/watch-push', {body:{endpoint:sub.endpoint, enabled:true}});
        pushLabel(true);
      }
      hint.textContent = enabled ? 'Polsmeldingen staan aan.' : 'Polsmeldingen staan uit.';
    } catch {
      hint.textContent = 'Wijzigen is niet gelukt. Open Meldingen opnieuw om de instelling te controleren.';
    } finally { pushBusy = false; button.disabled = false; }
  };
  el('chatSearch').oninput = () => { count = 10; drawChats(); };
  el('moreChats').onclick = () => { count += 10; drawChats(); };
  el('showChats').onclick = el('backChats').onclick = chats;
  el('reply').onclick = reply;
  el('older').onclick = () => thread(true);
  el('showInbox').onclick = el('backInbox').onclick = () => inbox();
  for (const b of document.querySelectorAll('.goHome')) b.onclick = home;
  const refresh = () => { if (!document.hidden && currentView() === 'inbox') inbox(true); };
  document.addEventListener('visibilitychange', refresh);
  setInterval(refresh, 60000);
  return {threadUrl, thread, inbox};
}
