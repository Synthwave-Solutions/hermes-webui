/* Private, opt-in. The server owns profile, mailbox and all state transitions. */
(() => {
  'use strict';
  const base = '/api/scout/followups';
  const en = () => document.documentElement.lang.toLowerCase().startsWith('en');
  const t = (nl, english) => en() ? english : nl;
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c =>
    ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[c]));
  const show = value => value ? new Intl.DateTimeFormat(en() ? 'en-GB' : 'nl-NL', {
    dateStyle:'medium',timeStyle:'short',timeZone:'Europe/Amsterdam'
  }).format(new Date(typeof value === 'number' ? value*1000 : value)) : '';
  const label = reason => ({
    confirm:t('Voorstel','Suggestion'), scheduled:t('Wacht op antwoord','Awaiting reply'),
    snoozed:t('Uitgesteld','Snoozed'), failed:t('Controle niet gelukt','Check failed'),
    open:t('Geen nieuwe reactie in deze mailwisseling','No new reply in this thread'),
    reply:t('Nieuw bericht · controleer het besluit','New message · review decision'),
    own_reply:t('Zelf gereageerd · controleer vervolg','You replied · review next step'),
    expired:t('Termijn voorbij · kies vervolg','Expired · review next step'),
    confirmed:t('Afgerond','Resolved'), stopped:t('Gestopt','Stopped')
  })[reason] || '';
  const button = (action, text) => `<button type="button" class="sm-btn" data-action="${action}">${text}</button>`;
  const field = (name,title,kind='date',value='') =>
    `<label>${title}<input required type="${kind}" name="${name}" value="${esc(value)}"></label>`;
  // Calendar days stay in Amsterdam even on a laptop abroad. Server converts local time.
  function nextDay(date) {
    if(!date) return '';
    const day = new Date(date+'T12:00Z');
    day.setUTCDate(day.getUTCDate()+1);
    return day.toISOString().slice(0,10)+'T09:00';
  }
  function editor(item,goals) {
    const proposed=item.state==='proposed';
    return `<details class="sf-editor"><summary>${proposed?t('Opvolging instellen','Set follow-up'):t('Uitstellen','Snooze')}</summary>
      <form>${proposed?field('date',t('Beloofde datum','Promised date'),'date',item.suggested):''}
        ${field('local',t('Controleren vanaf · Amsterdam','Check from · Amsterdam'),'datetime-local',proposed?nextDay(item.suggested):'')}
        ${proposed?`<label>${t('Melden via','Notify via')}<select name="route">
          <option value="chat">${t('Privéchat','Private chat')}</option>
          <option value="digest">${t('Bundelen na een uur','Group after one hour')}</option>
          <option value="dashboard">${t('Alleen dashboard','Dashboard only')}</option>
        </select></label>
        <label>${t('Offertedoel','Quote goal')}<select name="goal_id">
          <option value="">${t('Geen doel','No goal')}</option>
          ${goals.filter(g=>!g.paused).map(g=>`<option value="${esc(g.id)}">${esc(g.title)}</option>`).join('')}
          <option value="new">${t('Nieuw doel','New goal')}</option>
        </select></label>
        <fieldset hidden disabled>${field('goal',t('Doelnaam','Goal title'),'text')}
          <label>${t('Aantal besluiten','Decisions')}<input type="number" min="1" max="1000" name="target" required value="5"></label>
        </fieldset>`:''}
        <button type="submit" class="sm-btn">${proposed?t('Bevestigen','Confirm'):t('Opslaan','Save')}</button>
      </form></details>`;
  }
  function line(item,goals) {
    const closed=['resolved','cancelled'].includes(item.state);
    const goal=goals.find(g=>g.id===item.goal_id);
    const url=new URL(item.source);
    const source=url.origin==='https://mail.google.com'?`<a href="${esc(url.href)}" target="_blank" rel="noopener noreferrer">${t('Open mail','Open email')} ↗</a>`:'';
    const meta=[goal?.title, item.due_at&&t('Beloofd op ','Promised by ')+show(item.due_at).split(en()?',':' om ')[0],
      item.state==='waiting'&&t('Vanaf ','From ')+show(item.next_check_at),
      item.checked_at&&t('Gecontroleerd ','Checked ')+show(item.checked_at)].filter(Boolean);
    return `<section class="sf-item" data-id="${esc(item.id)}">
      <div class="sf-top"><strong>${esc(item.title)}</strong>${source}</div>
      <div class="sf-status">${goal?.paused?t('Gepauzeerd · ','Paused · '):''}${label(item.reason)}</div>
      ${meta.length?`<div class="sf-meta">${meta.map(esc).join(' · ')}</div>`:''}
      <div class="sf-actions">${closed?button('forget',t('Verwijderen','Delete')):
        (item.state!=='proposed'?button('resolve',t('Afronden','Resolve')):'')+
        button('cancel',item.state==='proposed'?t('Negeren','Dismiss'):t('Stoppen','Stop'))}</div>
      ${closed?'':editor(item,goals)}</section>`;
  }
  function teamRow(team) {
    if(!team) return '';
    const count=Number(team.count);
    const enabled=team.ready?t('AI-prioritering actief','AI prioritization active'):t('Basisregels actief','Standard rules active');
    const assessed=Number(team.assessed), coordinated=Number(team.coordinated);
    const signals=assessed===1?t('signaal met AI-advies','signal with AI guidance'):t('signalen met AI-advies','signals with AI guidance');
    const checks=coordinated===1?t('aanvullende controle toegewezen','supporting check assigned'):t('aanvullende controles toegewezen','supporting checks assigned');
    const activity=team.last
      ? [t('Afgelopen 24 uur','Last 24 hours'), assessed+' '+signals, coordinated+' '+checks].join(' · ')
      : t('Nog geen signalen beoordeeld in de afgelopen 24 uur.','No signals assessed in the last 24 hours.');
    return `<div class="sf-team"><strong>${count} ${count===1?'Scout':'Scouts'}</strong>
      <span class="sf-mode">${enabled}</span><span class="sf-meta">${activity}</span></div>`;
  }
  async function mount(root, host) {
    if(!root) return;
    let data,offset=0,busy=false;
    const request=(suffix='',opts={})=>api(base+suffix,{timeoutToast:false,retries:0,cache:'no-store',...opts});
    function render() {
      if(!root.isConnected) return;
      root.hidden=!data.enabled&&!data.team;
      if(root.hidden) {root.replaceChildren();host.update(false);return;}
      root.className='sf';
      const refresh=t('Vernieuwen','Refresh');
      const bar=`<div class="sf-bar">${teamRow(data.team)}
        <button type="button" class="sf-refresh" data-action="refresh" title="${refresh}" aria-label="${refresh}">
          <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 6v5h-5M4 18v-5h5M4.6 9a8 8 0 0 1 15-1l.4 3M4 13l.4 3a8 8 0 0 0 15-1"/></svg>
        </button></div><div role="status" aria-live="polite"></div>`;
      if(!data.enabled){
        root.innerHTML=bar;
        host.update(false);
        return;
      }
      const history=data.items.filter(i=>['resolved','cancelled'].includes(i.state));
      const active=data.items.filter(i=>!history.includes(i));
      root.innerHTML=`${bar}<div data-wp-followups-panel hidden>
        <div class="sf-info"><span>${esc(data.profile)} · ${t('Volgende ronde','Next run')} ${show(data.next_run)||'—'}</span>
        ${button('discover',t('Recente offertes zoeken','Find recent quotes'))}</div>
        ${data.goals.map(g=>`<div class="sf-goal" data-id="${esc(g.id)}"><strong>${esc(g.title)}</strong>
          <progress value="${Number(g.completed)}" max="${Number(g.target)}"></progress>
          <span>${g.completed} / ${g.target} ${t('besluiten','decisions')}</span>
          ${g.paused?button('resume',t('Hervatten','Resume')):button('pause',t('Pauzeren','Pause'))}</div>`).join('')}
        ${active.length?active.map(i=>line(i,data.goals)).join(''):`<p class="sf-meta">${t('Geen open opvolgingen. Bevestig eerst een voorstel. De Scout verstuurt geen e-mail.','No active follow-ups. Confirm a suggestion first. Scout never sends email.')}</p>`}
        ${history.length?`<details><summary>${t('Geschiedenis','History')} (${history.length})</summary>${history.map(i=>line(i,data.goals)).join('')}</details>`:''}
        ${offset?button('first',t('Eerste pagina','First page')):''}
        ${data.next_cursor?button('more',t('Volgende pagina','Next page')):''}</div>`;
      host.update(true);
    }
    async function run(action,node,fields={}) {
      if(busy) return;
      busy=true;
      root.setAttribute('aria-busy','true');
      const status=text=>{const out=root.querySelector('[role=status]');if(out)out.textContent=text;};
      try {
        if(['refresh','first','more'].includes(action)) {
          offset=action==='more'?data.next_cursor:0;
          data=await request('?cursor='+offset);
        } else {
          const id=node.closest('[data-id]')?.dataset.id;
          const item=[...data.items,...data.goals].find(i=>i.id===id);
          const post=['confirm','discover'].includes(action);
          if(action==='forget'&&!window.confirm(t('Deze opvolging definitief wissen?','Permanently delete this follow-up?')))return;
          if(action==='discover')status(t('Offertes zoeken…','Finding quotes…'));
          data=await request(post?'':'/'+id,{method:post?'POST':'PATCH',
            body:JSON.stringify({id,revision:item?.revision,action,...fields})});
          offset=0;
        }
        render();
        if(action==='discover')status(t('Zoekactie voltooid. Alleen bevestigde voorstellen worden gevolgd.','Search complete. Only confirmed suggestions will be tracked.'));
      } catch(error) {
        status(t('Niet gelukt. Controleer de datum en het tijdstip of vernieuw de lijst.','Could not save. Check the date and time or refresh the list.'));
      } finally {busy=false;root.removeAttribute('aria-busy');}
    }
    root.addEventListener('click',event=>{
      const b=event.target.closest('button[data-action]');
      if(!b||busy)return;
      event.stopPropagation();
      if(b.dataset.action==='refresh')host.refresh();
      void run(b.dataset.action,b);
    });
    root.addEventListener('change',event=>{
      const el=event.target;
      if(el.name==='date')el.form.elements.local.value=nextDay(el.value);
      if(el.name==='goal_id'){
        const group=el.form.querySelector('fieldset');
        group.hidden=group.disabled=el.value!=='new';
      }
    });
    root.addEventListener('submit',event=>{
      event.preventDefault();
      const fields=Object.fromEntries(new FormData(event.target));
      if(fields.goal_id==='new')delete fields.goal_id;
      void run(fields.date?'confirm':'snooze',event.target,fields);
    });
    await run('refresh');
  }
  window.SPFollowups={mount};
})();
