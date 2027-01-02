(() => {
/* Project-specific deliverables. Keep the editor usable without opening or fetching this panel. */

  'use strict';
  const en = () => document.documentElement.lang?.toLowerCase().startsWith('en');
  const t = (nl, english) => en() ? english : nl;
  const h = value => esc(String(value ?? ''));
  const apiPath = '/api/studio/dossier';
  const paneLabels = () => ({
    roadmap: 'Roadmap', process: t('Proces & middelen', 'Process & resources'),
    results: t('Advies & rendement', 'Advice & returns'), scout: 'Scout',
    sources: t('Projectgeheugen', 'Project memory'), inputs: t('Uitgangspunten', 'Inputs')
  });
  const button = (op, label, primary = false) =>
    `<button type="button" class="sm-btn${primary ? ' primary' : ''}" data-do="${op}">${h(label)}</button>`;
  const field = (key, label, value, attrs = 'type="number" step="0.01" min="0"') =>
    `<label>${h(label)}<input name="${key}" ${attrs} value="${h(value)}"></label>`;
  const list = rows => (rows?.length ? `<ul>${rows.map(x => `<li>${h(x)}</li>`).join('')}</ul>` : '');
  const msg = text => `<p class="om-muted">${h(text)}</p>`;
  const join = rows => rows.filter(x => x || x === 0).join(' · ');
  const metric = (label, value, suffix = '') =>
    `<div class="rm-tile"><span class="rm-tile-label">${h(label)}</span><b>${value == null ? '—' : h(value + suffix)}</b></div>`;
  const euro = cents => cents == null ? null : new Intl.NumberFormat(t('nl-NL','en-IE'), {style:'currency',currency:'EUR'}).format(cents / 100);
  const titleOf = (state, id) => state.scans?.find(scan => scan.id === id)?.title || id;
  const stateLabel = code => en() ? code : ({
    draft:'concept', approved:'goedgekeurd', published:'gepubliceerd', replaced:'vervangen',
    accepted:'overgenomen', rejected:'afgewezen', retracted:'ingetrokken', open:'open',
    create:'aanmaken', reuse:'hergebruiken', manual:'handmatig', review:'beoordelen',
    goal:'doel', question:'vraag', confirmed:'bevestigd', unknown:'onbekend', mixed:'gemengd',
    failures:'uitval', capacity:'capaciteit'
  })[code] || code;

  function costLine(line = {}) {
    const shares = (line.shares || []).map(x => x.name+'='+x.pct).join('; ');
    return `<div class="sd-grid" data-cost>
      ${field('label',t('Kostenpost','Cost item'),line.label,'type="text" required maxlength="100"')}
      ${field('amount',t('Bedrag','Amount'),line.amount,'type="number" step="0.01" min="0" required')}
      <label>${t('Periode','Period')}<select name="period" class="om-select">
        <option value="once">${t('Eenmalig','Once')}</option>
        <option value="month" ${line.period==='month'?'selected':''}>${t('Maandelijks','Monthly')}</option>
      </select></label>
      ${field('shares',t('Kostenplaatsen (%)','Cost centres (%)'),shares,'type="text" placeholder="HR=60; IT=40"')}
      ${button('remove', t('Regel verwijderen','Remove line'))}</div>`;
  }

  function inputs(state, id, version) {
    const o = version?.options || {};
    const otherScans = (state.scans || []).filter(s => s.id !== id);
    const number = (key, label, attrs) => field(key, label, o[key], attrs);
    const count = 'type="number" min="1" step="1"';
    const owners = new Set((version?.roadmap.rows || []).map(r=>r.owner).filter(Boolean));
    return `${otherScans.length ? `<h4>${t('Extra quickscans voor de planning','Additional quickscans to include')}</h4>
      ${otherScans.map(s => `<label class="sd-check"><input type="checkbox" name="source_ids" value="${h(s.id)}"
      ${version?.source_ids?.includes(s.id) ? 'checked' : ''}> ${h(s.title || s.id)}</label>`).join('')}` : ''}
      ${msg(t('Laat onbekende waarden leeg. Tarieven en kosten zijn in euro’s.','Leave unknown values blank. Enter rates and costs in euros.'))}
      <div class="sd-grid">
      ${number('start_date',t('Startdatum','Start date'),'type="date"')}
      ${number('weekly_hours',t('Beschikbaar per week (uur)','Weekly capacity (hours)'),count+' max="168"')}
      ${number('months',t('Looptijd (maanden)','Horizon (months)'),count)}
      ${number('monthly_cases',t('Gevallen per maand','Monthly cases'),'type="number" min="0"')}
      ${number('minutes_saved',t('Minuten winst per geval','Minutes saved per case'),'type="number" step="0.01"')}
      ${number('hourly_rate',t('Uurtarief','Hourly rate'))}
      ${number('implementation_cost',t('Eenmalige kosten','One-time costs'))}
      ${number('monthly_cost',t('Maandkosten','Monthly costs'))}
      ${number('cash_monthly',t('Bewezen kasbesparing per maand','Verified monthly cash savings'))}
      ${number('repair_minutes',t('Herstelminuten per maand','Monthly repair minutes'))}
      ${number('threshold_pct',t('Scout-drempel (%)','Scout threshold (%)'),count+' max="100" placeholder="20"')}
      ${number('min_cases',t('Minimumaantal gevallen','Minimum cases'),count)}
      ${field('primary_job',t('Eindtaak voor de meting','Final task to count'),o.primary_job,'type="text" placeholder="store:job_id"')}
      </div>
      ${owners.size ? `<details data-capacity><summary>${t('Wekelijkse uren per eigenaar','Weekly hours by owner')}</summary>
      <div class="sd-grid">${[...owners].map(owner=>field('hours',owner,version.roadmap.capacity?.[owner.toLowerCase()],
        count+' max="168" data-owner="'+h(owner)+'"')).join('')}</div></details>` : ''}
      <details data-expenses><summary>${t('Extra kosten en verdeling','Additional costs and allocations')}</summary>
      ${msg(t('Deze kosten komen boven op de basisbedragen. Vul daar 0 in als alle kosten hier staan. Verdeling is optioneel en moet optellen tot 100%.',
        'These lines are added to the base amounts. Enter 0 for each base amount if all costs are listed here. Optional shares must total 100%.'))}
      ${(o.cost_lines || []).map(costLine).join('')}${button('add', t('Kostenpost toevoegen','Add cost item'))}</details>`;
  }

  function planning(state, v, previous, edit) {
    const plan = v.roadmap;
    if (!plan?.rows?.length) return list(plan?.issues) || msg(t('Verken eerst een kans.','Explore an opportunity first.'));
    const cal = window.SPRoadmap;
    const n = Math.min(260, Math.max(1, Number(plan.weeks) || 1));
    const first = cal.day(plan.start_date);
    const axis = {first, n, now:cal.windowAxis(0).now, weeks:Array.from({length:n}, (_,i) => cal.addWeeks(first,i))};
    const byId = new Map(plan.rows.map(r => [r.id, r.name]));
    const bar = row => cal.barHtml({id:row.id,title:row.name,status:row.provisional?'idea':'chosen',
      plan:{start:cal.iso(cal.addWeeks(first, row.start_week - 1)), weeks:row.weeks, auto:!row.fixed}}, axis, false);
    const before = new Map((previous?.roadmap?.rows || []).map(r => [r.id, r]));
    const changed = row => {
      if (!previous) return '';
      const old = before.get(row.id);
      if (!old) return t('Nieuw','New');
      const fields = ['start_week','weeks','hours','owner','depends_on'];
      return fields.some(k => JSON.stringify(old[k]) !== JSON.stringify(row[k]))
        ? t('Gewijzigd','Changed') + ' · ' + t('eerder','before') + ' ' + join([`W${old.start_week}`, old.owner, old.hours != null && old.hours + ' h']) : '';
    };
    const removed = Array.from(before.values()).filter(r => !byId.has(r.id));
    return `${msg(join([plan.start_date, n + t(' weken',' weeks'), t('Kies een balk voor details.','Select a bar for details.')]))}
      ${list(plan.issues)}
      ${removed.length ? msg(t('Vervallen','Removed') + ' · ' + removed.map(r => r.name).join(', ')) : ''}
      <div class="rm"><div class="rm-scroll"><div class="rm-chart" style="--rm-n:${n}">
      ${cal.headHtml(axis)}
      ${plan.rows.map(r => `<div class="rm-row"><button type="button" class="rm-left rm-title" data-rm-edit="${h(r.id)}">${h(r.name)}</button><div class="rm-track">${bar(r)}</div></div>`).join('')}
      </div></div></div>
      ${plan.rows.map(r => {
        const custom = plan.overrides?.[r.id] || {};
        const dependencies = (r.depends_on || []).map(k => byId.get(k) || k);
        return `<details data-work="${h(r.id)}">
          <summary>${h(join([cal.short(cal.addWeeks(first,r.start_week-1)), r.name, r.owner, r.provisional && t('Voorlopig','Provisional'), changed(r)]))}</summary>
          ${msg(join([r.hours != null && r.hours+' h',r.goal,r.criteria,r.reason,r.evidence,titleOf(state,r.source_id)]))}
          ${dependencies.length ? msg(t('Na ','After ') + dependencies.join(', ')) : ''}
          ${edit ? `<div class="sd-grid">
            ${field('owner',t('Eigenaar','Owner'),custom.owner,'type="text" placeholder="'+h(r.owner)+'"')}
            ${field('hours',t('Uren','Hours'),custom.hours,'type="number" min="1" placeholder="'+h(r.hours)+'"')}
            ${field('fixed_week',t('Vaste startweek vanaf projectstart','Fixed start week from project start'),custom.fixed_week ?? (r.fixed ? r.start_week : ''),'type="number" min="1" max="104"')}
          </div>` : ''}</details>`;
      }).join('')}`;
  }

  function process(v, doc, edit) {
    const g = v.graph || {};
    const steps = [...(g.as_is || []), ...(g.to_be || [])];
    if (!steps.length) return msg(t('Werk eerst de proces-deepdive uit.','Complete the process deep dive first.'));
    const labels = new Map(steps.map(node => [node.id, node.label]));
    const lane = (name, nodes, side) => `<section><h4>${name}</h4>
      ${nodes.map((node,i) => {
        const edges = (g.edges || []).filter(e => e.from === node.id);
        const replacements = (node.replaces || []).map(key => labels.get(key) || key);
        return `<details class="sd-step"><summary><span>${h(join([i+1, node.actor, node.minutes != null && node.minutes+' min']))}</span>
          ${node.decision ? '◇ ' : ''}${h(node.label)}</summary>
          ${msg(join([doc.title, node.note, ...(Array.isArray(node.tools) ? node.tools : [node.tools])]))}
          ${replacements.length ? msg(t('Vervangt ','Replaces ') + replacements.join(', ')) : ''}
          ${edit && node.decision ? `<div data-routes="${h(node.id)}">${edges.map(e => `
            <div class="sd-grid">${field('route', t('Voorwaarde','Condition'), e.label,'required maxlength="80"')}
            <label>${t('Vervolg','Next step')}<select class="om-select">
              ${[...nodes,{id:'end_'+side,label:t('Einde','End')},{id:'escalate_'+side,label:t('Escalatie','Escalate')}].map(step =>
                `<option value="${h(step.id)}" ${step.id===e.to?'selected':''}>${h(step.label)}</option>`).join('')}
            </select></label></div>`).join('')}</div>` : list(edges.map(e => join([e.label, '→', labels.get(e.to) || e.to])))}</details>`;
      }).join('')}</section>`;
    const diagrams = (v.roadmap.document?.diagrams || []).map((d,i) =>
      `<section class="pl-diagram"><h4>${h(d.title)}</h4><div class="mermaid-block" data-mermaid-id="dossier-${i}">${h(d.source)}</div></section>`).join('');
    return `${list(g.issues)}${diagrams}<div class="sd-grid sd-lanes">${lane(t('Huidig','Current'),g.as_is || [],'as_is')}${lane(t('Gewenst','Target'),g.to_be || [],'to_be')}</div>
      ${list(g.exceptions?.map(r => join([r.when,r.action,r.owner])))}
      <h4>${t('Voorgestelde middelen','Suggested resources')}</h4>
      ${(v.resources || []).map(r => `<details><summary>${h(join([r.step,r.type,r.name,stateLabel(r.action)]))}</summary>${msg(r.reason)}${list(r.alternatives)}</details>`).join('')}
      ${msg(t('Beoordeel de onderdelen in het automationplan. Bouwen vereist een aparte bevestiging.',
              'Review components in the automation plan. Building requires separate confirmation.'))}`;
  }

  function results(id, v, pdf) {
    const f = v.results?.forecast || {};
    const skill = v.results?.skill;
    const available = !v.stale && ['approved','published'].includes(v.state);
    return `${skill?.name ? `<h4>${h(join([t('Rapportskill','Report skill'),skill.name,skill.version]))}</h4>
      ${skill.gaps?.length ? `<strong>${t('Nog te controleren','Remaining checks')}</strong>${list(skill.gaps)}` : ''}` : ''}
      <h4>${h(join([t('Prognose','Forecast'), f.months && f.months + t(' maanden',' months')]))}</h4>
      <div class="rm-tiles">
      ${metric(t('Uren per maand','Hours per month'),f.hours_monthly)}
      ${metric(t('Capaciteitswaarde','Capacity value'),euro(f.value_cents))}
      ${metric(t('Kosten','Costs'),euro(f.costs_cents))}
      ${metric(t('Nettoresultaat','Net result'),euro(f.net_cents))}
      ${metric(t('Economische ROI','Economic ROI'),f.roi_pct,'%')}
      ${metric(t('Kas-ROI','Cash ROI'),f.cash_roi_pct,'%')}
      ${metric(t('Terugverdientijd (maanden)','Payback (months)'),f.payback_months)}
      </div>${msg(t('Een streepje betekent dat gegevens ontbreken of dat de waarde buiten de looptijd valt.',
                   'A dash means missing data or a value outside the horizon.'))}
      ${available ? `<div class="sd-actions">${[['md','Markdown'],['html','HTML'],['pdf','PDF'],['xlsx','Excel']].filter(([format])=>format!=='pdf'||pdf).map(([format,label]) =>
        `<a class="sm-btn" download href="${apiPath.slice(1)}/export?id=${encodeURIComponent(id)}&amp;version=${Number(v.version)}&amp;format=${format}">${label}</a>`).join('')}
        ${button('preview',t('Rapport bekijken en afdrukken','Preview and print report'))}</div>
        <div data-report-preview></div>` :
        msg(t('Download een actuele, goedgekeurde versie.','Downloads require a current approved version.'))}
      <h4>${t('Adviesrapport','Advisory report')}</h4><div class="sd-report">${h(v.results?.report)}</div>`;
  }

  const date = epoch => epoch ? new Date(epoch * 1000).toLocaleString(t('nl-NL','en-GB')) : '—';

  function scout(s) {
    const current = s.versions.find(v => v.state === 'published');
    const o = s.outcome || {};
    const message = current ? msg(join(['v'+current.version,t('Gepubliceerd op ','Published on ')+date(current.published_at),stateLabel(o.evidence_grade)])) :
      msg(t('Publiceer een klantroadmap om metingen te starten.','Publish a client roadmap to start tracking.'));
    return `${message}${current ? `<div class="rm-tiles">
      ${metric(t('Gevallen','Cases'),o.cases)}${metric(t('Mislukt','Failed'),o.failed)}
      ${metric(t('Dekking','Coverage'),o.coverage_pct,'%')}${metric(t('Uren','Hours'),o.hours)}
      ${metric(t('Kosten','Costs'),euro(o.costs_cents))}${metric(t('Waarde','Value'),euro(o.value_cents))}
      ${metric(t('Operationele ROI','Operating ROI'),o.roi_pct,'%')}${metric(t('Afwijking','Deviation'),o.deviation_pct,'%')}
      </div>
      ${msg(join([date(o.start), date(o.end), o.ambiguous && t('Kies een eindtaak in de uitgangspunten.','Select the final task under Inputs.')]))}
      ${msg(t('Laatste controle ','Last review ')+date(s.last_review)+' · '+t('Volgende ','Next ')+date(s.next_review))}
      ${s.review_error ? msg(s.review_error) : ''}
      ${s.can_edit ? `<div class="sd-actions"><label>${t('Periodieke controle','Review frequency')}
        <select name="interval_days" class="om-select">${[0,7,30,90].map(days =>
          `<option value="${days}" ${s.interval_days===days?'selected':''}>${days ? days+t(' dagen',' days') : t('Uit','Off')}</option>`).join('')}</select>
        </label>${button('schedule',t('Opslaan','Save'))}${button('review',t('Nu controleren','Review now'))}</div>` : ''}` : ''}
      ${s.reviews.map(r => `<section data-review="${h(r.id)}">
        <h4>${h(join([stateLabel(r.cause),stateLabel(r.state)]))}</h4><p>${h(r.finding)}</p>${msg(r.lesson || '')}
        ${s.can_edit && ['open','accepted'].includes(r.state) ? `<div class="sd-actions">
          ${field('reason',t('Toelichting','Reason'),'', 'type="text" maxlength="1000" required')}
          ${r.state === 'open' ? button('accept',t('Les overnemen','Accept lesson')) + button('reject',t('Afwijzen','Reject'))
            : button('retract',t('Les intrekken','Retract lesson'))}
        </div>` : ''}${msg(r.reason || '')}</section>`).join('')}`;
  }

  function show(root, doc, s, selected, pane) {
    const canLink = s.can_edit && (doc.deletable ?? doc.editable);
    if (!s.project_id) {
      root.innerHTML = `${msg(t('Koppel de quickscan vanaf het eerste gesprek. Projectleden met toegang tot de scan kunnen de intake en doelen raadplegen.',
                                 'Link this quickscan from the first interview. Project members with access to the scan can read the intake and goals.'))}
        ${!canLink ? msg(t('Alleen de eigenaar kan koppelen.','Only the owner can link a scan.')) :
          s.projects.length ? `<div class="sd-actions"><select name="project_id" class="om-select" aria-label="Project">
          <option value="">${t('Kies een project','Choose a project')}</option>
          ${s.projects.map(p => `<option value="${h(p.id)}">${h(p.name)}${s.projects.filter(x=>x.name===p.name).length>1 ? ' · '+h(p.id) : ''}</option>`).join('')}</select>
          ${button('bind',t('Koppelen','Link'),true)}</div>` : msg(t('Maak eerst een project aan via Projecten.','Create a project in Projects first.'))}`;
      return;
    }
    const project = s.projects.find(p => p.id === s.project_id);
    const v = s.versions.find(x => x.version === selected);
    const previous = v && s.versions.find(x => x.version < v.version && x.source_ids[0] === v.source_ids[0]);
    const edit = s.can_edit && (!v || v.source_ids[0] === doc.id);
    const blockers = v && [...(v.roadmap.blockers || []), ...(v.graph.blockers || [])];
    const valid = v && !v.stale && !blockers.length;
    const mayUnlink = canLink && !s.versions.some(x => x.state !== 'draft' && x.source_ids.includes(doc.id));
    const sections = {
      ...(v ? {roadmap: planning(s,v,previous,edit && !v.legacy), process: process(v, {title:titleOf(s,v.source_ids[0])}, edit && !v.legacy), results: results(doc.id,v,s.pdf_available)} : {}),
      scout: scout(s),
      sources: `<h4>${t('Bevestigde lessen','Accepted lessons')}</h4>${list(s.lessons) || msg('—')}
        <h4>${t('Bronnen','Sources')}</h4>
        ${s.evidence.map(e => `<details><summary>${h(join([stateLabel(e.kind),titleOf(s,e.source_id)]))}</summary><p>${h(e.text)}</p></details>`).join('') || msg('—')}
        ${s.can_migrate && s.legacy ? `<h4>${h(s.legacy.title)}</h4>${msg(s.legacy.rows+t(' werkpakketten',' work packages'))}
          ${button('migrate',t('Bestaande roadmap kopiëren','Copy installation roadmap'))}` : ''}
        ${mayUnlink ? button('unbind', t('Quickscan loskoppelen','Unlink quickscan')) : ''}`,
      ...(edit && !v?.legacy ? {inputs:inputs(s,doc.id,v)} : {})
    };
    const tabs = paneLabels();
    root.innerHTML = `<div class="sd-actions"><strong>${h(project?.name || s.project_id)}</strong>
      ${s.versions.length ? `<select class="om-select" name="version" aria-label="${t('Versie','Version')}">
        <option value="0">${t('Vanuit deze scan','From this scan')}</option>
        ${s.versions.map(x => `<option value="${Number(x.version)}" ${x===v?'selected':''}>${h(join(['v'+x.version,stateLabel(x.state),x.legacy?s.legacy?.title:titleOf(s,x.source_ids[0]),date(x.created_at)]))}</option>`).join('')}
      </select>` : ''}
      ${edit && valid && v.state==='draft' ? button('approve',t('Goedkeuren','Approve')) : ''}
      ${edit && valid && v.state==='approved' ? button('publish',t('Intern publiceren','Publish internally')) : ''}
      ${button('reload',t('Vernieuwen','Refresh'))}</div>
      ${v?.stale ? msg(t('Bronnen gewijzigd. Maak een nieuwe versie.','Sources changed. Generate a new version.')) : ''}
      ${blockers?.length ? list(blockers) : ''}
      <div class="sd-actions">${Object.keys(tabs).filter(k => Object.hasOwn(sections,k)).map(k =>
        `<button type="button" class="sm-btn" data-pane="${k}">${tabs[k]}</button>`).join('')}</div>
      ${Object.entries(sections).map(([k,content])=>`<div data-sheet="${k}">${content}</div>`).join('')}
      ${edit && !v?.legacy ? `<div class="sd-actions" data-regenerate>${button('generate',v ? t('Nieuw concept maken','Create revised draft') : t('Maak klantroadmap','Create client roadmap'),true)}
      <span class="om-muted">${t('Wijzigingen aan planning en uitgangspunten worden als nieuw concept opgeslagen.','Changes to planning and inputs are saved in a new draft.')}</span></div>` : ''}`;
    selectPane(root, sections[pane] ? pane : v ? 'roadmap' : edit ? 'inputs' : 'sources');
  }

  function selectPane(root, pane) {
    for (const b of root.querySelectorAll('[data-pane]')) b.setAttribute('aria-pressed',String(b.dataset.pane===pane));
    for (const el of root.querySelectorAll('[data-sheet]')) el.hidden = el.dataset.sheet !== pane;
    const footer = root.querySelector('[data-regenerate]');
    if (footer) footer.hidden = !['roadmap','inputs','process'].includes(pane);
    if (pane === 'process') window.SPPlan?.renderDiagrams?.(root.querySelector('[data-sheet=process]'));
  }

  function generateData(root, v) {
    const options = {...(v?.options || {})};
    delete options.overrides;
    delete options.routes;
    const sources = [];
    options.cost_lines = [];
    for (const el of root.querySelectorAll('[data-sheet=inputs] input')) {
      if (!el.checkValidity()) {
        selectPane(root,'inputs');
        const details = el.closest('[data-expenses],[data-capacity]');
        if (details) details.open = true;
        el.reportValidity();
        return;
      }
      if (el.closest('[data-cost]')) continue;
      if (el.dataset.owner) {
        if (el.defaultValue !== el.value) {
          options.capacity ??= {...v.roadmap.capacity};
          const owner = el.dataset.owner.toLowerCase();
          if (el.value) options.capacity = {...options.capacity, [owner]:el.valueAsNumber};
          else {
            options.capacity = {...options.capacity};
            delete options.capacity[owner];
          }
        }
        continue;
      }
      if (el.name === 'source_ids') { if (el.checked) sources.push(el.value); }
      else if (!el.value) delete options[el.name];
      else options[el.name] = el.type==='number' ? el.valueAsNumber : el.value;
    }
    for (const row of root.querySelectorAll('[data-cost]')) {
      const read = key => row.querySelector('[name="'+key+'"]').value.trim();
      const shares = read('shares').split(';').filter(x=>x.trim()).map(part=>{
        const i = part.lastIndexOf('=');
        return {name:i<0?'':part.slice(0,i).trim(),pct:part.slice(i+1).trim().replace(',','.')};
      });
      options.cost_lines.push({label:read('label'),amount:read('amount'),period:read('period'),shares});
    }
    for (const el of root.querySelectorAll('[data-work] input')) {
      if (!el.checkValidity()) {
        selectPane(root,'roadmap');
        el.closest('details').open = true;
        el.reportValidity();
        return;
      }
      if (el.value === el.defaultValue) continue;
      const key = el.closest('[data-work]').dataset.work;
      options.overrides ||= {};
      options.overrides[key] ||= {};
      options.overrides[key][el.name] = !el.value ? null : el.type==='number' ? el.valueAsNumber : el.value.trim();
    }
    for (const row of root.querySelectorAll('[data-routes]')) {
      if (!row.dataset.changed) continue;
      options.routes ||= {};
      options.routes[row.dataset.routes] = [];
      for (const label of row.querySelectorAll('input')) {
        if (!label.checkValidity()) {
          selectPane(root,'process');
          label.closest('details').open = true;
          label.reportValidity();
          return;
        }
        options.routes[row.dataset.routes].push({label:label.value,to:label.closest('.sd-grid').querySelector('select').value});
      }
    }
    return {options, source_ids:sources};
  }

  function mount(panel, doc) {
    const status = panel.querySelector('[role=status]');
    const root = panel.querySelector('[data-dossier-body]');
    let state, selected, dirty = false, busy = false;
    const discard = () => !dirty || confirm(t('Niet-opgeslagen wijzigingen wissen?','Discard unsaved changes?'));
    const draw = pane => {
      show(root,doc,state,selected,pane);
      dirty = false;
    };
    async function request(op, body = {}) {
      if (busy) return;
      const read = op === 'reload';
      const pane = root.querySelector('[data-pane][aria-pressed=true]')?.dataset.pane;
      busy = true;
      root.inert = true;
      root.setAttribute('aria-busy','true');
      status.textContent = t('Bezig…','Working…');
      try {
        const data = await api(apiPath+(read ? '?id='+encodeURIComponent(doc.id) : ''), {
          timeoutToast:false, retries:0, cache:'no-store',
          ...(!read ? {method:'POST',body:JSON.stringify({id:doc.id,revision:state.revision,op,...body})} : {})
        });
        if (!panel.isConnected) return;
        state = data;
        selected = (read || ['bind','generate','unbind','migrate'].includes(op))
          ? state.versions.find(x=>x.source_ids[0] === doc.id)?.version || 0 : selected;
        draw(['generate','migrate'].includes(op) ? 'roadmap' : pane);
        status.textContent = read ? '' : t('Opgeslagen','Saved');
      } catch (e) {
        status.textContent = e.message || String(e);
        status.scrollIntoView({block:'nearest'});
        if (!state || [401,403,404].includes(e.status)) {
          state = null;
          root.innerHTML = button('reload', t('Opnieuw proberen','Retry'));
        }
      } finally {
        busy = false;
        root.inert = false;
        root.removeAttribute('aria-busy');
      }
    }
    panel.addEventListener('toggle', () => { if (panel.open && !state) void request('reload'); });
    root.addEventListener('input', e => {
      if (e.target.closest('[data-work], [data-sheet=inputs], [data-routes]')) dirty = true;
      const routes = e.target.closest('[data-routes]');
      if (routes) routes.dataset.changed = '1';
    });
    root.addEventListener('change', e => {
      if (e.target.name !== 'version') return;
      if (!discard()) { e.target.value = String(selected); return; }
      selected = Number(e.target.value);
      draw();
    });
    root.addEventListener('click', e => {
      const b = e.target.closest('button');
      if (!b || busy) return;
      if (b.dataset.pane) { selectPane(root,b.dataset.pane); return; }
      if (b.dataset.rmEdit) {
        const row = Array.from(root.querySelectorAll('[data-work]')).find(el => el.dataset.work === b.dataset.rmEdit);
        if (row) { row.open = true; row.querySelector('summary').focus(); }
        return;
      }
      const op = b.dataset.do;
      if (op === 'preview') {
        const container = root.querySelector('[data-report-preview]');
        const link = root.querySelector('a[href*="format=html"]');
        if (!container || !link) return;
        b.disabled = true;
        fetch(link.href, {cache:'no-store',mode:'same-origin'}).then(async response => {
          if (!response.ok || !response.headers.get('content-type')?.startsWith('text/html')) throw Error();
          const frame = document.createElement('iframe');
          frame.title = t('Adviesrapport','Advisory report');
          frame.setAttribute('sandbox','allow-same-origin allow-modals');
          frame.style.cssText = 'background:white;width:100%;height:75vh;border:0';
          const print = document.createElement('button');
          print.type = 'button';
          print.className = 'sm-btn primary';
          print.textContent = t('Afdrukken of opslaan als PDF','Print or save as PDF');
          print.disabled = true;
          print.onclick = () => frame.contentWindow.print();
          frame.onload = () => { print.disabled = false; };
          frame.srcdoc = await response.text();
          container.replaceChildren(print, frame);
          container.scrollIntoView({block:'start'});
        }).catch(() => { status.textContent = t('Rapport niet beschikbaar. Vernieuw het dossier.','Report unavailable. Refresh the dossier.'); })
          .finally(() => { b.disabled = false; });
        return;
      }
      if (op === 'add' || op === 'remove') {
        if (op === 'add') {
          b.insertAdjacentHTML('beforebegin',costLine());
          b.previousElementSibling.querySelector('input').focus();
        } else b.closest('[data-cost]').remove();
        dirty = true;
        return;
      }
      if (!op || (op !== 'generate' && !discard())) return;
      if (op === 'bind') {
        const project_id = root.querySelector('[name=project_id]').value;
        if (!project_id) { status.textContent = t('Kies een project.','Choose a project.'); return; }
        void request(op,{project_id});
      } else if (op === 'migrate') {
        if (confirm(t('Bestaande roadmap kopiëren naar dit project?','Copy the installation roadmap to this project?'))) void request(op,{legacy_revision:state.legacy.revision});
      } else if (op === 'unbind') {
        if (confirm(t('Hiermee verwijder je ook concepten met deze scan. Doorgaan?','This also removes drafts using this scan. Continue?'))) void request(op);
      } else if (op === 'generate') {
        const payload = generateData(root,state.versions.find(x => x.version === selected));
        if (payload) void request(op,payload);
      } else if (op === 'schedule') {
        void request(op,{interval_days:Number(root.querySelector('[name=interval_days]').value)});
      } else if (op === 'approve' || op === 'publish') {
        if (op === 'approve' || confirm(t('Deze versie wordt de actieve klantroadmap voor dit project. Doorgaan?',
                                          'This version will become the active roadmap for the project. Continue?'))) {
          void request(op,{version:selected});
        }
      } else if (['accept','reject','retract'].includes(op)) {
        const row = b.closest('[data-review]');
        const reason = row.querySelector('[name=reason]');
        if (reason.reportValidity()) void request(op==='retract'?op:'decide',{review_id:row.dataset.review,accept:op==='accept',reason:reason.value});
      } else void request(op);
    });
  }

  window.SPStudioDossier = {
    html: () => `<details class="sd-panel" data-dossier><summary>${t('Projectdossier','Project file')} <span class="om-muted">${t('Klantroadmap, proceskaart en rendement','Client roadmap, process map and returns')}</span></summary>
      <p role="status"></p><div data-dossier-body></div></details>`,
    mount
  };

})();
