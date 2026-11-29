/* Live project selection is local to the signed-in browser, independent of the shared map. */
(() => {
  'use strict';
  let selection = { email: '', project: '' };
  const t = (nl, en) => document.documentElement.lang.startsWith('en') ? en : nl;
  const element = (tag, text) => Object.assign(document.createElement(tag), { textContent: text || '' });
  function link(label, href) {
    const a = element('a', label);
    a.href = href; a.target = '_blank'; a.rel = 'noopener noreferrer';
    return a;
  }
  async function read(params, signal) {
    const r = await fetch('api/studio/delivery-projects?' + params, {cache:'no-store', signal});
    if (!r.ok) throw new Error(String(r.status));
    return r.json();
  }
  class DeliveryProject extends HTMLElement {
    connectedCallback() {
      const email = window.__GOV_ME__?.email || '';
      if (selection.email !== email) selection = { email, project: '' };
      this.codes = this.dataset.codes.split(',');
      this.output = element('section'); this.output.setAttribute('aria-live', 'polite');
      this.select = element('select'); this.select.className='om-select';
      this.select.onchange = () => {selection.project = this.select.value; this.showProject();};
      this.select.setAttribute('aria-label', t('Build Engine-project','Build Engine project'));
      this.header = element('div'); this.header.className='pf-engine-head';
      this.header.append(element('strong','Build Engine'), this.select);
      this.replaceChildren(this.header,this.output);
      this.loadProjects();
    }
    disconnectedCallback() { this.request?.abort(); }
    start() { this.request?.abort(); this.request = new AbortController(); return this.request.signal; }
    error(err, retry) {
      if (err.name === 'AbortError' || !this.isConnected) return;
      const button=element('button', t('Opnieuw proberen','Retry'));button.type='button';button.className='pf-inline';button.onclick=retry;
      this.output.replaceChildren(element('span',t('Projectgegevens laden is niet gelukt.','Could not load project details.')),button);
    }
    async loadProjects() {
      const signal = this.start();
      this.select.disabled=true; this.select.replaceChildren(new Option(t('Projecten laden…','Loading projects…'),''));
      try {
        const data = await read('',signal);
        if (signal.aborted) return;
        this.output.replaceChildren();
        this.select.replaceChildren(new Option(data.projects.length?t('Kies een project','Select a project'):data.configured?t('Geen toegankelijke projecten','No accessible projects'):t('Geen koppeling ingesteld','Connection not configured'),''));
        for (const project of data.projects) this.select.add(new Option(project.name,project.id));
        this.select.disabled=!data.projects.length;
        this.select.value=selection.project;
        if(this.select.value) this.showProject(); else selection.project='';
      } catch (err) {
        if (signal.aborted) return;
        this.select.replaceChildren(new Option(t('Projecten niet beschikbaar','Projects unavailable'),''));
        this.error(err,()=>this.loadProjects());
      }
    }
    async showProject() {
      const signal=this.start(), id=this.select.value;
      this.output.replaceChildren();
      if(!id) return;
      this.output.textContent=t('Stappen laden…','Loading steps…');
      const query=new URLSearchParams({project:id});
      for (const code of this.codes) query.append('code',code);
      try {
        const data=await read(query,signal);
        if(signal.aborted) return;
        const list=element('ul');
        const states={'not started':t('Nog te starten','Not started'),'in progress':t('In uitvoering','In progress'),blocked:t('Geblokkeerd','Blocked'),done:t('Afgerond','Done')};
        for(const code of this.codes){
          const matches=data.steps.filter(s=>s.code===code);
          if(!matches.length) list.append(element('li',code+' · '+t('Stap ontbreekt in dit project','Step missing in this project')));
          for(const s of matches){
            const row=element('li'), line=element('div'),status=element('span',states[s.status]||s.status);
            status.className='pf-engine-state';status.dataset.status=s.status;
            line.append(link(code+' · '+s.title,s.url),status);
            const owner=s.assignee||(s.responsible||[]).join(', ');
            const date=s.due_date?new Intl.DateTimeFormat(document.documentElement.lang||'nl',{dateStyle:'medium',timeZone:'UTC'}).format(new Date(s.due_date)):t('geen datum','no date');
            row.append(line,element('small',[(owner||t('Eigenaar niet toegewezen','Owner unassigned'))+(s.owner_role&&!owner?' ('+s.owner_role+')':''), t('Deadline','Due')+' '+date].join(' · ')));
            if(s.links.length){const evidence=element('div');evidence.className='pf-evidence';evidence.append(element('small',t('Bewijs','Evidence')));for(const l of s.links)evidence.append(link(l.label,l.url));row.append(evidence);}
            list.append(row);
          }
        }
        this.output.replaceChildren(list);
      } catch(err){this.error(err,()=>this.showProject());}
    }
  }
  customElements.define('sp-delivery-project',DeliveryProject);
})();
