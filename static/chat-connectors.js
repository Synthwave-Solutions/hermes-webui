/* The account connection and the current person's selection for this chat have separate owners. */
(() => {
  const dialog = document.getElementById('chatConnectorsDialog');
  const trigger = document.getElementById('chatConnectorsButton');
  const search = document.getElementById('chatConnectorsSearch');
  const list = document.getElementById('chatConnectorsList');
  const notice = document.getElementById('chatConnectorsStatus');
  const sources = ['nango', 'hosted', 'mcp', 'cli', 'profile_api'];
  const sourceLabel = source => ({nango:'Nango', mcp:'MCP', cli:'CLI', profile_api:'API'}[source] || t('chat_connect_hosted'));
  const filters = document.getElementById('chatConnectorsKinds');
  const pageSize = 60;
  let kind = 'all', limit = pageSize;
  let sessionId = '', generation = 0;
  const catalogs = new Map();
  const failures = new Set();
  const loadVersions = new Map();
  const pending = new Set();
  const accountChoices = new Map();
  const current = () => dialog.open && sessionId === S.session?.session_id;
  const element = (tag, text) => {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    return node;
  };

  // Product names are shared across interfaces, while each switch addresses one source/key.
  const aliases = {
    gh:'github', 'github-pat':'github', ntn:'notion', 'notion-werk':'notion',
    az:'azure', azctx:'azure', 'azure-sandbox':'azure', chromium:'chrome', 'chromium-browser':'chrome',
    'n8n-cloud':'n8n', 'n8n-manager':'n8n', n8nac:'n8n', 'obsidian-fs':'obsidian',
    gcloud:'googlecloud', gcloudctx:'googlecloud', 'gcloud-reauth':'googlecloud', bq:'googlecloud', gsutil:'googlecloud',
    gws:'google', 'gws-hermes':'google', gchat:'google-chat', 'gdrive-dwd':'google-drive',
    kubectl:'kubernetes', 'linkedin-carousel':'linkedin', sqlcmd:'microsoftsqlserver', node:'nodejs', npx:'npm',
    psql:'postgresql', 'pg-dump':'postgresql', 'py.test':'pytest', python3:'python', 'python3.11':'python', pip3:'python',
    sqlite3:'sqlite', scp:'ssh', 'attio-api':'attio', 'mailchimp-api-key':'mailchimp', 'twenty-crm':'twenty',
    gptimg:'openai', 'synthpulse-office':'synthwave',
    'synthwave-docx':'synthwave', 'synthwave-pptx':'synthwave', 'synthwave-dashboard':'synthwave',
  };
  const localBrands = new Set('github notion omniroute blender azure chrome docker git googlecloud kubernetes linkedin microsoftsqlserver nodejs npm playwright postgresql pytest python sqlite ssh terraform tmux'.split(' '));
  const installedAppIcons = new Set('designcraft effectcraft filmcraft lightcraft pdfcraft photocraft soundcraft vectorcraft better-trading-agents'.split(' '));
  const failedLogos = new Set();
  function brandKey(key) {
    const slug = key.toLowerCase().replace(/^(custom|toolset):/, '').replace(/_/g, '-').replace(/-(mcp|cli)$/, '');
    return aliases[slug] || slug;
  }
  function catalogLogo(value) {
    if (typeof value !== 'string') return '';
    if (/^\/api\/integrations\/logo\/[a-z0-9._%-]+$/i.test(value)) return value;
    if (/^https:\/\/logos\.composio\.dev\/api\/[a-z0-9_-]+$/i.test(value)) return value;
    return '';
  }
  function brandTile(row, brandLogos) {
    const tile = element('span');
    tile.className = 'chat-connector-brand';
    tile.setAttribute('aria-hidden','true');
    const key = brandKey(row.key);
    const short = row.name.split(/[\s_:-]+/).filter(Boolean);
    tile.textContent = (short.length > 1 ? short[0][0] + short[1][0] : row.name.slice(0,2)).toUpperCase();
    let local = '';
    if (localBrands.has(key)) local = 'static/connector-brands/'+key+'.svg';
    else if (installedAppIcons.has(key)) local = 'static/connector-brands/'+key+'.png';
    else if (key === 'synthwave') local = 'static/synthwave-symbol.png';
    const candidates = [...new Set([local, catalogLogo(row.logo), brandLogos.get(key)])].filter(Boolean);
    function load() {
      const url = candidates.shift();
      if (!url) return;
      if (failedLogos.has(url)) {load(); return;}
      const img = element('img');
      img.alt = ''; img.loading = 'lazy'; img.referrerPolicy = 'no-referrer';
      img.onerror = () => {failedLogos.add(url); img.remove(); load();};
      img.src = url; tile.append(img);
    }
    load();
    return tile;
  }

  function chatSwitch(row, pendingKey) {
    const toggle = element('button');
    toggle.type='button'; toggle.className='chat-connector-toggle';
    toggle.setAttribute('role','switch');
    toggle.setAttribute('aria-checked',String(row.selected));
    toggle.setAttribute('aria-label',row.name+' · '+sourceLabel(row.source)+' · '+t('chat_connect_selection'));
    const waiting = row.available === false || (!row.managed && !row.connected);
    toggle.classList.toggle('chat-connector-waiting', waiting);
    toggle.title = t(!row.selected ? 'chat_connect_off' : waiting ? 'chat_connect_when_available' : 'chat_connect_on');
    toggle.disabled = pending.has(pendingKey) || row.project_enabled===false;
    toggle.onclick = async () => {
      const sid = sessionId, g = generation;
      pending.add(pendingKey); toggle.disabled=true;
      try {
        await api('/api/session/connectors',{method:'POST',body:JSON.stringify({session_id:sid,source:row.source,key:row.key,enabled:!row.selected})});
        if (sid!==sessionId || !current()) return;
        if (g !== generation) await loadSource(row.source, generation);
        if (sid!==sessionId || !current()) return;
        const stored=catalogs.get(row.source)?.connectors.find(entry=>entry.key===row.key);
        if (stored) stored.chat_enabled=stored.selected=!row.selected;
        notice.textContent=t('chat_connect_saved');
      } catch (_) { if (sid===sessionId && current()) notice.textContent=t('chat_connect_failed'); }
      finally {
        pending.delete(pendingKey);
        if (sid===sessionId && current()) {
          render();
          for (const btn of list.querySelectorAll('[role=switch]')) {
            if (btn.getAttribute('aria-label')===toggle.getAttribute('aria-label')) {btn.focus({preventScroll:true});break;}
          }
        }
      }
    };
    return toggle;
  }

  function render() {
    if (!current()) return;
    const query = search.value.trim().toLocaleLowerCase();
    const rows = [];
    const brandLogos = new Map();
    const counts = {all:0, mcp:0, cli:0, api:0};
    for (const [source, data] of catalogs) {
      for (const row of data.connectors) {
        const logo = catalogLogo(row.logo);
        if (logo && (!brandLogos.has(brandKey(row.key)) || source === 'nango')) brandLogos.set(brandKey(row.key),logo);
        const kinds = row.kinds || ['api'];
        const text = [row.name, row.key, sourceLabel(source), ...kinds].join(' ').toLocaleLowerCase();
        if (!text.includes(query)) continue;
        counts.all++;
        for (const type of kinds) counts[type]++;
        if (kind === 'all' || kinds.includes(kind)) {
          rows.push({...row, kinds, source, available:row.managed ? row.available : data.chat_available});
        }
      }
    }
    for (const button of filters.querySelectorAll('button')) {
      button.setAttribute('aria-pressed', String(button.dataset.kind === kind));
      let count = button.querySelector('small');
      if (!count) {count = element('small'); button.append(count);}
      count.textContent = ' ' + counts[button.dataset.kind];
    }
    rows.sort((a,b) => Number(!!b.connected)-Number(!!a.connected) || a.name.localeCompare(b.name) || a.source.localeCompare(b.source));
    const fragment = document.createDocumentFragment();
    for (const row of rows.slice(0, limit)) {
      const item = element('li'), main = element('div'), name = element('strong', row.name);
      item.className = 'chat-connector-row';
      main.className = 'chat-connector-info';
      const key = sessionId + ':' + row.source + ':' + row.key;
      const toggle = chatSwitch(row, key);
      item.append(brandTile(row, brandLogos), main, toggle);
      main.append(name);
      if(row.project_id){
        const label=element('label'), box=element('input');
        label.className='private-project-connector';
        box.type='checkbox';
        box.checked=row.project_enabled;
        box.disabled=pending.has(key);
        label.append(box,document.createTextNode(t('project_private_connect')+' '+row.project_name));
        main.append(label);
        box.onchange=async()=>{
          const sid=sessionId, g=generation;
          pending.add(key); box.disabled=toggle.disabled=true;
          try {
            await api('/api/session/connectors',{method:'POST',body:JSON.stringify({
              session_id:sid,source:row.source,key:row.key,enabled:box.checked,project_id:row.project_id
            })});
            if(g!==generation || !current()) return;
            const stored=catalogs.get(row.source)?.connectors.find(entry=>entry.key===row.key);
            if(stored){
              stored.project_enabled=box.checked;
              stored.selected=box.checked && stored.chat_enabled;
            }
            notice.textContent=t('chat_connect_saved');
          } catch (_) {if(g===generation && current()) notice.textContent=t('chat_connect_failed');}
          finally {pending.delete(key);if(g===generation && current())render();}
        };
      }
      const interfaces = row.kinds.map(value => value.toUpperCase()).join(' / ');
      if (row.managed) {
        const origin = t('chat_connect_origin_' + row.origin);
        main.append(element('small', [interfaces, origin, t('chat_connect_status_' + row.status)].join(' · ')));
        if (row.available === false) main.append(element('small', t(row.selected ? 'chat_connect_when_available' : 'chat_connect_restricted')));
        fragment.append(item);
        continue;
      }
      const accounts = row.accounts || [];
      const meta = element('small', [interfaces, sourceLabel(row.source),
        t(accounts.some(account => account.active) ? 'chat_connect_linked' : row.organization ? 'chat_connect_organization' : accounts.length ? 'chat_connect_expired' : 'chat_connect_unlinked')].join(' · '));
      main.append(meta);
      if (!row.available) main.append(element('small', t(row.selected ? 'chat_connect_when_available' : 'chat_connect_restricted')));
      else if (row.selected && !row.connected) main.append(element('small', t('chat_connect_when_linked')));
      let accountSelect;
      if (accounts.length > 1) {
        accountSelect = element('select');
        accountSelect.setAttribute('aria-label', row.name+' · '+t('chat_connect_account'));
        for (const account of accounts) {
          const option = element('option', account.label || account.id);
          option.value = account.id;
          accountSelect.append(option);
        }
        const previous = accountChoices.get(key);
        if (accounts.some(account => account.id === previous)) accountSelect.value = previous;
        accountSelect.onchange = () => accountChoices.set(key, accountSelect.value);
        main.append(accountSelect);
      }
      const connect = element('button', t(accounts.length ? 'chat_connect_reconnect' : 'integrations_connect'));
      connect.type='button'; connect.className='sm-btn'; connect.disabled=pending.has(key);
      connect.onclick = async () => {
        const g=generation; pending.add(key); connect.disabled=true;
        try {
          const accountId = accountSelect ? accountSelect.value : accounts[0]?.id;
          if (row.source === 'hosted') await _connectHosted({slug:row.key,connection_id:accountId}, connect, notice.id, () => g === generation && current());
          else await _intgConnect(row.key, accountId, message => {
            if (g === generation && current()) notice.textContent = message;
          });
          if (g===generation && current()) await loadSource(row.source,g);
        } finally { pending.delete(key); if (current()) render(); }
      };
      connect.className = 'chat-connector-account-action';
      main.append(connect);
      fragment.append(item);
    }
    if (rows.length > limit) {
      const item = element('li');
      const more = element('button', t('chat_connect_more') + ' (' + (rows.length-limit) + ')');
      more.type='button'; more.className='sm-btn';
      more.onclick = () => {limit += pageSize; render();};
      item.append(more); fragment.append(item);
    }
    if (!rows.length && catalogs.size + failures.size === sources.length && catalogs.size) fragment.append(element('li',t('chat_connect_empty')));
    for (const source of failures) fragment.append(element('li',sourceLabel(source)+' · '+t('chat_connect_failed')));
    list.replaceChildren(fragment);
    list.setAttribute('aria-busy',String(catalogs.size+failures.size<sources.length));
  }

  async function loadSource(source,g) {
    const version = (loadVersions.get(source) || 0) + 1;
    loadVersions.set(source,version);
    try {
      const data=await api('/api/session/connectors?'+new URLSearchParams({source,session_id:sessionId}),{timeoutMs:75000,timeoutToast:false});
      if(g!==generation || version!==loadVersions.get(source) || !current())return;
      failures.delete(source); catalogs.set(source,data);
    } catch (_) {if(g!==generation || version!==loadVersions.get(source) || !current())return;catalogs.delete(source);failures.add(source);}
    render();
  }
  async function refresh() {
    const g=++generation;
    failures.clear();catalogs.clear();notice.textContent=t('loading');render();
    await Promise.all(sources.map(source=>loadSource(source,g)));
    if(g===generation && current() && notice.textContent===t('loading')) notice.textContent='';
  }
  trigger.onclick=async () => {
    if (!S.session?.session_id) {await newSession(false,{worktree:false});}
    if (!S.session?.session_id) return;
    sessionId=S.session.session_id;search.value='';kind='all';limit=pageSize; dialog.showModal();search.focus();refresh();
  };
  document.getElementById('chatConnectorsClose').onclick=()=>dialog.close();
  dialog.addEventListener('keydown', event => {
    if (event.key === 'Escape') {
      event.preventDefault();
      event.stopPropagation();
      dialog.close();
    }
  });
  document.getElementById('chatConnectorsRefresh').onclick=()=>{if(!pending.size){failedLogos.clear();refresh();}};
  filters.onclick = event => {
    const button = event.target.closest('button[data-kind]');
    if (button) {kind=button.dataset.kind; limit=pageSize; render();}
  };
  search.oninput=() => {limit=pageSize; render();};
  dialog.addEventListener('close',()=>{generation++;sessionId='';catalogs.clear();failures.clear();accountChoices.clear();list.replaceChildren();notice.textContent='';});
  window.addEventListener('focus',()=>{if(current() && !pending.size)refresh();});
  window.syncChatConnectorSession=()=>{if(dialog.open && !current())dialog.close();};
})();
