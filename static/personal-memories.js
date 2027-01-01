/* Person-owned memories. All untrusted content goes through textContent/value. */
const _pmT = (typeof window !== 'undefined' && typeof window.spT === 'function') ? (...a) => window.spT(...a) : (k, fb, ...a) => String(fb).replace(/\{(\d+)\}/g, (m, i) => (i in a ? String(a[i]) : m));
window.PersonalMemories = (() => {
  let generation = 0;
  function render(body, options) {
    const context = options.context();
    const company = options.section === 'company';
    const section = company ? 'company' : 'mnemosyne';
    const gen = ++generation;
    let request = 0, offset = 0, query = '';
    const root = document.createElement('div');
    root.className = 'main-view-content personal-memories';
    body.replaceChildren(root);
    const live = () => gen === generation && context === options.context() && options.active() && root.parentNode === body;
    const make = (tag, text, parent = root) => {
      const element = document.createElement(tag);
      if (text) element.textContent = text;
      parent.appendChild(element);
      return element;
    };
    make('p', company ? _pmT('mem_intro_company','All bots can use this company knowledge. Only admins can change it. Your edits are kept when topics are merged automatically, and deleted topics stay deleted.') : _pmT('mem_intro_personal','Only you can see and edit these memories. Each bot has its own memory for you. Private chats with the same bot share memory; shared-chat memories stay within that chat and bot.'));
    if (!company && options.sessionId) {
      const block = make('details');
      block.hidden = true;
      make('summary', 'Leeractiviteit en werkwijzen', block);
      const note = make('p', '', block);
      note.setAttribute('role','status');
      const area = make('div','',block);
      let busy = false;
      async function refresh(change) {
        if (busy || !live()) return;
        busy = true;
        const id = options.sessionId;
        try {
          if (change) await options.api('/api/memory/write', {method:'POST', body:JSON.stringify({...change,section:'learning',session_id:id})});
          const response = await options.api('/api/memory?' + new URLSearchParams({section:'learning',session_id:id}));
          if (!live() || id !== options.sessionId || !Array.isArray(response.scopes)) return;
          block.hidden = false;
          area.replaceChildren();
          note.textContent = response.scopes.some(s=>s.kind==='project') ? 'Alleen voor dit project. Gedeelde voorstellen vereisen goedkeuring van de eigenaar.' : 'Persoonlijke voorkeuren gelden voor al je bots. Voorstellen zijn zichtbaar voor de beoordelaar. Deel geen klantgegevens. Indexering duurt enkele minuten.';
          const drafts = new Map();
          for (const scope of response.scopes) {
            const box = make('article','',area);
            box.className = 'notes-source-card';
            make('strong',scope.label,box);
            if (scope.activity) {
              const labels = {completed:'zonder gemeten uitkomst', success:'geslaagde laatste stap', failed:'mislukte laatste stap', recovered:'hersteld'};
              const counts = Object.entries(scope.activity).map(([k,n])=>n+' '+labels[k]);
              make('p', counts.length ? 'Laatste 30 dagen · '+counts.join(' · ') : 'Nog geen gemeten activiteit in de afgelopen 30 dagen.', box).className='memory-detail-mtime';
            }
            for (const row of scope.items) {
              make('p',(row.status === 'approved' ? 'Actief · ' : 'Ter beoordeling · ') + row.content,box);
              if (row.updated) {
                const origins = {pattern:'Automatisch patroon',decision:'Projectbesluit',correction:'Correctie',manual:'Handmatig'};
                const info = [origins[row.origin], new Date(row.updated*1000).toLocaleString()];
                if (row.observations) info.push(row.observations+' keer waargenomen');
                info.push(row.positive+' bruikbaar',row.negative+' onjuist');
                make('p',info.join(' · '),box).className='memory-detail-mtime';
              }
              const action = (label,operation) => {
                const b = make('button',label,box);
                b.type='button'; b.className='btn-secondary';
                b.onclick=async()=>{if (operation==='withdraw' && !await options.confirm()) return;
                  if (live()) refresh({operation,scope:scope.kind,id:row.id});};
              };
              if (row.status==='proposed' && scope.can_approve) action('Goedkeuren','approve');
              if (row.status==='approved') { action('Bruikbaar','success'); action('Onjuist','failure'); }
              if (scope.can_approve || row.mine) action('Intrekken','withdraw');
              const targets = response.scopes.filter(t=>t.kind!==scope.kind && ['bot','team','department'].includes(t.kind));
              if (targets.length && row.status==='approved' && (scope.can_approve || row.mine)) {
                const line=make('div','',box);
                const destination=make('select','',line);
                destination.style.maxWidth='100%';
                destination.setAttribute('aria-label','Voorstel voor');
                targets.forEach(t=>destination.add(new Option(t.label,t.kind)));
                const prepare=make('button','Voorstel voorbereiden',line);
                prepare.type='button'; prepare.className='btn-secondary';
                prepare.onclick=()=>{
                  if (!live()) return;
                  const field=drafts.get(destination.value);
                  if (!field.value.trim()) field.value=row.content;
                  note.textContent='Controleer de tekst en verwijder persoonlijke details voor je het voorstel indient.';
                  field.focus();
                };
              }
            }
            const editor = make('form','',box);
            const field = make('textarea','',editor);
            drafts.set(scope.kind,field);
            field.required=true; field.minLength=8; field.maxLength=1600;
            field.setAttribute('aria-label',scope.label);
            field.style.cssText='display:block;width:100%;margin:8px 0';
            make('button',scope.kind==='user'?'Voorkeur opslaan':scope.kind==='project'?'Projectkennis toevoegen':'Werkwijze voorstellen',editor).className='btn-secondary';
            editor.onsubmit=e=>{e.preventDefault();refresh({scope:scope.kind,operation:'submit',content:field.value});};
          }
        } catch (e) { if(live() && change) note.textContent='Opslaan mislukt. Controleer de tekst en je rechten.'; }
        finally { busy=false; }
      }
      queueMicrotask(()=>refresh());
    }
    const form = make('form');
    form.style.cssText = 'display:flex;gap:8px;flex-wrap:wrap;margin-bottom:16px';
    const search = make('input', '', form);
    search.type = 'search'; search.placeholder = _pmT('mem_search_placeholder','Search memories'); search.setAttribute('aria-label', _pmT('mem_search_placeholder','Search memories'));
    search.style.cssText = 'flex:1;min-width:120px';
    const submit = make('button', _pmT('mem_search','Search'), form); submit.className = 'btn-secondary';
    const status = make('p'); status.setAttribute('role', 'status');
    const list = make('div');
    const pages = make('div'); pages.style.cssText = 'display:flex;gap:8px;margin-top:12px';
    const prev = make('button', _pmT('mem_previous','Previous'), pages), next = make('button', _pmT('mem_next','Next'), pages);
    prev.className = next.className = 'btn-secondary';
    prev.onclick = () => { offset = Math.max(0, offset - 50); load(); };
    next.onclick = () => { offset += 50; load(); };
    form.onsubmit = e => { e.preventDefault(); query = search.value; offset = 0; load(); };
    async function load() {
      const seq = ++request;
      status.textContent = _pmT('mem_loading','Loading memories…'); list.replaceChildren(); prev.disabled = next.disabled = true;
      try {
        const params = new URLSearchParams({section, q:query, offset:String(offset), session_id:options.sessionId});
        const data = await options.api('/api/memory?' + params);
        if (!live() || seq !== request) return;
        status.textContent = data.total ? _pmT('mem_count','{0} saved memories',data.total) : _pmT('mem_empty','No memories yet. They appear here by themselves after finished chats.');
        if (company) {
          const state = data.consolidation || {};
          status.textContent = _pmT('mem_company_count','{0} company memories · {1} sources waiting',data.total,state.pending || 0);
          if (state.last_success) status.textContent += _pmT('mem_last_consolidated',' · Last merged: ') + new Date(state.last_success).toLocaleString();
          if (state.last_error) status.textContent += _pmT('mem_retry',' · Merging will be retried ({0})',state.last_error);
        }
        for (const item of data.items) card(item);
        prev.disabled = offset === 0; next.disabled = offset + data.limit >= data.total;
      } catch (err) {
        if (live() && seq === request) status.textContent = _pmT('mem_load_failed','Could not load memories: ') + err.message;
      }
    }
    function card(item) {
      const article = make('article', '', list); article.className = 'notes-source-card';
      const meta = make('p', '', article); meta.className = 'memory-detail-mtime';
      meta.textContent = company ? `${item.category} · ${_pmT('mem_sources','{0} sources',item.sources)} · ${item.manual ? _pmT('mem_admin_protected','Protected by an admin') : _pmT('mem_auto','Merged automatically')}` : `${item.bot ? 'Bot '+item.bot+' · ' : ''}${item.scope === 'private project' ? _pmT('project_private_chats','My private conversations') : item.scope === 'private' ? _pmT('mem_private','Private chats') : _pmT('mem_shared_only','Only in a shared chat')} · ${new Date(item.timestamp).toLocaleString()}`;
      const content = make('p', item.content, article); content.style.cssText = 'white-space:pre-wrap;overflow-wrap:anywhere';
      const controls = make('div', '', article); controls.style.cssText = 'display:flex;gap:8px;flex-wrap:wrap';
      const edit = make('button', _pmT('mem_edit','Edit'), controls), del = make('button', _pmT('mem_delete','Delete'), controls);
      edit.className = del.className = 'btn-secondary';
      const error = make('p', '', article); error.setAttribute('role', 'alert');
      async function write(operation, value) {
        if (!live()) return false;
        try {
          await options.api('/api/memory/write', {method:'POST', body:JSON.stringify({
            section, session_id:options.sessionId, bank:item.bank, id:item.id,
            revision:item.revision, operation, ...(operation === 'edit' ? {content:value} : {})
          })});
          if (live()) await load();
          return true;
        } catch (err) { if (live()) error.textContent = err.message; return false; }
      }
      del.onclick = async () => {
        if (!await options.confirm() || !live()) return;
        del.disabled = edit.disabled = true;
        if (!await write('delete')) del.disabled = edit.disabled = false;
      };
      edit.onclick = () => {
        content.hidden = controls.hidden = true;
        const editor = make('form', '', article);
        const input = make('textarea', '', editor); input.value = item.content; input.maxLength = 16000;
        input.setAttribute('aria-label', _pmT('mem_content','Memory')); input.rows = 6;
        input.style.cssText = 'width:100%;box-sizing:border-box;margin-bottom:8px';
        const save = make('button', _pmT('mem_save','Save'), editor); save.className = 'btn-primary';
        const cancel = make('button', _pmT('mem_cancel','Cancel'), editor); cancel.type = 'button'; cancel.className = 'btn-secondary';
        cancel.onclick = () => { editor.remove(); content.hidden = controls.hidden = false; edit.focus(); };
        editor.onsubmit = async e => {
          e.preventDefault(); if (!input.value.trim()) { error.textContent = _pmT('mem_enter_first','Type a memory first.'); return; }
          save.disabled = cancel.disabled = true;
          if (!await write('edit', input.value)) save.disabled = cancel.disabled = false;
        };
        input.focus();
      };
    }
    load();
  }
  return {render};
})();
