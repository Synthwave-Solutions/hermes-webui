/* Small-screen views over the same scoped conversations and reports as the main client. */
function bindWatchLibrary({api, show, currentView, sid, hasRun, reply, home, seen, live, finding}) {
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
      const data = await api('sessions?exclude_hidden=1&personal=1&surface=watch');
      if (currentView() !== 'chats' || request !== chatRequest) return;
      sessions = (data.sessions || []).filter(s => validId(s.session_id) && !s.archived);
      drawChats();
    } catch {
      if (request === chatRequest) el('chatList').textContent = 'Chats ophalen mislukt. Open Chats opnieuw.';
    }
  }
  function visibleText(msg) {
    if (!msg || !['user','assistant'].includes(msg.role) || msg._hidden || msg.hidden || msg._partial) return null;
    const parts = Array.isArray(msg.content) ? msg.content.filter(p => p?.type === 'text').map(p => p.text).join('\n') : msg.content;
    if (typeof parts !== 'string') return null;
    return parts.replace(/<think\b[^>]*>[\s\S]*?(?:<\/think>|$)/gi,'').trim();
  }
  function appendDetails(parent, report) {
    if (!report?.details) return;
    const details = document.createElement('details'), summary = document.createElement('summary');
    summary.textContent = report.intro ? 'Taakinformatie' : 'Technische details';
    details.append(summary, document.createTextNode(report.details)); parent.append(details);
  }
  function bubble(msg, content, session) {
    const report = window.SPJobReports?.message(msg, session);
    const item = document.createElement('article');
    item.className = 'bubble' + (msg.role === 'user' ? ' mine' : '');
    const name = document.createElement('small');
    name.textContent = report?.title || (msg.role === 'user' ? 'Jij' : 'Agent');
    const body = document.createElement('span');
    body.textContent = report?.body || content;
    item.append(name, body); appendDetails(item, report);
    return item;
  }
  const timeline = el('timeline'), messages = el('messages');
  let following = true, loading = false, readOnly = true, active = false;
  let lastStamp = '', tailSignature = '', pendingText = '', lastCount = 0;
  const from = new URL(location.href).searchParams.get('from');
  let reading = from!==null && /^\d{1,9}$/.test(from)?Number(from):null;
  let pageEnd=0, unreadTotal=0, awayAt=null;
  function clearReading() {
    reading=null; awayAt=null; el('newer').hidden=true;
    const url=new URL(location.href);
    if(url.searchParams.has('from')){url.searchParams.delete('from');history.replaceState(null,'',url);}
  }
  function jumpLatest() {
    following = true;
    el('latest').hidden = true;
    timeline.scrollTop = timeline.scrollHeight;
    if(reading===null && awayAt===null && lastCount && currentView()==='thread')seen(sid(),lastCount);
  }
  timeline.addEventListener('scroll', () => {
    if (currentView() !== 'thread') return;
    if(reading!==null && !loading && !document.hidden){
      const bottom=timeline.getBoundingClientRect().bottom;
      const visible=Array.from(messages.children).filter(n=>n.getBoundingClientRect().bottom<=bottom+1);
      if(visible.length)seen(sid(),Math.min(pageEnd,Number(visible[visible.length-1].dataset.index)+1));
    }
    following = timeline.scrollHeight - timeline.scrollTop - timeline.clientHeight < 18;
    el('latest').hidden = following && reading===null;
    if(following && reading===null && awayAt===null && lastCount)seen(sid(),lastCount);
  }, {passive:true});
  el('latest').onclick = () => {
    if(reading===null){jumpLatest();return;}
    clearReading();thread();
  };
  el('newer').onclick=()=>{if(!loading && reading!==null){seen(sid(),pageEnd);readPage(pageEnd);}};
  document.addEventListener('visibilitychange',()=>{
    if(document.hidden && currentView()==='thread' && following && reading===null && !loading)awayAt=lastCount;
  });
  function updateControls() {
    el('reply').disabled = readOnly || active || hasRun();
    el('threadWork').hidden = !hasRun();
  }
  function renderPending() {
    const question = el('pendingQuestion');
    const last = messages.lastElementChild;
    const duplicate = last?.classList.contains('mine') && last.lastChild.textContent === pendingText;
    question.hidden = !pendingText || duplicate;
    if (!question.hidden) question.querySelector('span').textContent = pendingText;
  }
  function applyPage(session, mode) {
    const older = mode === 'older';
    const start = Number(session._messages_offset) || 0;
    const rows = session.messages || [];
    const total = Number(session.message_count) || start + rows.length;
    const visible = rows.map(visibleText);
    const signature = JSON.stringify([start, visible.map((text, i) => text ? [rows[i].role, text] : null)]);
    const pinned = following;
    const oldHeight = timeline.scrollHeight, oldTop = timeline.scrollTop;
    readOnly = !!session.read_only;
    el('threadName').textContent = session.title || 'Gesprek';
    if (!older && typeof session.pending_user_message === 'string' && session.pending_user_message.trim())
      pendingText = session.pending_user_message.trim();
    if (older || signature !== tailSignature) {
      const fragment = document.createDocumentFragment();
      rows.forEach((msg, i) => {
        if (!visible[i]) return;
        const item = bubble(msg, visible[i], session);
        item.dataset.index = String(start+i);
        fragment.append(item);
      });
      if (older) {
        messages.prepend(fragment);
        offset = start;
      } else {
        const reset = mode === 'initial' || total < lastCount || start > lastCount;
        if (reset) messages.replaceChildren();
        else for (const child of Array.from(messages.children)) {
          if (Number(child.dataset.index) >= start) child.remove();
        }
        messages.append(fragment);
        offset = reset ? start : Math.min(offset,start);
        lastCount = total;
        tailSignature = signature;
      }
      el('older').hidden = offset <= 0;
    }
    renderPending();
    updateControls();
    if (older) timeline.scrollTop = oldTop + timeline.scrollHeight - oldHeight;
    else if (pinned && reading===null && awayAt===null) jumpLatest();
  }
  async function loadPage(mode) {
    const id = sid(), request = threadRequest;
    loading = true;
    el('older').disabled = true;
    try {
      let query = 'session?session_id=' + encodeURIComponent(id) + '&messages=1&msg_limit=8&resolve_model=0';
      if (mode === 'unread') query += '&msg_before=' + (reading+8);
      if (mode === 'older') query += '&msg_before=' + offset;
      const {session} = await api(query);
      if (request !== threadRequest || currentView() !== 'thread' || sid() !== id) return false;
      if(mode==='initial'||mode==='unread') active = !!(session.active_stream_id || hasRun());
      if(mode==='unread'){
        const returnedEnd=(Number(session._messages_offset)||0)+(session.messages||[]).length;
        unreadTotal=Number(session.message_count)||returnedEnd;
        pageEnd=Math.min(unreadTotal,Math.max(returnedEnd,reading+8));
        tailSignature='';
        applyPage(session,'initial');
        el('newer').hidden=pageEnd>=unreadTotal;
        el('latest').hidden=false;
        const target=Array.from(messages.children).find(n=>Number(n.dataset.index)>=reading);
        if(target){target.classList.add('unread-start');timeline.scrollTop+=target.getBoundingClientRect().top-timeline.getBoundingClientRect().top;}
        else if(!el('newer').hidden)el('newer').scrollIntoView({block:'nearest'});
      }else applyPage(session, mode);
      if(mode==='initial'||mode==='unread')live(session.active_stream_id);
      return true;
    } catch (error) {
      if (request !== threadRequest || currentView() !== 'thread' || sid() !== id) return false;
      throw error;
    } finally {
      if (request === threadRequest) { loading = false; el('older').disabled = false; }
    }
  }
  async function readPage(cursor) {
    reading=cursor;following=false;
    try {
      if(await loadPage('unread'))el('threadHint').textContent=pageEnd<unreadTotal?'Lees verder met Volgende berichten.':'';
    }catch(e){threadError(e);}
  }
  function threadError(error) {
    if(currentView() !== 'thread') return;
    if ([401,403,404].includes(error.status)) {
      ++threadRequest; loading = active = false; readOnly = true; lastStamp = tailSignature = '';
      messages.replaceChildren(); pendingText = ''; renderPending();
      el('liveReply').hidden = el('older').hidden = true;
      el('replyText').textContent = ''; el('latest').hidden = true;
      el('threadName').textContent = 'Gesprek';
      updateControls();
      el('threadHint').textContent = 'Dit gesprek is niet beschikbaar.';
    } else el('threadHint').textContent = 'Verbinding herstellen…';
  }
  async function thread(older = false, sent = '') {
    if (!validId(sid())) return chats();
    if (older && (loading || !offset)) return;
    if (!older) {
      ++threadRequest; loading = false; active = hasRun(); readOnly = true;
      offset = lastCount = 0; following = true;
      lastStamp = tailSignature = ''; pendingText = sent;
      show('thread'); messages.replaceChildren(); el('replyText').textContent = '';
      el('older').hidden = el('liveReply').hidden = el('latest').hidden = true;
      el('threadHint').textContent = 'Gesprek ophalen…';
      updateControls(); renderPending();
    }
    const request = threadRequest;
    if(!older && reading!==null){await readPage(reading);return;}
    try {
      if (await loadPage(older?'older':'initial') && !older) {
        el('threadHint').textContent = active?'Aan het werk…':messages.childElementCount?'':'Nog geen berichten.';
        if (following) jumpLatest();
      }
    } catch (e) { if (request === threadRequest) threadError(e); }
  }
  function preview(value){
    if(currentView()!=='thread'||reading!==null)return;
    const text=el('replyText');
    if(text.textContent!==value){text.textContent=value;if(following)jumpLatest();}
    el('liveReply').hidden=!value;
  }
  async function updateThread(status, pushed=()=>null) {
    if (currentView() !== 'thread' || loading) return;
    live(status.active_stream_id);
    if (reading!==null) {active=!!(status.agent_running || status.active_stream_id || status.delegation_pending);updateControls();return;}
    if (awayAt!==null) {
      if (Number(status.message_count)>awayAt) {const start=awayAt;awayAt=null;await readPage(start);return;}
      awayAt=null;
    }
    const p = status.progress || {};
    const stamp = JSON.stringify([status.message_count,status.updated_at,status.active_stream_id,p.run_id,p.status,status.delegation_pending]);
    if (lastStamp !== stamp) {
      if (!await loadPage('tail')) return;
      lastStamp = stamp;
    }
    const pinned = following;
    active = !!(status.agent_running || status.active_stream_id || status.delegation_pending || status.watch_run?.state==='pending' || ['queued','running'].includes(p.status));
    const preview = active ? (pushed() ?? status.watch_text ?? '') : '';
    const text = el('replyText');
    if (text.textContent !== preview) text.textContent = preview;
    el('liveReply').hidden = !preview;
    if (!active) pendingText = '';
    renderPending();
    const hint = p.status === 'waiting' ? 'Actie nodig in dit gesprek.' :
      p.status === 'failed' || status.watch_run?.state === 'failed' ? 'De opdracht is niet afgerond.' :
      ['canceled','cancelled'].includes(p.status) ? 'De opdracht is gestopt.' :
      active ? (preview ? 'Agent schrijft…' : 'Aan het werk…') :
      messages.childElementCount ? '' : 'Nog geen berichten.';
    if (el('threadHint').textContent !== hint) el('threadHint').textContent = hint;
    updateControls();
    if (pinned) jumpLatest();
  }
  async function refreshHistory() {
    // A conversation imported from another client may have history without a WebUI run.
    if (currentView() !== 'thread' || loading || reading!==null || !await loadPage('tail')) return;
    settleThread();
    el('threadHint').textContent = messages.childElementCount ? '' : 'Nog geen berichten.';
    if (following) jumpLatest();
  }
  function settleThread(session) {
    if (currentView() !== 'thread') return;
    pendingText = ''; active = false;
    el('liveReply').hidden=true; el('replyText').textContent='';
    if (session && reading===null) {
      ++threadRequest; loading = false; el('older').disabled = false;
      applyPage(session,'tail'); el('threadHint').textContent='';
      if (following) jumpLatest();
    }
    updateControls(); renderPending();
  }
  let inboxSignature = null;
  async function inbox(refresh = false) {
    if (!refresh) {
      show('inbox');
      el('inboxPreferences').open = false;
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
        const report = window.SPJobReports?.result(f.body, f);
        const body = report?.body || f.body;
        const item = row(body || 'Nieuwe update', source);
        item.dataset.delivery = f.session_id + '/' + f.at;
        if (previous && !previous.has(item.dataset.delivery)) item.classList.add('new-finding');
        item.onclick = () => {
          show('finding');finding(f);
          el('findingBot').textContent = f.bot || type;
          el('findingAt').textContent = [type, date(f.at)].filter(Boolean).join(' · ');
          el('findingBody').textContent = body; appendDetails(el('findingBody'), report);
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
  return {threadUrl, thread, inbox, preview, updateThread, settleThread, threadError, refreshHistory};
}
